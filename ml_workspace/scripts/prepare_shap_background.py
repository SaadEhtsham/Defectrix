"""Pin a small training-only reference for Phase 5; never retrain models."""
import argparse
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import pandas as pd
from shared.model_artifacts import verify_artifact_hashes
from shared.training_pipeline import FEATURE_COLUMNS
from snapshot_dataset import PROJECT_DIR, read_json, write_json, file_hash


def prepare(run_dir, dataset_dir, output_dir, size=64):
    run_dir, dataset_dir, output_dir = Path(run_dir), Path(dataset_dir), Path(output_dir)
    if not 1 <= size <= 64:
        raise ValueError("Use between 1 and 64 background files")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("Preserve existing references; use a new directory")
    manifest = verify_artifact_hashes(run_dir)
    if file_hash(dataset_dir / "dataset_manifest.json") != manifest["dataset_manifest_sha256"]:
        raise ValueError("Dataset differs from the fitted run")
    data_manifest = read_json(dataset_dir / "dataset_manifest.json")
    if file_hash(dataset_dir / "training.csv") != data_manifest["files"]["training.csv"]["sha256"]:
        raise ValueError("Training CSV differs from provenance")
    assignments = pd.read_csv(run_dir / "splits.csv")
    ids = assignments.loc[assignments.split.eq("train"), "sample_id"].tolist()
    ids = sorted(ids, key=lambda item: hashlib.sha256(f"phase5-background-42:{item}".encode()).hexdigest())[:size]
    frame = pd.read_csv(dataset_dir / "training.csv").set_index("sample_id")
    background = frame.loc[ids, FEATURE_COLUMNS].reset_index()
    output_dir.mkdir(parents=True)
    background.to_csv(output_dir / "background.csv", index=False)
    write_json(output_dir / "explanation_manifest.json", {
        "schema_version": 1, "feature_schema_version": "source-v2",
        "model_feature_columns": FEATURE_COLUMNS, "background_rows": len(background),
        "sample_ids": ids, "background_partition": "train",
        "selection": "lowest SHA256(phase5-background-42:sample_id), independent of labels and prediction requests",
        "run_manifest_sha256": file_hash(run_dir / "run_manifest.json"),
        "background_sha256": file_hash(output_dir / "background.csv"),
        "dataset_manifest_sha256": manifest["dataset_manifest_sha256"],
        "fit_performed": False,
    })
    return len(background)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=PROJECT_DIR / "ml_workspace/results/phase4/run-001")
    parser.add_argument("--dataset-dir", type=Path, default=PROJECT_DIR / "ml_workspace/data/phase3")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_DIR / "ml_workspace/results/phase5")
    args = parser.parse_args()
    print(f"Pinned {prepare(args.run_dir, args.dataset_dir, args.output_dir)} training-only reference rows")
