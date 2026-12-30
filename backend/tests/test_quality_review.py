"""Real saved-model evidence; all LLM responses/transports are mocked, never online."""
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "backend"))
from services.versioned_prediction_service import VersionedPredictionService
from services.versioned_explanation_service import VersionedExplanationService
from services.prediction_history_service import PredictionHistoryService
from services.report_service import ReportService
from services.defect_prediction_pipeline import PredictionResults
from services.quality_review_service import QualityReviewService, ReviewBusyError
from services.review_llm import GroqReviewClient, MockReviewClient, ReviewLLMError, GROQ_ENDPOINT
from services.review_tools import PredictionReviewTools, ReviewEvidenceError, TOOL_NAMES
from shared.risk_ranking import prediction_response


class ScriptClient(MockReviewClient):
    def __init__(self, change):
        super().__init__()
        self.change = change

    def complete(self, messages, tools):
        return self.change(super().complete(messages, tools), messages)


class QualityReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.predictor = VersionedPredictionService()
        cls.explainer = VersionedExplanationService(cls.predictor)
        frame = pd.read_csv(PROJECT_DIR / "ml_workspace/data/phase3/dataset.csv")
        frame = frame[frame.training_eligible].head(7).copy()
        frame["history_coverage"] = frame.history_coverage.map(json.loads)
        explained = cls.explainer.explain(cls.predictor.predict(frame))
        rows = ReportService().generate(explained)
        result = PredictionResults(rows, {"scanned_files": len(rows), "complete": False},
                                   {"model_metadata": cls.predictor.metadata})
        cls.payload = prediction_response(result, "https://github.com/local/review-fixture", "fixture", 0.99, "local_cache")

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.history = PredictionHistoryService(str(Path(self.temp.name) / "history.db"))
        self.history_id = self.history.save_prediction(self.payload)
        self.config = SimpleNamespace(groq_enable_live=False, groq_api_key="", groq_model="qwen/qwen3.8-27b")
        self.service = QualityReviewService(self.history, self.predictor, self.explainer, self.config)

    def test_mock_agent_calls_actual_tools_and_keeps_exact_scores_and_ranks(self):
        with patch("services.review_llm.httpx.Client", side_effect=AssertionError("Network forbidden")):
            report = self.service.create(self.history_id)
        self.assertEqual(report["mode"], "mock")
        self.assertEqual(report["tool_trace"], list(TOOL_NAMES))
        self.assertEqual(report["llm"]["live_requests_attempted"], 0)
        self.assertEqual(report["llm"]["mock_turns"], 3)
        self.assertEqual([r["file_path"] for r in report["top_files"]], [r["file_path"] for r in self.payload["top_five"]])
        for actual, expected in zip(report["top_files"], self.payload["top_five"]):
            self.assertEqual(actual["risk_score"], expected["defect_risk_probability"])
            self.assertTrue(actual["shap_explanation"]["additivity_verified"])
            self.assertEqual(len(actual["shap_explanation"]["contributions"]), 25)
        self.assertIn("LLM responses are simulated", report["report_text"])

    def test_reports_persist_reopen_and_cascade_with_history_deletion(self):
        report = self.service.create(self.history_id, "local")
        self.assertEqual(self.service.get(report["review_id"]), report)
        self.assertEqual(self.service.latest(self.history_id), report)
        self.history.delete_prediction(self.history_id)
        self.assertIsNone(self.service.get(report["review_id"]))

    def test_missing_key_and_disabled_live_mode_never_make_http_calls(self):
        with patch("services.review_llm.httpx.Client", side_effect=AssertionError("Network forbidden")):
            report = self.service.create(self.history_id, "groq")
            self.assertEqual(report["fallback_reason"], "live_disabled")
            self.config.groq_enable_live = True
            report = self.service.create(self.history_id, "groq")
            self.assertEqual(report["fallback_reason"], "missing_key")
        self.assertEqual(report["mode"], "local_fallback")
        self.assertEqual(report["llm"]["live_requests_attempted"], 0)

    def groq_factory(self, handler):
        return lambda mode: GroqReviewClient("fixture-key", "qwen/qwen3.8-27b", enabled=True,
                                             transport=httpx.MockTransport(handler))

    def test_groq_tool_protocol_is_exercised_with_mock_http_only(self):
        decisions = MockReviewClient()
        requests = []
        def handler(request):
            requests.append(request)
            self.assertEqual(str(request.url), GROQ_ENDPOINT)
            body = json.loads(request.content)
            self.assertEqual(body["model"], "qwen/qwen3.8-27b")
            self.assertLessEqual(body["max_completion_tokens"], 900)
            return httpx.Response(200, json={"choices": [{"message": decisions.complete(body["messages"], body["tools"])}]})
        self.service.client_factory = self.groq_factory(handler)
        report = self.service.create(self.history_id, "groq")
        self.assertEqual(len(requests), 3)
        self.assertEqual(report["mode"], "groq")
        self.assertNotIn("fixture-key", json.dumps(report))
        serialized = b"".join(r.content for r in requests).decode()
        self.assertNotIn(self.payload["repo_url"], serialized)
        for row in self.payload["results"]:
            self.assertNotIn(row["file_path"], serialized)

    def test_rate_limit_uses_one_request_then_local_fallback_without_secret_echo(self):
        requests = []
        def handler(request):
            requests.append(request)
            return httpx.Response(429, json={"error": "fixture-key secret provider body"})
        self.service.client_factory = self.groq_factory(handler)
        report = self.service.create(self.history_id, "groq")
        self.assertEqual(len(requests), 1)
        self.assertEqual(report["fallback_reason"], "rate_limited")
        self.assertNotIn("fixture-key", report["report_text"])
        self.assertEqual(len(report["top_files"]), 5)

    def test_provider_timeout_falls_back_without_retry(self):
        def handler(request):
            raise httpx.ReadTimeout("fixture-key must stay private", request=request)
        self.service.client_factory = self.groq_factory(handler)
        report = self.service.create(self.history_id, "groq")
        self.assertEqual(report["fallback_reason"], "provider_unavailable")
        self.assertEqual(report["llm"]["live_requests_attempted"], 1)
        self.assertNotIn("fixture-key", json.dumps(report))

    def test_invented_probabilities_features_and_file_ids_are_rejected(self):
        for variant in ("score", "feature", "file"):
            def change(message, messages):
                if not message.get("tool_calls"):
                    body = json.loads(message["content"])
                    row = body["file_reviews"][0]
                    if variant == "score": row["defect_probability"] = 0.999
                    elif variant == "feature": row["focus_features"] = ["invented_root_cause"]
                    else: row["file_id"] = "F9"
                    message["content"] = json.dumps(body)
                return message
            self.service.client_factory = lambda mode: ScriptClient(change)
            report = self.service.create(self.history_id, "mock")
            self.assertEqual(report["mode"], "local_fallback")
            self.assertNotIn("invented_root_cause", report["report_text"])
            self.assertNotIn("defect_probability", json.dumps(report))

    def test_tool_arguments_cannot_access_another_scan_or_execute_code(self):
        def change(message, messages):
            message["tool_calls"][0]["function"]["arguments"] = '{"history_id":"someone_else"}'
            return message
        self.service.client_factory = lambda mode: ScriptClient(change)
        report = self.service.create(self.history_id, "mock")
        self.assertEqual(report["fallback_reason"], "invalid_llm_response")
        tools = PredictionReviewTools(self.payload, self.predictor, self.explainer)
        with self.assertRaises(ReviewEvidenceError):
            tools.call("execute_python", {})

    def test_required_tools_cannot_be_skipped_by_an_early_final_answer(self):
        client = ScriptClient(lambda message, messages: {"role": "assistant", "content": '{"file_reviews":[]}'} )
        self.service.client_factory = lambda mode: client
        report = self.service.create(self.history_id)
        self.assertEqual(report["mode"], "local_fallback")
        self.assertEqual(report["tool_trace"], list(TOOL_NAMES))

    def test_request_loop_is_bounded(self):
        def handler(request):
            return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "again", "type": "function", "function": {"name": "run_prediction", "arguments": "{}"}}
            ]}}]})
        self.service.client_factory = self.groq_factory(handler)
        report = self.service.create(self.history_id, "groq")
        self.assertEqual(report["mode"], "local_fallback")
        self.assertEqual(report["llm"]["live_requests_attempted"], 4)

    def test_unavailable_shap_does_not_become_a_fake_explanation(self):
        def unavailable(frame):
            frame["shap_explanation"] = [{"status": "unavailable", "reason": "fixture"} for _ in range(len(frame))]
            return frame
        with patch.object(self.explainer, "explain", side_effect=unavailable):
            report = self.service.create(self.history_id)
        for row in report["top_files"]:
            self.assertEqual(row["focus_features"], [])
            self.assertEqual(row["shap_explanation"]["status"], "unavailable")
            self.assertIn("unavailable", row["observations"][0])

    def test_stale_model_and_mismatched_scores_fail_before_llm_request(self):
        client = MockReviewClient()
        self.service.client_factory = lambda mode: client
        for variant in ("model", "score"):
            payload = json.loads(json.dumps(self.payload))
            if variant == "model": payload["model_metadata"]["model_sha256"] = "stale"
            else: payload["results"][0]["defect_risk_probability"] += 0.001
            identifier = self.history.save_prediction(payload)
            with self.assertRaises(ReviewEvidenceError): self.service.create(identifier)
        self.assertEqual(client.calls, 0)

    def test_empty_and_small_scans_do_not_invent_five_files(self):
        for count in (0, 2):
            payload = {**self.payload, "results": self.payload["results"][:count]}
            identifier = self.history.save_prediction(payload)
            report = self.service.create(identifier)
            self.assertEqual(len(report["top_files"]), count)
            if count == 0: self.assertEqual(report["mode"], "local")

    def test_optional_configuration_and_busy_state_do_not_affect_predictions(self):
        self.assertFalse(self.service.status()["groq_ready"])
        self.service.lock.acquire()
        try:
            with self.assertRaises(ReviewBusyError): self.service.create(self.history_id)
        finally: self.service.lock.release()
        self.assertIsNotNone(self.history.get_prediction(self.history_id))

    def test_unsupported_model_never_contacts_a_provider(self):
        client = GroqReviewClient("fixture-key", "paid-or-unknown-model", enabled=True)
        with patch("services.review_llm.httpx.Client", side_effect=AssertionError("Network forbidden")):
            with self.assertRaisesRegex(ReviewLLMError, "unsupported_free_model"): client.complete([], [])

    def test_api_create_reopen_and_missing_history(self):
        from fastapi.testclient import TestClient
        import main
        with patch.object(main, "quality_reviews", self.service), patch.object(main, "prediction_history", self.history), TestClient(main.app) as client:
            response = client.post("/quality-reviews", json={"history_id": self.history_id})
            self.assertEqual(response.status_code, 200, response.text)
            report = response.json()
            self.assertEqual(client.get(f"/quality-reviews/{report['review_id']}").json(), report)
            self.assertEqual(client.get(f"/quality-reviews/latest/{self.history_id}").json()["review"], report)
            self.assertEqual(client.post("/quality-reviews", json={"history_id": "missing"}).status_code, 404)
            self.assertFalse(client.get("/quality-review/status").json()["groq_ready"])
            self.assertEqual(client.post("/quality-reviews", json={"history_id": self.history_id, "mode": "paid"}).status_code, 422)
