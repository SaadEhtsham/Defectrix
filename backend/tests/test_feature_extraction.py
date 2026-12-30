"""Known source/Git fixtures: correction, parity, coverage and model compatibility."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
from git import Actor, Repo

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "backend"))
sys.path.insert(0, str(PROJECT_DIR / "ml_workspace/scripts"))

from services.metric_extraction_service import MetricExtractionService
from services.process_metric_service import ProcessMetricService
from shared.feature_extraction import STATIC_FEATURES, MAX_SOURCE_BYTES, extract_source_file, scan_project
from shared.feature_transforms import transform_model_features
from shared.model_inputs import model_input_frame
from shared.process_metrics import HistoryExtractor, PROCESS_FEATURES, parse_numstat
from shared.source_paths import should_exclude_path
from extract_java_metrics import extract_metrics_from_source, scan_source_project
from build_multi_repo_dataset import extract_process_metrics, should_exclude_file


class SourceMetricTests(unittest.TestCase):
    def test_python_comments_strings_docstrings_and_real_decisions(self):
        code = '''"""if for while return
More module documentation.
"""
def choose(value):
    """if while return"""
    # if while return
    text = "if while return"
    if value > 0 and value < 3:
        return text
    return "none"
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.py"
            path.write_text(code, encoding="utf-8")
            row = extract_source_file(path)
        self.assertEqual(row["loc"], 5)
        self.assertEqual(row["totalMethods"], 1)
        self.assertEqual(row["returnQty"], 2)
        self.assertEqual(row["comparisonsQty"], 2)
        self.assertEqual(row["cyclomatic_complexity"], 3)

    def test_nested_python_functions_are_counted_once(self):
        from shared.feature_extraction import python_metrics
        metrics = python_metrics("def outer():\n    def inner(x):\n        if x:\n            return 1\n        return 0\n    return inner(1)\n")
        self.assertEqual(metrics["totalMethods"], 2)
        self.assertEqual(metrics["cyclomatic_complexity"], 3)
        self.assertEqual(metrics["max_function_complexity"], 2)

    def test_python_comprehension_and_match_complexity(self):
        from shared.feature_extraction import python_metrics
        metrics = python_metrics("def f(items):\n    result = [x for x in items if x > 0]\n    match len(result):\n        case 1: return result\n        case _: return []\n")
        self.assertEqual(metrics["cyclomatic_complexity"], 4)

    def test_java_cpp_strings_comments_raw_literals_and_generics(self):
        samples = {
            "A.java": 'class A { java.util.List<String> values; int f(int n) { /* if(n) return; */ String s="if(n) return;"; if(n>0) return n; return 0; } }',
            "a.cpp": 'int f(int n) { /* if(n) return; */ const char *s=R"tag(if(n) return;)tag"; if(n>0) return n; return 0; }',
        }
        with tempfile.TemporaryDirectory() as directory:
            for name, code in samples.items():
                with self.subTest(name=name):
                    path = Path(directory) / name
                    path.write_text(code, encoding="utf-8")
                    metrics = extract_source_file(path)
                    self.assertEqual(metrics["totalMethods"], 1)
                    self.assertEqual(metrics["returnQty"], 2)
                    self.assertEqual(metrics["cyclomatic_complexity"], 2)
                    # v2 counts unambiguous C-like comparisons, not generic brackets.
                    self.assertEqual(metrics["comparisonsQty"], 0)

    def test_invalid_python_is_unavailable_not_zero_complexity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.py"
            path.write_text("def broken(:\n", encoding="utf-8")
            metrics = extract_source_file(path, include_legacy=True)
        self.assertEqual(metrics["static_status"], "unavailable")
        self.assertIsNone(metrics["loc"])
        self.assertIsNone(metrics["cyclomatic_complexity"])
        self.assertIsInstance(metrics["legacy_model_features"], dict)

    def test_python_declared_encoding_and_utf8_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "encoded.py"
            for data in [b'# coding: latin-1\ntext="caf\xe9"\n', b'\xef\xbb\xbfvalue = 1\n']:
                path.write_bytes(data)
                self.assertEqual(extract_source_file(path)["static_status"], "ok")

    def test_training_and_backend_static_metrics_match_all_languages(self):
        with tempfile.TemporaryDirectory() as directory:
            for name, code in {"f.py": "def f(x):\n    return x if x else 0\n", "A.java": "class A { int f(){ return 1; } }", "a.cpp": "int f(){ return 1; }"}.items():
                path = Path(directory) / name
                path.write_text(code, encoding="utf-8")
                serving = MetricExtractionService().extract_from_file(path)
                training = extract_metrics_from_source(path)
                for feature in [*STATIC_FEATURES, "feature_schema_version", "complexity_method"]:
                    self.assertEqual(serving[feature], training[feature], (name, feature))


class SourceScanTests(unittest.TestCase):
    def test_excluded_root_directories_are_not_read_and_tests_are_flagged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ["vendor", ".git", "node_modules", "build", "tests"]:
                (root / name).mkdir()
                (root / name / "test_module.py").write_text("value=1\n", encoding="utf-8")
            frame = scan_project(root)
            self.assertEqual(frame.file_path.tolist(), ["tests/test_module.py"])
            self.assertTrue(frame.iloc[0].is_potential_test_file)
            self.assertEqual(scan_source_project(root).file_path.tolist(), frame.file_path.tolist())
            self.assertTrue(should_exclude_path("vendor"))
            self.assertTrue(should_exclude_file("vendor/ignored.py"))
            self.assertFalse(should_exclude_file("tests/test_module.py"))

    def test_limit_is_deterministic_and_omissions_are_counted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ["c.py", "a.py", "b.py"]:
                (root / name).write_text("x=1\n", encoding="utf-8")
            frame = scan_project(root, max_files=1)
            self.assertEqual(frame.file_path.tolist(), ["a.py"])
            self.assertEqual(frame.attrs["scan_coverage"]["eligible_files"], 3)
            self.assertEqual(frame.attrs["scan_coverage"]["omitted_due_to_limit"], 2)
            self.assertFalse(frame.attrs["scan_coverage"]["complete"])

    def test_traversal_is_rejected_and_oversize_invalid_utf8_are_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "big.py").write_bytes(b" " * (MAX_SOURCE_BYTES + 1))
            (root / "bad.java").write_bytes(b"\xff\xfe")
            frame = scan_project(root, ["big.py", "bad.java", "../outside.py"])
            coverage = frame.attrs["scan_coverage"]
            self.assertEqual(coverage["unsafe_paths"], 1)
            self.assertEqual(coverage["oversized_files"], 1)
            self.assertEqual(coverage["unreadable_files"], 1)
            self.assertTrue(frame.empty)

    def test_symlinked_source_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "actual.py").write_text("x=1\n", encoding="utf-8")
            try:
                (root / "linked.py").symlink_to(root / "actual.py")
            except OSError:
                self.skipTest("Windows account cannot create symlinks")
            frame = scan_project(root)
            self.assertEqual(frame.file_path.tolist(), ["actual.py"])
            self.assertEqual(frame.attrs["scan_coverage"]["unsafe_paths"], 1)


class GitHistoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "repo"
        self.repo = Repo.init(self.root)
        self.addCleanup(self.repo.close)
        self.actor = Actor("Fixture", "local@example.invalid")
        self.day = 0

    def commit(self, path, code, message):
        full = self.root / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(code, encoding="utf-8")
        self.repo.index.add([path])
        date = datetime(2020, 1, 1, tzinfo=timezone.utc) + timedelta(days=self.day)
        self.day += 10
        return self.repo.index.commit(message, author=self.actor, committer=self.actor, author_date=date, commit_date=date)

    def test_prior_changes_bugfix_recency_and_future_exclusion(self):
        self.commit("a.py", "x=1\n", "Add file")
        self.commit("a.py", "x=2\n", "Fix bug")
        anchor = self.commit("a.py", "x=3\n", "Update file")
        self.commit("a.py", "x=4\n", "Fix future bug")
        serving = ProcessMetricService().extract_for_file(self.repo, anchor, "a.py")
        self.assertEqual(serving, extract_process_metrics(self.repo, anchor, "a.py"))
        self.assertEqual(serving["file_change_count"], 2)
        self.assertEqual(serving["file_bug_fix_count"], 1)
        self.assertEqual(serving["days_since_last_change"], 10)
        self.assertEqual(serving["last_change_churn"], 2)
        self.assertEqual(serving["history_coverage"]["status"], "complete")
        self.assertAlmostEqual(serving["recent_change_frequency"], 2 / 90)

    def test_history_follows_renames_with_spaces(self):
        self.commit("old name.py", "x=1\ny=2\n", "Add file")
        self.commit("old name.py", "x=2\ny=2\n", "Fix bug")
        self.repo.git.mv("old name.py", "new name.py")
        self.repo.index.commit("Rename file", author=self.actor, committer=self.actor,
                               author_date=datetime(2020, 1, 21, tzinfo=timezone.utc), commit_date=datetime(2020, 1, 21, tzinfo=timezone.utc))
        self.day = 30
        anchor = self.commit("new name.py", "x=3\ny=2\n", "Update file")
        metrics = HistoryExtractor(self.repo).extract_for_file(anchor, "new name.py")
        self.assertEqual(metrics["history_coverage"]["status"], "complete", metrics)
        self.assertEqual(metrics["file_change_count"], 3)
        self.assertEqual(metrics["file_bug_fix_count"], 1)
        self.assertEqual(metrics["last_change_churn"], 0)

    def test_new_file_has_no_previous_change_not_unknown_history(self):
        anchor = self.commit("a.py", "x=1\n", "Add file")
        metrics = HistoryExtractor(self.repo).extract_for_file(anchor, "a.py")
        self.assertEqual(metrics["file_change_count"], 0)
        self.assertIsNone(metrics["days_since_last_change"])
        self.assertEqual(metrics["history_coverage"]["status"], "complete")

    def test_history_limit_marks_counts_as_truncated(self):
        self.commit("a.py", "x=1\n", "Add file")
        self.commit("a.py", "x=2\n", "Fix file")
        anchor = self.commit("a.py", "x=3\n", "Update file")
        metrics = HistoryExtractor(self.repo, history_limit=1).extract_for_file(anchor, "a.py")
        self.assertEqual(metrics["file_change_count"], 1)
        self.assertEqual(metrics["history_coverage"]["status"], "truncated")
        self.assertIsNone(metrics["recent_change_frequency"])

    def test_shallow_clone_does_not_invent_boundary_insertions(self):
        self.commit("a.py", "x=1\n", "Add file")
        self.commit("a.py", "x=2\n", "Fix file")
        self.commit("a.py", "x=3\n", "Update file")
        shallow_path = Path(self.directory.name) / "shallow"
        with Repo.clone_from(self.root.as_uri(), shallow_path, depth=2) as shallow:
            metrics = HistoryExtractor(shallow).extract_for_file(shallow.head.commit, "a.py")
            self.assertEqual(metrics["history_coverage"]["status"], "truncated", metrics)
            self.assertTrue(metrics["history_coverage"]["is_shallow"])
            self.assertEqual(metrics["file_change_count"], 0)
            self.assertIsNone(metrics["last_change_lines_added"])

    def test_missing_path_and_failed_history_remain_unavailable(self):
        anchor = self.commit("a.py", "x=1\n", "Add file")
        missing = HistoryExtractor(self.repo).extract_for_file(anchor, "absent.py")
        self.assertEqual(missing["history_coverage"]["status"], "unavailable")
        self.assertTrue(all(missing[name] is None for name in PROCESS_FEATURES))
        anchor = self.commit("a.py", "x=2\n", "Update file")
        with patch.object(HistoryExtractor, "_changes", side_effect=RuntimeError("fixture failure")):
            failed = HistoryExtractor(self.repo).extract_for_file(anchor, "a.py")
        self.assertIsNone(failed["file_change_count"])
        self.assertEqual(failed["history_coverage"]["status"], "unavailable")

    def test_future_dated_ancestor_is_not_counted_as_recent(self):
        self.day = 20
        self.commit("a.py", "x=1\n", "Add file")
        self.day = 0
        anchor = self.commit("a.py", "x=2\n", "Update file")
        metrics = HistoryExtractor(self.repo).extract_for_file(anchor, "a.py")
        self.assertEqual(metrics["recent_file_change_count"], 0)
        self.assertIsNone(metrics["days_since_last_change"])
        self.assertIn("non_monotonic_commit_dates", metrics["history_coverage"]["reasons"])

    def test_numstat_binary_and_rename_paths(self):
        parsed = parse_numstat("-\t-\tbinary.py\0" + "0\t0\t\0old name.py\0new name.py\0")
        self.assertIsNone(parsed[0]["added"])
        self.assertEqual(parsed[1]["new_path"], "new name.py")


class FeatureCompatibilityTests(unittest.TestCase):
    def test_inherited_model_scores_stay_on_v1_inputs(self):
        from services.prediction_service import PredictionService
        service = PredictionService()
        raw = pd.read_csv(PROJECT_DIR / "ml_workspace/data/github_defect_dataset.csv", nrows=1)[service.feature_names]
        expected = service.model.predict_proba(transform_model_features(raw, service.feature_transform_stats))[:, 1]
        corrected = raw.copy() * 1000
        corrected["feature_schema_version"] = "source-v2"
        corrected["legacy_model_features"] = raw.to_dict(orient="records")
        result = service.predict(corrected)
        np.testing.assert_allclose(result.defect_risk_probability, expected)

    def test_shap_and_explanation_values_use_the_same_v1_inputs_as_prediction(self):
        from services.explanation_service import ExplanationService
        explainer = Mock()
        explainer.shap_values.return_value = np.array([[0.1, 0.5]])
        with patch("services.explanation_service.shap.TreeExplainer", return_value=explainer):
            service = ExplanationService(Mock(), ["loc", "returnQty"])
        frame = pd.DataFrame([{"loc": 99, "returnQty": 99, "feature_schema_version": "source-v2", "legacy_model_features": {"loc": 3, "returnQty": 7}}])
        result = service.explain(frame)
        self.assertIn("returnQty=7", result.iloc[0].top_contributing_metrics)
        self.assertEqual(explainer.shap_values.call_args.args[0].iloc[0].loc["loc"], 3)

    def test_old_sqlite_history_is_preserved_when_coverage_columns_are_added(self):
        from services.prediction_history_service import PredictionHistoryService
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "history.db")
            storage = PredictionHistoryService(path)
            identifier = storage.save_prediction({"repo_url": "local-fixture", "commit_sha": "fixture", "results": []})
            with storage._connect() as connection:
                connection.execute("ALTER TABLE prediction_runs DROP COLUMN scan_coverage")
                connection.execute("ALTER TABLE prediction_results DROP COLUMN feature_extraction")
            migrated = PredictionHistoryService(path).get_prediction(identifier)
            self.assertEqual(migrated["history_id"], identifier)
            self.assertEqual(migrated["scan_coverage"], {})

    def test_corrected_features_cannot_be_fed_silently_to_legacy_model(self):
        frame = pd.DataFrame([{"loc": 1, "feature_schema_version": "source-v2"}])
        with self.assertRaisesRegex(ValueError, "schema"):
            model_input_frame(frame, ["loc"])
        frame["legacy_model_features"] = [{"loc": 5}]
        self.assertEqual(model_input_frame(frame, ["loc"]).iloc[0]["loc"], 5)

    def test_transform_is_shared_and_preserves_inherited_numeric_behavior(self):
        from services.feature_transform_service import transform_model_features as backend_transform
        raw = pd.DataFrame({"file_change_count": [0, 2, 100], "loc": [1, 2, 3]})
        expected = np.log1p([0, 2, 50])
        np.testing.assert_allclose(transform_model_features(raw).file_change_count, expected)
        pd.testing.assert_frame_equal(transform_model_features(raw), backend_transform(raw))
        self.assertEqual(raw.file_change_count.tolist(), [0, 2, 100])

    def test_v2_append_refuses_an_inherited_csv_before_network(self):
        import append_multi_repo_dataset as append
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.csv"
            path.write_text("loc,defect\n1,0\n", encoding="utf-8")
            with patch.object(append, "DATASET_PATH", str(path)):
                with self.assertRaisesRegex(ValueError, "mix legacy"):
                    append.load_existing_dataset()

    def test_completed_history_with_no_previous_change_does_not_need_reenrichment(self):
        import enrich_dataset_process_metrics as enrich
        frame = pd.DataFrame([{**dict.fromkeys(PROCESS_FEATURES),
            'file_change_count': 0, 'file_bug_fix_count': 0, 'recent_file_change_count': 0,
            'author_file_change_count': 0, 'recent_change_frequency': 0,
            "history_coverage": '{"status":"complete"}'}])
        self.assertFalse(enrich.needs_enrichment(frame))

    def test_async_job_preserves_coverage_even_when_no_files_can_be_scanned(self):
        from services.defect_prediction_pipeline import PredictionResults
        from services.prediction_history_service import PredictionHistoryService
        from services.prediction_job_service import PredictionJobService
        coverage = {"eligible_files": 1, "scanned_files": 0, "unreadable_files": 1, "complete": False}
        pipeline = Mock()
        pipeline.prediction_service.prediction_threshold = 0.34
        pipeline.run.return_value = PredictionResults([], coverage)
        with tempfile.TemporaryDirectory() as directory:
            storage = PredictionHistoryService(str(Path(directory) / "history.db"))
            jobs = PredictionJobService(pipeline, storage, max_workers=1)
            try:
                started = jobs.start_job("local-fixture", "fixture")
                jobs.jobs[started["job_id"]]["future"].result(timeout=10)
                result = jobs.get_job(started["job_id"])
                self.assertEqual(result["status"], "completed")
                self.assertEqual(result["result"]["scan_coverage"], coverage)
                self.assertEqual(storage.get_prediction(result["history_id"])["scan_coverage"], coverage)
            finally:
                jobs.executor.shutdown(wait=True)


if __name__ == "__main__":
    unittest.main()
