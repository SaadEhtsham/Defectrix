"""Repository-isolated model selection and evaluation; preserve application artifacts."""
from datetime import datetime, timezone
from importlib import metadata
import hashlib
from pathlib import Path
import platform
import sys

PROJECT_DIR = Path(__file__).resolve().parents[2]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score, average_precision_score, brier_score_loss, confusion_matrix,
    f1_score, log_loss, precision_score, recall_score, roc_auc_score,
)
from threadpoolctl import threadpool_limits
from shared.training_pipeline import FEATURE_COLUMNS, MODEL_NAMES, make_model
from snapshot_dataset import read_json, write_json, file_hash
from validate_dataset import validate_bundle

DEFAULT_CANDIDATES = {
    "logistic_regression": [{"C": 0.1}, {"C": 1.0}],
    "random_forest": [{"max_depth": 4}, {"max_depth": 8}],
    "xgboost": [{"max_depth": 2}, {"max_depth": 3}],
}
LIMITATIONS = [
    "Pilot corpus: only 12 assistant-reviewed positive file snapshots; no human-verified ground truth.",
    "Outcome is a reviewed correction within 90 days, not proven latent defect presence at the source snapshot.",
    "Unresolved candidates are censored; keyword screening and review coverage can bias the labeled subset.",
    "Only six repositories and one validation repository; language/domain effects and repeated snapshots limit generalization.",
    "Class weighting and very few positives mean scores are uncalibrated; do not interpret as confirmed defect probabilities.",
    "All three models share one test set after choices freeze; results must not drive further tuning on this split.",
    "Repository isolation does not guarantee independence of copied code or shared upstream dependencies.",
]


def repository_split(frame, seed=42):
    """Hash URLs, never labels: half train, one validation, remaining test (>=2)."""
    repos = sorted(frame.repo_url.unique(), key=lambda r: hashlib.sha256(f"{seed}:{r}".encode()).hexdigest())
    if len(repos) < 6:
        raise ValueError("At least six repositories are required for this fixed protocol")
    n_train = len(repos) // 2
    groups = {"train": repos[:n_train], "validation": repos[n_train:n_train + 1], "test": repos[n_train + 1:]}
    partitions = {name: frame[frame.repo_url.isin(urls)].copy() for name, urls in groups.items()}
    for name, part in partitions.items():
        if set(part.defect.unique()) != {0, 1}:
            raise ValueError(f"Fixed {name} partition lacks both classes; improve the corpus, do not search seeds")
    if frame.sample_id.duplicated().any():
        raise ValueError("Duplicate sample identities")
    return partitions, groups


def inner_folds(train):
    """Leave one training repository out, fitting preprocessing anew each fold."""
    for repo in sorted(train.repo_url.unique()):
        fitting, heldout = train[train.repo_url != repo], train[train.repo_url == repo]
        if set(fitting.defect.unique()) != {0, 1} or set(heldout.defect.unique()) != {0, 1}:
            raise ValueError("Inner repository folds require both classes; expand the corpus")
        yield fitting, heldout


def metrics(y, scores, threshold):
    y, scores = np.asarray(y), np.asarray(scores, dtype=float)
    if not np.isfinite(scores).all() or ((scores < 0) | (scores > 1)).any():
        raise ValueError("Scores must be finite and between zero and one")
    predicted = (scores >= threshold).astype(int)
    both = len(np.unique(y)) == 2
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[0, 1]).ravel()
    return {
        "rows": len(y), "positive_support": int((y == 1).sum()),
        "negative_support": int((y == 0).sum()), "positive_prevalence": float(np.mean(y)),
        "threshold": float(threshold), "accuracy": float(accuracy_score(y, predicted)),
        "precision": float(precision_score(y, predicted, zero_division=0)),
        "recall": float(recall_score(y, predicted, zero_division=0)),
        "f1": float(f1_score(y, predicted, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, scores)) if both else None,
        # AP is explicitly named; it is not trapezoidal PR curve area.
        "average_precision": float(average_precision_score(y, scores)) if both else None,
        "balanced_accuracy": float((tp / (tp + fn) + tn / (tn + fp)) / 2) if both else None,
        "brier_score": float(brier_score_loss(y, scores)),
        "log_loss": float(log_loss(y, scores, labels=[0, 1])),
        "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "predicted_positive": int(predicted.sum()),
    }


