"""Read/check local Phase 4 bundles; inference uses complete saved pipelines."""
import hashlib
import json
from pathlib import Path

from shared.training_pipeline import FEATURE_COLUMNS, MODEL_NAMES


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def verify_artifact_hashes(run_dir):
    run_dir = Path(run_dir).resolve()
    manifest = read_json(run_dir / "run_manifest.json")
    if manifest["feature_schema_version"] != "source-v2" or manifest["model_feature_columns"] != FEATURE_COLUMNS:
        raise ValueError("Unsupported model feature contract")
    required = {"protocol.json", "selection.json", "evaluation.json", "search_results.json", "splits.csv",
                "predictions.csv", "model_comparison.csv", "cohort_exclusions.csv", *[f"models/{name}.joblib" for name in MODEL_NAMES]}
    if not required.issubset(manifest["files"]):
        raise ValueError("Incomplete run manifest")
    for name, expected in manifest["files"].items():
        path = (run_dir / name).resolve()
        if not path.is_relative_to(run_dir) or not path.is_file():
            raise ValueError(f"Invalid or missing artifact: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected["sha256"]:
            raise ValueError(f"Artifact checksum mismatch: {name}")
    return manifest


def predict_saved(run_dir, features, model_id=None, feature_schema="source-v2"):
    """Caller provides corrected raw measurements, not legacy model inputs.

    Load only locally produced trusted joblib files. Hashes detect corruption,
    not malicious artifacts supplied with a forged manifest.
    """
    if feature_schema != "source-v2":
        raise ValueError("Only corrected source-v2 measurements are accepted")
    manifest = verify_artifact_hashes(run_dir)
    model_id = model_id or manifest["selected_model"]
    if model_id not in MODEL_NAMES:
        raise ValueError("Unknown model ID")
    import joblib
    model = joblib.load(Path(run_dir) / "models" / f"{model_id}.joblib")
    return model.predict_proba(features)[:, 1]


def evaluation_for_app(workspace_dir):
    """Optional read-only evidence, independent of the active legacy predictor."""
    run_dir = Path(workspace_dir) / "results/phase4/run-001"
    if not (run_dir / "run_manifest.json").is_file():
        return {"available": False, "application_model_replaced": False}
    try:
        verify_artifact_hashes(run_dir)
        return {"available": True, **read_json(run_dir / "evaluation.json")}
    except (ValueError, KeyError, OSError):
        return {"available": False, "application_model_replaced": False,
                "error": "Phase 4 artifact verification failed; run the offline validator"}
