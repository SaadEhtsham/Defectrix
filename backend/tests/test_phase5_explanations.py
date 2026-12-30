"""Actual saved models for numerical correctness; fixtures are not accuracy results."""
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
from pydantic import ValidationError

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "backend"))
from services.versioned_prediction_service import VersionedPredictionService
from services.versioned_explanation_service import VersionedExplanationService
from services.report_service import ReportService
from shared.training_pipeline import FEATURE_COLUMNS, MODEL_NAMES
from shared.risk_ranking import rank_results, prediction_response


def raw_frame():
    frame = pd.read_csv(PROJECT_DIR / "ml_workspace/data/phase3/training.csv", nrows=7)
    frame["feature_schema_version"] = "source-v2"
    frame["static_status"] = "ok"
    frame["language"] = "Python"
    frame["history_coverage"] = [{"status": "complete"} for _ in range(len(frame))]
    return frame


class NumericalExplanationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.services = {name: VersionedPredictionService(model_id=name) for name in MODEL_NAMES}
        cls.explainers = {name: VersionedExplanationService(service) for name, service in cls.services.items()}

    def test_saved_pipeline_uses_corrected_inputs_not_legacy_payload(self):
        frame = raw_frame()
        frame["legacy_model_features"] = [{name: 999999 for name in FEATURE_COLUMNS} for _ in range(len(frame))]
        for name, service in self.services.items():
            with self.subTest(model=name):
                actual = service.predict(frame.copy())
                np.testing.assert_allclose(actual.defect_risk_probability, service.model.predict_proba(frame[FEATURE_COLUMNS])[:, 1])
                self.assertEqual(actual.iloc[0].model_feature_schema, "source-v2")

    def test_all_three_explanations_reconstruct_their_exact_model_outputs(self):
        for name, service in self.services.items():
            with self.subTest(model=name):
                result = self.explainers[name].explain(service.predict(raw_frame()))
                for _, row in result.iterrows():
                    evidence = row.shap_explanation
                    self.assertEqual(evidence["status"], "ok")
                    self.assertTrue(evidence["additivity_verified"])
                    self.assertEqual(len(evidence["contributions"]), 25)
                    self.assertEqual(evidence["units"], "probability" if name == "random_forest" else "log_odds")
                    self.assertAlmostEqual(evidence["reconstructed_score"], row.defect_risk_probability, delta=2e-5)
                    self.assertAlmostEqual(evidence["base_value"] + sum(c["shap_value"] for c in evidence["contributions"]), evidence["explained_output"], delta=2e-5)

    def test_reference_is_fixed_and_explanations_do_not_depend_on_batch(self):
        service = self.services["logistic_regression"]
        explainer = self.explainers["logistic_regression"]
        frame = service.predict(raw_frame())
        alone = explainer.explain(frame.iloc[:1].copy()).iloc[0].shap_explanation
        batch = explainer.explain(frame.copy()).iloc[0].shap_explanation
        self.assertEqual(alone, batch)
        self.assertEqual(alone["reference_partition"], "train")
        self.assertEqual(alone["background_rows"], 64)

    def test_missing_values_are_identified_and_saved_imputation_is_explained(self):
        frame = raw_frame()
        frame["days_since_last_change"] = np.nan
        service = self.services["logistic_regression"]
        row = self.explainers["logistic_regression"].explain(service.predict(frame)).iloc[0]
        feature = next(c for c in row.shap_explanation["contributions"] if c["feature"] == "days_since_last_change")
        self.assertIsNone(feature["raw_value"])
        self.assertTrue(feature["imputed"])
        self.assertTrue(np.isfinite(feature["transformed_value"]))

    def test_unavailable_measurements_are_not_silently_scored(self):
        frame = raw_frame().iloc[:3].copy()
        frame.loc[frame.index[0], "static_status"] = "parse_error"
        frame.at[frame.index[1], "history_coverage"] = {"status": "unavailable"}
        predicted = self.services["logistic_regression"].predict(frame)
        self.assertEqual(len(predicted), 1)
        self.assertEqual(len(predicted.attrs["prediction_coverage"]["excluded_files"]), 2)
        self.assertFalse(predicted.attrs["prediction_coverage"]["complete"])

    def test_known_history_cap_is_accepted_with_coverage_preserved(self):
        frame = raw_frame().iloc[:1].copy()
        frame.at[frame.index[0], "history_coverage"] = {"status": "truncated", "is_shallow": False, "reasons": ["file_history_limit"]}
        self.assertEqual(len(self.services["logistic_regression"].predict(frame)), 1)

    def test_default_threshold_is_not_clamped_and_overrides_do_not_change_scores(self):
        service = self.services["logistic_regression"]
        normal, override = service.predict(raw_frame()), service.predict(raw_frame(), 0.1)
        self.assertTrue(normal.prediction_threshold.eq(0.99).all())
        np.testing.assert_array_equal(normal.defect_risk_probability, override.defect_risk_probability)
        for threshold in [float("nan"), float("inf"), 0, 1.1]:
            with self.assertRaises(ValueError):
                service.predict(raw_frame(), threshold)

    def test_shap_failure_retains_prediction_and_cannot_invent_a_reason(self):
        service = self.services["logistic_regression"]
        explainer = self.explainers["logistic_regression"]
        predicted = service.predict(raw_frame())
        scores = predicted.defect_risk_probability.copy()
        with patch.object(explainer, "explainer", side_effect=RuntimeError("fixture")):
            result = explainer.explain(predicted)
        self.assertTrue(all(e["status"] == "unavailable" for e in result.shap_explanation))
        np.testing.assert_array_equal(result.defect_risk_probability, scores)

    def test_failed_additivity_does_not_publish_fabricated_factors(self):
        service = self.services["logistic_regression"]
        explainer = self.explainers["logistic_regression"]
        predicted = service.predict(raw_frame().iloc[:1].copy())
        fake = Mock(values=np.zeros((1, 25)), base_values=np.array([999.0]))
        with patch.object(explainer, "explainer", return_value=fake):
            result = explainer.explain(predicted)
        self.assertEqual(result.iloc[0].shap_explanation["status"], "unavailable")
        self.assertNotIn("contributions", result.iloc[0].shap_explanation)

    def test_tampered_reference_is_rejected(self):
        import shutil
        with tempfile.TemporaryDirectory() as directory:
            for name in ["background.csv", "explanation_manifest.json"]:
                shutil.copy2(PROJECT_DIR / "ml_workspace/results/phase5" / name, Path(directory) / name)
            with (Path(directory) / "background.csv").open("a") as output:
                output.write("tampered")
            with self.assertRaisesRegex(ValueError, "does not match"):
                VersionedExplanationService(self.services["logistic_regression"], directory)