def choose_threshold(y, scores):
    # Validation-only fixed grid; prefer closest to 0.5, then higher, on ties.
    grid = np.round(np.linspace(0.01, 0.99, 99), 2)
    threshold = max(grid, key=lambda t: (f1_score(y, np.asarray(scores) >= t, zero_division=0), -abs(t - 0.5), t))
    return float(round(threshold, 2))


def choose_winner(validation):
    # Ranking (AP) first, validation F1 second, stable ID for exact ties.
    return sorted(validation, key=lambda name: (-validation[name]["average_precision"], -validation[name]["f1"], name))[0]


def tune_model(model_id, train, candidates, seed, threads):
    search = []
    for parameters in candidates:
        folds = []
        for fitting, heldout in inner_folds(train):
            model = make_model(model_id, parameters, fitting.defect, seed, threads)
            model.fit(fitting[FEATURE_COLUMNS], fitting.defect)
            scores = model.predict_proba(heldout[FEATURE_COLUMNS])[:, 1]
            folds.append({"fitting_repositories": sorted(fitting.repo_url.unique()),
                          "heldout_repository": heldout.repo_url.iloc[0],
                          "fitting_rows": len(fitting), "fitting_positive": int(fitting.defect.sum()),
                          "heldout_rows": len(heldout), "heldout_positive": int(heldout.defect.sum()),
                          "average_precision": float(average_precision_score(heldout.defect, scores))})
        search.append({"parameters": parameters, "folds": folds,
                       "mean_repository_average_precision": float(np.mean([f["average_precision"] for f in folds]))})
    best = max(search, key=lambda item: item["mean_repository_average_precision"])
    model = make_model(model_id, best["parameters"], train.defect, seed, threads)
    model.fit(train[FEATURE_COLUMNS], train.defect)
    return model, best["parameters"], search


def load_training_data(dataset_dir):
    verification = validate_bundle(dataset_dir)
    if not verification["valid"]:
        raise ValueError(f"Dataset validation failed: {verification['errors']}")
    manifest = read_json(Path(dataset_dir) / "dataset_manifest.json")
    if manifest["feature_schema_version"] != "source-v2" or manifest["model_feature_columns"] != FEATURE_COLUMNS:
        raise ValueError("Only the validated source-v2 allowlist is accepted")
    frame = pd.read_csv(Path(dataset_dir) / "training.csv")
    all_rows = pd.read_csv(Path(dataset_dir) / "dataset.csv")
    expected = all_rows.loc[all_rows.training_eligible, frame.columns].set_index("sample_id").sort_index()
    actual = frame.set_index("sample_id").sort_index()
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False, rtol=1e-12, atol=1e-12)
    if not frame.defect.isin([0, 1]).all():
        raise ValueError("Only labeled eligible rows may enter training")
    return frame, verification


def prepare_cohort(frame, dataset_dir):
    """Label-independent exclusions before splitting, without changing Phase 3."""
    raw = pd.read_csv(Path(dataset_dir) / "dataset.csv").set_index("sample_id")
    cohort = frame.copy()
    cohort["source_sha256"] = cohort.sample_id.map(raw.source_sha256)
    if cohort.source_sha256.isna().any():
        raise ValueError("Missing source digest")
    # Bundled upstream libraries can leak near-duplicates even when hashes differ.
    bundled = cohort.file_path.map(lambda path: bool(set(path.replace("\\", "/").lower().split("/")) & {"bundled", "vendor", "vendored", "third_party", "third-party", "external"}))
    counts = cohort.groupby("source_sha256").repo_url.nunique()
    duplicated = cohort.source_sha256.isin(counts[counts > 1].index)
    excluded = cohort[bundled | duplicated][["sample_id", "repo_url", "file_path", "source_sha256"]].copy()
    excluded["reason"] = [";".join(reason for flag, reason in [(bundled.loc[i], "bundled_third_party_path"), (duplicated.loc[i], "identical_source_in_multiple_repositories")] if flag) for i in excluded.index]
    return cohort[~(bundled | duplicated)].drop(columns="source_sha256"), excluded


