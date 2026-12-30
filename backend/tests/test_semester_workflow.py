"""Offline end-to-end application checks. Temporary code fixtures are not datasets."""
import csv
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from git import Actor, Repo

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "backend"))
import main
from services.feedback_service import FeedbackService
from services.prediction_history_service import PredictionHistoryService
from services.prediction_job_service import PredictionJobService
from services.quality_review_service import QualityReviewService


class SemesterWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="semester-workflow-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.repo = Repo.init(self.source)
        self.addCleanup(self.repo.close)
        self.actor = Actor("Semester test fixture", "fixture@example.invalid")
        self.history = PredictionHistoryService(str(self.root / "history.db"))
        self.reviews = QualityReviewService(self.history, main.pipeline.prediction_service,
            main.pipeline.explanation_service,
            SimpleNamespace(groq_enable_live=False, groq_api_key="", groq_model="qwen/qwen3.8-27b"))
        self.feedback = FeedbackService(self.history.db_path)
        self.jobs = PredictionJobService(main.pipeline, self.history, max_workers=1)
        self.addCleanup(self.jobs.executor.shutdown, wait=True)

    def commit_files(self, files, date, message):
        for name, content in files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        self.repo.index.add(list(files))
        return self.repo.index.commit(message, author=self.actor, committer=self.actor,
            author_date=date, commit_date=date).hexsha

    def clone_local(self, *args, **kwargs):
        destination = self.root / "request-clone"
        shutil.copytree(self.source, destination)
        return str(destination)

    def context(self):
        from contextlib import ExitStack
        stack = ExitStack()
        for name, value in [("prediction_history", self.history), ("quality_reviews", self.reviews),
                            ("prediction_jobs", self.jobs), ("feedback_service", self.feedback)]:
            stack.enter_context(patch.object(main, name, value))
        stack.enter_context(patch.object(main.pipeline.github_service, "clone_and_checkout", side_effect=self.clone_local))
        stack.enter_context(patch("services.github_service.urlopen", side_effect=AssertionError("Remote collection forbidden")))
        return stack

    def test_async_multilanguage_scan_to_history_exports_and_quality_reports(self):
        files = {
            "src/a_python.py": "def choose(x):\n    if x > 0:\n        return x\n    return 0\n",
            "src/b_python.py": "def total(xs):\n    return sum(xs)\n",
            "tests/c_python.py": "def test_choose():\n    assert 1 + 1 == 2\n",
            "src/d_java.java": "class D { int choose(int x) { if (x > 0) return x; return 0; } }\n",
            "src/e_java.java": "class E { int twice(int x) { return x * 2; } }\n",
            "src/f_cpp.cpp": "int choose(int x) { if (x > 0) return x; return 0; }\n",
            "src/g_cpp.cpp": "int twice(int x) { return x * 2; }\n",
            "src/h_invalid.py": "def broken(:\n",
            "z_omitted.py": "def omitted():\n    return 1\n",
        }
        self.commit_files(files, "2020-01-01T00:00:00+0000", "Initial fixture")
        files["src/a_python.py"] += "\ndef extra():\n    return 2\n"
        commit = self.commit_files(files, "2020-02-01T00:00:00+0000", "Update fixture")
        with self.context(), patch.object(main.pipeline.metric_service, "MAX_FULL_REPOSITORY_FILES", 8), TestClient(main.app) as client:
            start = client.post("/prediction-jobs", json={
                "repo_url": "https://github.com/local/semester-fixture", "commit_sha": commit})
            self.assertEqual(start.status_code, 200, start.text)
            identifier = start.json()["job_id"]
            self.jobs.jobs[identifier]["future"].result(timeout=30)
            job = client.get(f"/prediction-jobs/{identifier}").json()
            self.assertEqual(job["status"], "completed", job)
            result = job["result"]
            self.assertEqual(result["scan_coverage"]["eligible_files"], 9)
            self.assertEqual(result["scan_coverage"]["omitted_due_to_limit"], 1)
            self.assertFalse(result["scan_coverage"]["complete"])
            self.assertEqual(result["total_files_scanned"], 8)
            self.assertEqual(result["prediction_coverage"]["predicted_files"], 7)
            self.assertFalse(result["prediction_coverage"]["complete"])
            self.assertEqual(result["prediction_coverage"]["excluded_files"][0]["file_path"], "src/h_invalid.py")
            self.assertEqual({row["language"] for row in result["results"]}, {"Python", "Java", "C++"})
            self.assertEqual(len(result["top_five"]), 5)
            self.assertEqual(result["prediction_threshold"], 0.99)
            for row in result["results"]:
                self.assertTrue(row["shap_explanation"]["additivity_verified"])
                self.assertEqual(row["feature_extraction"]["model_schema_version"], "source-v2")
            history_id = result["history_id"]
            reopened = client.get(f"/prediction-history/{history_id}").json()
            self.assertEqual(reopened["top_five"], result["top_five"])
            self.assertEqual(reopened["model_metadata"], result["model_metadata"])
            export = client.post("/export-report", json={**reopened, "results": [reopened["results"][-1], reopened["results"][0]]})
            self.assertEqual(export.status_code, 200, export.text)
            lines = list(csv.reader(StringIO(export.text)))
            header = next(i for i, row in enumerate(lines) if row and row[0] == "File Path")
            rows = [dict(zip(lines[header], values)) for values in lines[header + 1:]]
            self.assertEqual([int(row["Scan Risk Rank"]) for row in rows], [1, 7])
            self.assertEqual(rows[-1]["In Scan Top Five"], "False")
            self.assertEqual(json.loads(rows[0]["SHAP Evidence (JSON)"]), result["results"][0]["shap_explanation"])
            report_response = client.post("/quality-reviews", json={"history_id": history_id, "mode": "mock"})
            self.assertEqual(report_response.status_code, 200, report_response.text)
            report = report_response.json()
            self.assertEqual(report["mode"], "mock")
            self.assertEqual(report["llm"]["live_requests_attempted"], 0)
            self.assertEqual([row["file_path"] for row in report["top_files"]], [row["file_path"] for row in result["top_five"]])
            self.assertEqual(client.get(f"/quality-reviews/{report['review_id']}").json(), report)
            fallback = client.post("/quality-reviews", json={"history_id": history_id, "mode": "groq"}).json()
            self.assertEqual(fallback["mode"], "local_fallback")
            self.assertEqual(fallback["llm"]["live_requests_attempted"], 0)
            self.assertEqual(client.get("/health").json()["status"], "ok")
            comparison = client.get("/model-evaluation/phase4").json()
            self.assertTrue(comparison["available"])
            self.assertEqual(len(comparison["models"]), 3)
            feedback = client.post("/feedback", json={"name": "Local fixture", "rating": 4, "message": "Integration fixture only."})
            self.assertEqual(feedback.status_code, 200)
            self.assertEqual(len(client.get("/feedback").json()["feedback"]), 1)
            self.assertEqual(client.delete(f"/prediction-history/{history_id}").status_code, 200)
            self.assertEqual(client.get(f"/quality-reviews/{report['review_id']}").status_code, 404)

    def test_all_unscored_scan_keeps_coverage_and_returns_honest_empty_review(self):
        commit = self.commit_files({"broken.py": "def broken(:\n"}, "2020-01-01T00:00:00+0000", "Invalid fixture")
        with self.context(), TestClient(main.app) as client:
            response = client.post("/predict", json={"repo_url": "https://github.com/local/invalid-fixture", "commit_sha": commit})
            self.assertEqual(response.status_code, 200, response.text)
            result = response.json()
            self.assertEqual(result["results"], [])
            self.assertEqual(result["top_five"], [])
            self.assertEqual(result["prediction_coverage"]["predicted_files"], 0)
            self.assertEqual(len(result["prediction_coverage"]["excluded_files"]), 1)
            review = client.post("/quality-reviews", json={"history_id": result["history_id"], "mode": "groq"})
            self.assertEqual(review.status_code, 200, review.text)
            self.assertEqual(review.json()["mode"], "local")
            self.assertEqual(review.json()["top_files"], [])
            self.assertEqual(review.json()["llm"]["live_requests_attempted"], 0)
