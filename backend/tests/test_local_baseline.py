"""Local baseline checks using real artifacts and a temporary Git fixture, never an API."""

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR / "backend"))
sys.path.insert(0, str(PROJECT_DIR / "scripts"))

from check_local_baseline import check_files
from config import Settings


class LocalConfigurationTests(unittest.TestCase):
    def test_blank_optional_paths_use_working_defaults(self):
        with patch.dict(os.environ, {"PREDICTION_HISTORY_DB_PATH": "", "SDP_TEMP_REPO_DIR": ""}):
            config = Settings()
        self.assertEqual(Path(config.prediction_history_db_path), PROJECT_DIR / "backend/data/prediction_history.db")
        self.assertIsNone(config.temp_repo_dir)

    def test_local_worker_and_scan_limits_can_be_configured(self):
        with patch.dict(os.environ, {"MAX_PREDICTION_WORKERS": "1", "MAX_SOURCE_FILES_PER_RUN": "100"}):
            config = Settings()
        self.assertEqual(config.max_prediction_workers, 1)
        self.assertEqual(config.max_source_files_per_run, 100)


class ArtifactBaselineTests(unittest.TestCase):
    def test_inherited_files_match_recorded_checksums_and_feature_contract(self):
        manifest = json.loads((PROJECT_DIR / "ml_workspace/models/model_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(check_files(PROJECT_DIR, manifest), [])

    def test_checker_detects_modified_or_missing_artifact(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "model.bin").write_bytes(b"expected")
            manifest = {"files": {"model.bin": {"sha256": hashlib.sha256(b"expected").hexdigest()}}}
            self.assertEqual(check_files(root, manifest), [])
            (root / "model.bin").write_bytes(b"changed")
            self.assertIn("checksum differs", check_files(root, manifest)[0])
            (root / "model.bin").unlink()
            self.assertIn("Missing baseline file", check_files(root, manifest)[0])


class OfflinePredictionSmokeTests(unittest.TestCase):
    def test_local_git_snapshot_predicts_explains_and_saves_without_groq(self):
        from fastapi.testclient import TestClient
        from git import Actor, Repo
        import main
        from services.prediction_history_service import PredictionHistoryService

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            os.environ.pop("GROQ_API_KEY", None)
            fixture = Path(directory) / "fixture"
            repo = Repo.init(fixture)
            actor = Actor("Local baseline fixture", "baseline@example.invalid")
            (fixture / "src").mkdir()
            source = fixture / "src/calculator.py"
            source.write_text("def calculate(value):\n    return value\n", encoding="utf-8")
            repo.index.add(["src/calculator.py"])
            repo.index.commit("Add calculator", author=actor, committer=actor)
            source.write_text("def calculate(value):\n    if value > 0:\n        return value * 2\n    return 0\n", encoding="utf-8")
            repo.index.add(["src/calculator.py"])
            commit = repo.index.commit("Update calculator", author=actor, committer=actor)
            commit_sha = commit.hexsha
            repo.close()
            history = PredictionHistoryService(str(Path(directory) / "history.db"))
            from services.quality_review_service import QualityReviewService
            reviews = QualityReviewService(history, main.pipeline.prediction_service, main.pipeline.explanation_service, main.settings)

            # Only collection is substituted. Git history, extraction, the versioned
            # model, SHAP, report generation, API serialization and SQLite are real.
            with patch.object(main.pipeline.github_service, "clone_and_checkout", return_value=str(fixture)), \
                    patch.object(main, "prediction_history", history), \
                    patch.object(main, "quality_reviews", reviews), \
                    patch("services.github_service.urlopen", side_effect=AssertionError("Network forbidden in local smoke test")), \
                    TestClient(main.app) as client:
                self.assertEqual(client.get("/health").json()["status"], "ok")
                self.assertEqual(client.get("/health").json()["active_model"]["model_id"], "logistic_regression")
                response = client.post("/predict", json={
                    "repo_url": "https://github.com/local/baseline-fixture",
                    "commit_sha": commit_sha,
                })
                self.assertEqual(response.status_code, 200, response.text)
                payload = response.json()
                self.assertEqual(payload["total_files_scanned"], 1)
                row = payload["results"][0]
                self.assertEqual(row["file_path"], "src/calculator.py")
                self.assertEqual(row["file_change_count"], 1)
                self.assertEqual(payload["scan_coverage"]["eligible_files"], 1)
                self.assertTrue(payload["scan_coverage"]["complete"])
                self.assertEqual(row["feature_extraction"]["schema_version"], "source-v2")
                self.assertEqual(row["feature_extraction"]["model_schema_version"], "source-v2")
                self.assertEqual(row["feature_extraction"]["static_metrics"]["cyclomatic_complexity"], 2)
                self.assertTrue(0 <= row["defect_risk_probability"] <= 1)
                self.assertIn("pushed the model score", row["top_contributing_metrics"])
                self.assertEqual(main.pipeline.explanation_service.explainer_type, "linear")
                self.assertTrue(row["shap_explanation"]["additivity_verified"])
                self.assertEqual(row["shap_explanation"]["units"], "log_odds")
                self.assertEqual(payload["prediction_threshold"], 0.99)
                self.assertEqual(payload["top_five"][0]["file_path"], row["file_path"])
                saved = client.get("/prediction-history").json()["history"]
                self.assertEqual(len(saved), 1)
                reopened = client.get(f"/prediction-history/{saved[0]['id']}").json()
                self.assertEqual(reopened["scan_coverage"], payload["scan_coverage"])
                self.assertEqual(reopened["results"][0]["feature_extraction"], row["feature_extraction"])
                self.assertEqual(reopened["results"][0]["shap_explanation"], row["shap_explanation"])
                self.assertEqual(reopened["model_metadata"], payload["model_metadata"])
                exported = client.post("/export-report", json=payload)
                self.assertEqual(exported.status_code, 200)
                self.assertIn("Measured Cyclomatic Complexity (v2)", exported.text)
                self.assertIn("source-v2", exported.text)
                transparency = client.get("/model-transparency")
                self.assertEqual(transparency.status_code, 200)
                self.assertEqual(len(transparency.json()["model_comparison"]), 3)
                review = client.post("/quality-reviews", json={"history_id": payload["history_id"]})
                self.assertEqual(review.status_code, 200, review.text)
                self.assertEqual(review.json()["mode"], "mock")
                self.assertEqual(review.json()["top_files"][0]["risk_score"], row["defect_risk_probability"])
                self.assertTrue(review.json()["top_files"][0]["shap_explanation"]["additivity_verified"])


if __name__ == "__main__":
    unittest.main()