class RankingAndPersistenceTests(unittest.TestCase):
    def test_ranking_uses_unrounded_scores_and_path_ties_and_handles_small_scans(self):
        rows = [{"file_path": path, "defect_risk_probability": score} for path, score in
                [("z.py", 0.900001), ("a.py", 0.9), ("b.py", 0.9), ("c.py", 0.1), ("d.py", 0.2), ("e.py", 0.3)]]
        ranked = rank_results(list(reversed(rows)))
        self.assertEqual([r["file_path"] for r in ranked[:3]], ["z.py", "a.py", "b.py"])
        self.assertEqual(sum(r["is_top_five"] for r in ranked), 5)
        self.assertEqual(rank_results([]), [])
        self.assertEqual(len(rank_results(rows[:2])), 2)
        with self.assertRaises(ValueError):
            rank_results([rows[0], rows[0]])

    def test_rank_and_numerical_evidence_survive_history_and_selected_csv_export(self):
        from services.prediction_history_service import PredictionHistoryService
        from services.defect_prediction_pipeline import PredictionResults
        from fastapi.testclient import TestClient
        import main
        service = VersionedPredictionService()
        frame = raw_frame()
        # Use unique file paths in this fixture (Phase 3 repeats snapshots).
        frame["file_path"] = [f"src/{i}.py" for i in range(len(frame))]
        explained = VersionedExplanationService(service).explain(service.predict(frame))
        rows = ReportService().generate(explained)
        result = PredictionResults(rows, {"scanned_files": 7, "complete": False}, {"model_metadata": service.metadata})
        payload = prediction_response(result, "https://github.com/local/fixture", "fixture", 0.99, "local_cache")
        with tempfile.TemporaryDirectory() as directory:
            history = PredictionHistoryService(str(Path(directory) / "history.db"))
            reopened = history.get_prediction(history.save_prediction(payload))
        self.assertEqual(reopened["top_five"], payload["top_five"])
        self.assertEqual(reopened["model_metadata"], payload["model_metadata"])
        selected = {**payload, "results": [payload["results"][-1], payload["results"][0]]}
        with TestClient(main.app) as client:
            response = client.post("/export-report", json=selected)
        self.assertEqual(response.status_code, 200, response.text)
        table = list(csv.reader(StringIO(response.text)))
        start = next(i for i, row in enumerate(table) if row and row[0] == "File Path")
        exports = [dict(zip(table[start], row)) for row in table[start + 1:]]
        self.assertEqual([int(r["Scan Risk Rank"]) for r in exports], [1, 7])
        self.assertEqual(exports[1]["In Scan Top Five"], "False")
        self.assertEqual(json.loads(exports[0]["SHAP Evidence (JSON)"]), payload["results"][0]["shap_explanation"])
        self.assertEqual(float(exports[0]["Risk Probability"]), payload["results"][0]["defect_risk_probability"])

    def test_async_response_retains_model_identity_and_top_five(self):
        from services.prediction_job_service import PredictionJobService
        from services.defect_prediction_pipeline import PredictionResults
        pipeline = Mock()
        pipeline.prediction_service.prediction_threshold = 0.99
        pipeline.run.return_value = PredictionResults([
            {"file_path": "b.py", "defect_risk_probability": 0.2},
            {"file_path": "a.py", "defect_risk_probability": 0.8}], {}, {"model_metadata": {"model_id": "fixture"}})
        jobs = PredictionJobService(pipeline, max_workers=1)
        try:
            started = jobs.start_job("local", "fixture")
            jobs.jobs[started["job_id"]]["future"].result(timeout=10)
            result = jobs.get_job(started["job_id"])["result"]
            self.assertEqual(result["model_metadata"]["model_id"], "fixture")
            self.assertEqual(result["top_five"][0]["file_path"], "a.py")
        finally:
            jobs.executor.shutdown(wait=True)

    def test_request_threshold_accepts_model_default_range_and_rejects_nonfinite(self):
        from models.request_models import PredictionRequest
        for value in [0.01, 0.99]:
            self.assertEqual(PredictionRequest(repo_url="https://github.com/local/fixture", commit_sha="fixture", prediction_threshold=value).prediction_threshold, value)
        with self.assertRaises(ValidationError):
            PredictionRequest(repo_url="https://github.com/local/fixture", commit_sha="fixture", prediction_threshold=float("nan"))
