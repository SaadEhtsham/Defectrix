"""Small synthetic fixtures test safeguards; they are not performance evidence."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import joblib
import numpy as np
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "ml_workspace/scripts"))

from shared.training_pipeline import FEATURE_COLUMNS, MODEL_NAMES, SourceFeatureTransform, make_model
from shared.model_artifacts import evaluation_for_app, predict_saved, verify_artifact_hashes
from phase4_training import (
    choose_threshold, choose_winner, inner_folds, metrics, prepare_cohort,
    repository_split, train, DEFAULT_CANDIDATES,
)
from snapshot_dataset import read_json


def fixture_frame():
    rows = []
    for repo in range(6):
        for row in range(8):
            values = {name: float((repo + row + i) % 9) for i, name in enumerate(FEATURE_COLUMNS)}
            rows.append({**values, "sample_id": f"{repo}-{row}", "repo_url": f"https://github.com/fixture/repo{repo}",
                         "file_path": f"file{row}.py", "source_commit_used": str(repo),
                         "snapshot_at": "2020-01-01T00:00:00Z", "defect": int(row == 7)})
    return pd.DataFrame(rows)


class TrainingSafeguardTests(unittest.TestCase):
    def test_repository_assignment_is_disjoint_deterministic_and_label_blind(self):
        frame = fixture_frame()
        parts, groups = repository_split(frame)
        changed = frame.sample(frac=1, random_state=12).copy()
        changed["defect"] = 1 - changed.defect
        self.assertEqual(groups, repository_split(changed)[1])
        for a, b in [("train", "validation"), ("train", "test"), ("validation", "test")]:
            self.assertFalse(set(parts[a].repo_url) & set(parts[b].repo_url))
            self.assertFalse(set(parts[a].sample_id) & set(parts[b].sample_id))

    def test_insufficient_class_support_fails_instead_of_trying_another_seed(self):
        frame = fixture_frame()
        frame.loc[frame.repo_url.isin(repository_split(frame)[1]["test"]), "defect"] = 0
        with self.assertRaisesRegex(ValueError, "Fixed test partition"):
            repository_split(frame)

    def test_inner_folds_hold_out_whole_training_repositories(self):
        parts, groups = repository_split(fixture_frame())
        folds = list(inner_folds(parts["train"]))
        self.assertEqual(len(folds), 3)
        for fitting, heldout in folds:
            self.assertFalse(set(fitting.repo_url) & set(heldout.repo_url))
            self.assertEqual(set(fitting.repo_url) | set(heldout.repo_url), set(groups["train"]))

    def test_preprocessing_does_not_learn_from_validation_or_fill_missing_early(self):
        x = fixture_frame().iloc[:8][FEATURE_COLUMNS].copy()
        x["loc"] = [1, 2, 3, 4, 5, 6, 7, np.nan]
        model = make_model("logistic_regression", {"C": 1}, [0] * 7 + [1])
        model.fit(x, [0] * 7 + [1])
        index = FEATURE_COLUMNS.index("loc")
        self.assertAlmostEqual(model.named_steps["imputer"].statistics_[index], np.log1p(4))
        before = model.named_steps["scaler"].mean_.copy()
        changed = x.copy()
        changed["loc"] = 1e9
        model.predict_proba(changed)
        np.testing.assert_array_equal(before, model.named_steps["scaler"].mean_)
        self.assertTrue(np.isnan(SourceFeatureTransform().fit_transform(x)[-1, index]))

    def test_all_missing_feature_retains_dimension_and_schema_is_strict(self):
        frame = fixture_frame().iloc[:8]
        x = frame[FEATURE_COLUMNS].copy()
        x["recent_change_frequency"] = np.nan
        model = make_model("logistic_regression", {"C": 1}, frame.defect)
        model.fit(x, frame.defect)
        self.assertEqual(len(model.named_steps["imputer"].statistics_), 25)
        with self.assertRaises(ValueError):
            model.predict_proba(x.assign(defect=1))
        with self.assertRaises(ValueError):
            model.predict_proba(x[list(reversed(FEATURE_COLUMNS))])
        x.iloc[0, 0] = -1
        with self.assertRaises(ValueError):
            model.predict_proba(x)

    def test_xgboost_imbalance_weight_uses_current_fold_only(self):
        model = make_model("xgboost", {"max_depth": 2}, [0, 0, 0, 1])
        self.assertEqual(model.named_steps["classifier"].get_params()["scale_pos_weight"], 3)
        model = make_model("xgboost", {"max_depth": 2}, [0, 1])
        self.assertEqual(model.named_steps["classifier"].get_params()["scale_pos_weight"], 1)

    def test_metrics_report_single_class_as_undefined_not_perfect_auc(self):
        result = metrics([0, 0], [0.1, 0.2], 0.5)
        self.assertIsNone(result["roc_auc"])
        self.assertIsNone(result["average_precision"])
        self.assertEqual(result["confusion_matrix"], [[2, 0], [0, 0]])
        self.assertEqual(result["f1"], 0)
        with self.assertRaises(ValueError):
            metrics([0, 1], [0.1, np.nan], 0.5)

    def test_threshold_and_winner_have_explicit_stable_ties(self):
        self.assertEqual(choose_threshold([0, 1], [0.1, 0.8]), 0.5)
        scores = {"random_forest": {"average_precision": 0.3, "f1": 0.4},
                  "xgboost": {"average_precision": 0.2, "f1": 0.9}}
        self.assertEqual(choose_winner(scores), "random_forest")

    def test_bundled_and_cross_repository_content_are_excluded_without_labels(self):
        frame = fixture_frame()
        raw = frame[["sample_id"]].copy()
        raw["source_sha256"] = raw.sample_id
        raw.loc[0, "source_sha256"] = "shared"
        raw.loc[8, "source_sha256"] = "shared"
        frame.loc[1, "file_path"] = "include/spdlog/fmt/bundled/format.h"
        with tempfile.TemporaryDirectory() as directory:
            raw.to_csv(Path(directory) / "dataset.csv", index=False)
            cohort, excluded = prepare_cohort(frame, directory)
            self.assertEqual(set(excluded.sample_id), {"0-0", "1-0", "0-1"})
            inverted = frame.copy()
            inverted["defect"] = 1 - inverted.defect
            self.assertEqual(set(prepare_cohort(inverted, directory)[0].sample_id), set(cohort.sample_id))

    def test_all_three_models_reload_with_identical_scores(self):
        frame = fixture_frame().iloc[:16]
        with tempfile.TemporaryDirectory() as directory:
            for name in MODEL_NAMES:
                with self.subTest(model=name):
                    model = make_model(name, DEFAULT_CANDIDATES[name][0], frame.defect, threads=1)
                    model.fit(frame[FEATURE_COLUMNS], frame.defect)
                    path = Path(directory) / f"{name}.joblib"
                    joblib.dump(model, path)
                    np.testing.assert_allclose(model.predict_proba(frame[FEATURE_COLUMNS]), joblib.load(path).predict_proba(frame[FEATURE_COLUMNS]))

    def test_full_run_freezes_selection_and_detects_artifact_tampering(self):
        frame = fixture_frame()
        exclusions = pd.DataFrame(columns=["sample_id", "repo_url", "file_path", "source_sha256", "reason"])
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / "dataset_manifest.json").write_text('{"test_fixture": true}')
            run = base / "results/phase4/run-001"
            with patch("phase4_training.load_training_data", return_value=(frame, {"warnings": []})), patch("phase4_training.prepare_cohort", return_value=(frame, exclusions)):
                report = train(base, run, threads=1, candidates={name: values[:1] for name, values in DEFAULT_CANDIDATES.items()})
            selection = read_json(run / "selection.json")
            self.assertFalse(selection["selection_uses_test"])
            self.assertEqual(report["selected_model"], choose_winner(selection["validation"]))
            self.assertTrue(evaluation_for_app(base)["available"])
            self.assertEqual(sum(name.endswith(".joblib") for name in verify_artifact_hashes(run)["files"]), 3)
            predicted = predict_saved(run, frame[FEATURE_COLUMNS])
            self.assertEqual(len(predicted), len(frame))
            with self.assertRaises(ValueError):
                predict_saved(run, frame[FEATURE_COLUMNS], feature_schema="legacy-v1")
            with self.assertRaises(FileExistsError):
                train(base, run)
            (run / "selection.json").write_text('{}')
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                verify_artifact_hashes(run)
            self.assertFalse(evaluation_for_app(base)["available"])

    def test_missing_optional_run_does_not_disable_application(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(evaluation_for_app(directory), {"available": False, "application_model_replaced": False})
