"""Verify saved model provenance, partition isolation and inference/metric replay."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import joblib
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from phase4_training import (
    FEATURE_COLUMNS, MODEL_NAMES, PROJECT_DIR, choose_threshold, choose_winner,
    file_hash, load_training_data, metrics, repository_split, prepare_cohort,
)
from shared.model_artifacts import read_json, verify_artifact_hashes


def assert_nested_close(actual, expected, path="result"):
    if isinstance(expected, dict):
        if set(actual) != set(expected):
            raise ValueError(f"Mismatched keys at {path}")
        for key, value in expected.items():
            assert_nested_close(actual[key], value, f"{path}.{key}")
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(f"Mismatched length at {path}")
        for i, value in enumerate(expected):
            assert_nested_close(actual[i], value, f"{path}[{i}]")
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        if not np.isclose(actual, expected, rtol=1e-10, atol=1e-12):
            raise ValueError(f"Mismatched value at {path}")
    elif actual != expected:
        raise ValueError(f"Mismatched value at {path}")


def validate_run(run_dir, dataset_dir, replay_models=True):
    run_dir, dataset_dir = Path(run_dir), Path(dataset_dir)
    manifest = verify_artifact_hashes(run_dir)
    if manifest["dataset_manifest_sha256"] != file_hash(dataset_dir / "dataset_manifest.json"):
        raise ValueError("Training dataset version changed")
    if any(file_hash(PROJECT_DIR / name) != digest for name, digest in manifest["source_code_sha256"].items()):
        raise ValueError("Training implementation differs from recorded code")
    frame, _ = load_training_data(dataset_dir)
    frame, exclusions = prepare_cohort(frame, dataset_dir)
    pd.testing.assert_frame_equal(pd.read_csv(run_dir / "cohort_exclusions.csv"), exclusions.reset_index(drop=True), check_dtype=False)
    protocol, selection = read_json(run_dir / "protocol.json"), read_json(run_dir / "selection.json")
    report = read_json(run_dir / "evaluation.json")
    search = read_json(run_dir / "search_results.json")
    parts, groups = repository_split(frame, protocol["seed"])
    if groups != protocol["repositories"] or selection["selection_uses_test"] is not False:
        raise ValueError("Invalid split/selection protocol")
    if choose_winner(selection["validation"]) != selection["selected_model"] or manifest["selected_model"] != selection["selected_model"] or report["selected_model"] != selection["selected_model"]:
        raise ValueError("Selected model differs from validation decision")
    splits = pd.read_csv(run_dir / "splits.csv")
    expected = pd.concat([p[["sample_id", "repo_url", "file_path", "source_commit_used", "snapshot_at", "defect"]].assign(split=name) for name, p in parts.items()])
    pd.testing.assert_frame_equal(splits.sort_values("sample_id").reset_index(drop=True), expected.sort_values("sample_id").reset_index(drop=True), check_dtype=False)
    if splits.groupby("repo_url").split.nunique().max() != 1:
        raise ValueError("A repository overlaps partitions")
    predictions = pd.read_csv(run_dir / "predictions.csv")
    replayed = 0
    with threadpool_limits(limits=protocol["threads"]):
        for model_id in MODEL_NAMES:
            best = max(search[model_id], key=lambda trial: trial["mean_repository_average_precision"])
            if best["parameters"] != selection["parameters"][model_id]:
                raise ValueError("Parameters were not selected by inner repository CV")
            for trial in search[model_id]:
                for fold in trial["folds"]:
                    if fold["heldout_repository"] in fold["fitting_repositories"] or set(fold["fitting_repositories"]) | {fold["heldout_repository"]} != set(groups["train"]):
                        raise ValueError("Inner fold repository leakage")
            model = joblib.load(run_dir / "models" / f"{model_id}.joblib") if replay_models else None
            if replay_models:
                # Median/scaler parameters must match ONLY training measurements.
                logged = np.log1p(parts["train"][FEATURE_COLUMNS].to_numpy(dtype=float))
                medians = np.array([np.nanmedian(c) if np.isfinite(c).any() else 0 for c in logged.T])
                np.testing.assert_allclose(model.named_steps["imputer"].statistics_, medians)
                if model_id == "logistic_regression":
                    np.testing.assert_allclose(model.named_steps["scaler"].mean_, np.where(np.isnan(logged), medians, logged).mean(axis=0))
            for split in ("validation", "test"):
                part = parts[split]
                recorded = predictions[(predictions.model_id == model_id) & (predictions.split == split)]
                if recorded.sample_id.duplicated().any() or set(recorded.sample_id) != set(part.sample_id):
                    raise ValueError("Prediction identities do not match split")
                recorded = recorded.set_index("sample_id").loc[part.sample_id]
                scores = recorded.risk_score.to_numpy()
                np.testing.assert_array_equal(recorded.defect.to_numpy(), part.defect.to_numpy())
                threshold = selection["thresholds"][model_id]
                np.testing.assert_allclose(recorded.threshold, threshold)
                np.testing.assert_array_equal(recorded.predicted_label, scores >= threshold)
                if replay_models:
                    np.testing.assert_allclose(model.predict_proba(part[FEATURE_COLUMNS])[:, 1], scores, rtol=1e-10, atol=1e-12)
                    replayed += len(part)
                calculated = metrics(part.defect, scores, threshold)
                actual = {k: v for k, v in report["models"][model_id][split].items() if k != "per_repository"}
                assert_nested_close(actual, calculated)
                if split == "validation":
                    assert_nested_close(selection["validation"][model_id], calculated)
                    if choose_threshold(part.defect, scores) != threshold:
                        raise ValueError("Threshold does not match validation-only rule")
                for repo in part.repo_url.unique():
                    mask = part.repo_url.eq(repo).to_numpy()
                    assert_nested_close(report["models"][model_id][split]["per_repository"][repo], metrics(part.defect.to_numpy()[mask], scores[mask], threshold))
    return {"valid": True, "models_checked": len(MODEL_NAMES), "predictions_replayed": replayed,
            "repository_overlap": False, "selected_model": selection["selected_model"], "network_used": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=PROJECT_DIR / "ml_workspace/results/phase4/run-001")
    parser.add_argument("--dataset-dir", type=Path, default=PROJECT_DIR / "ml_workspace/data/phase3")
    parser.add_argument("--no-model-replay", action="store_true", help="Check text exports without deserializing trusted local model files")
    args = parser.parse_args()
    result = validate_run(args.run_dir, args.dataset_dir, not args.no_model_replay)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