def train(dataset_dir, output_dir, seed=42, threads=2, candidates=None):
    output_dir, dataset_dir = Path(output_dir), Path(dataset_dir)
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("Choose a new empty run directory; existing experiments are immutable")
    if threads not in (1, 2):
        raise ValueError("Use one or two threads")
    candidates = DEFAULT_CANDIDATES if candidates is None else candidates
    if set(candidates) != set(MODEL_NAMES) or any(not values for values in candidates.values()):
        raise ValueError("Exactly three nonempty model searches are required")
    frame, validation_report = load_training_data(dataset_dir)
    frame, exclusions = prepare_cohort(frame, dataset_dir)
    parts, groups = repository_split(frame, seed)
    list(inner_folds(parts["train"]))  # Fail before fitting if unsuitable.
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "models").mkdir()
    sources = ["shared/training_pipeline.py", "ml_workspace/scripts/phase4_training.py", "ml_workspace/scripts/train_github_dataset_model.py"]
    code_hashes = {p: file_hash(PROJECT_DIR / p) for p in sources}
    write_json(output_dir / "protocol.json", {
        "seed": seed, "threads": threads, "candidate_grid": candidates,
        "split_policy": "SHA256(seed:repo_url) order, first half train, next one validation, remaining test; label-blind assignment",
        "repositories": groups,
        "inner_cv": "leave-one-training-repository-out; mean repository average precision",
        "threshold_selection": "validation F1 on fixed 0.01..0.99 grid; tie nearest 0.5 then higher",
        "model_selection": "validation average precision, then validation F1, then lexical model ID",
        "refit": "training partition only; validation/test never merged into fitting",
        "preprocessing": "allowlist -> log1p (NaN retained) -> train-fold median imputation (all-missing=0) -> LR-only standard scaling",
        "imbalance": "LR/RF balanced class weights; XGBoost negative/positive ratio from each fitting fold; no oversampling",
        "source_code_sha256": code_hashes,
        "dataset_manifest_sha256": file_hash(dataset_dir / "dataset_manifest.json"),
        "features": FEATURE_COLUMNS, "limitations": LIMITATIONS,
        "cohort_policy": "exclude bundled/vendor/external path segments and all exact source digests appearing in multiple repositories, before label-blind split",
        "cohort_excluded_rows": len(exclusions),
    })
    exclusions.to_csv(output_dir / "cohort_exclusions.csv", index=False)
    assignments = pd.concat([part[["sample_id", "repo_url", "file_path", "source_commit_used", "snapshot_at", "defect"]].assign(split=name) for name, part in parts.items()])
    assignments.to_csv(output_dir / "splits.csv", index=False)
    models, thresholds, validation, search, selected_params = {}, {}, {}, {}, {}
    with threadpool_limits(limits=threads):
        for model_id in MODEL_NAMES:
            print(f"Fitting {MODEL_NAMES[model_id]} with repository-held-out folds", flush=True)
            model, parameters, trials = tune_model(model_id, parts["train"], candidates[model_id], seed, threads)
            scores = model.predict_proba(parts["validation"][FEATURE_COLUMNS])[:, 1]
            threshold = choose_threshold(parts["validation"].defect, scores)
            models[model_id], thresholds[model_id] = model, threshold
            validation[model_id] = metrics(parts["validation"].defect, scores, threshold)
            search[model_id], selected_params[model_id] = trials, parameters
            joblib.dump(model, output_dir / "models" / f"{model_id}.joblib", compress=3)
        winner = choose_winner(validation)
        # Freeze every decision before predicting on test repositories.
        selection = {"selected_model": winner, "selected_model_name": MODEL_NAMES[winner],
                     "thresholds": thresholds, "parameters": selected_params,
                     "validation": validation, "selection_uses_test": False}
        write_json(output_dir / "selection.json", selection)
        write_json(output_dir / "search_results.json", search)
        evaluations, predictions = {}, []
        for model_id, model in models.items():
            evaluations[model_id] = {"name": MODEL_NAMES[model_id]}
            for split in ("validation", "test"):
                part = parts[split]
                scores = model.predict_proba(part[FEATURE_COLUMNS])[:, 1]
                summary = metrics(part.defect, scores, thresholds[model_id])
                per_repo = {}
                for repo in sorted(part.repo_url.unique()):
                    mask = part.repo_url.eq(repo).to_numpy()
                    per_repo[repo] = metrics(part.defect.to_numpy()[mask], scores[mask], thresholds[model_id])
                evaluations[model_id][split] = {**summary, "per_repository": per_repo}
                prediction = part[["sample_id", "repo_url", "file_path", "defect"]].copy()
                prediction["model_id"], prediction["split"] = model_id, split
                prediction["risk_score"], prediction["threshold"] = scores, thresholds[model_id]
                prediction["predicted_label"] = (scores >= thresholds[model_id]).astype(int)
                predictions.append(prediction)
        test_y = parts["test"].defect
        prevalence = float(parts["train"].defect.mean())
        baselines = {"always_negative": metrics(test_y, np.zeros(len(test_y)), 0.5),
                     "constant_training_prevalence": metrics(test_y, np.full(len(test_y), prevalence), 0.5)}
    pd.concat(predictions).to_csv(output_dir / "predictions.csv", index=False)
    comparison = [{"model_id": model_id, "model": MODEL_NAMES[model_id], "selected_on_validation": model_id == winner,
                   "validation_average_precision": validation[model_id]["average_precision"],
                   **{k: v for k, v in values["test"].items() if k not in {"per_repository", "confusion_matrix"}}}
                  for model_id, values in evaluations.items()]
    pd.DataFrame(comparison).to_csv(output_dir / "model_comparison.csv", index=False)
    split_summary = {name: {"rows": len(part), "positive": int(part.defect.sum()), "negative": int((part.defect == 0).sum()), "repositories": groups[name]} for name, part in parts.items()}
    report = {"schema_version": 1, "feature_schema_version": "source-v2", "label_schema_version": "snapshot-future-fix-v3",
              "application_model_replaced": False, "status": "pilot evaluation; uncalibrated scores",
              "selected_model": winner, "selected_model_name": MODEL_NAMES[winner],
              "selection_rule": "validation average precision, validation F1, lexical ID; never test performance",
              "split_summary": split_summary, "models": evaluations, "test_baselines": baselines,
              "cohort_excluded_rows": len(exclusions),
              "limitations": LIMITATIONS, "dataset_warnings": validation_report["warnings"]}
    write_json(output_dir / "evaluation.json", report)
    if any(file_hash(PROJECT_DIR / path) != digest for path, digest in code_hashes.items()):
        raise RuntimeError("Training code changed during this run; do not publish these artifacts")
    files = sorted(path for path in output_dir.rglob("*") if path.is_file())
    write_json(output_dir / "run_manifest.json", {
        "schema_version": 1, "created_at": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(), "platform": platform.platform(),
        "packages": {name: metadata.version(name) for name in ["numpy", "pandas", "scikit-learn", "xgboost", "joblib", "threadpoolctl"]},
        "feature_schema_version": "source-v2", "label_schema_version": "snapshot-future-fix-v3",
        "model_feature_columns": FEATURE_COLUMNS, "selected_model": winner,
        "dataset_manifest_sha256": file_hash(dataset_dir / "dataset_manifest.json"),
        "source_code_sha256": code_hashes,
        "files": {path.relative_to(output_dir).as_posix(): {"sha256": file_hash(path), "bytes": path.stat().st_size} for path in files},
        "network_used": False, "application_model_replaced": False,
    })
    return report
