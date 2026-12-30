"""Offline explanation correctness checks, not predictive performance evaluation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "backend"))

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from services.versioned_prediction_service import VersionedPredictionService
from services.versioned_explanation_service import VersionedExplanationService
from shared.training_pipeline import FEATURE_COLUMNS, MODEL_NAMES


def validate():
    run = PROJECT_DIR / "ml_workspace/results/phase4/run-001"
    reference_dir = PROJECT_DIR / "ml_workspace/results/phase5"
    reference = json.loads((reference_dir / "explanation_manifest.json").read_text())
    assignments = pd.read_csv(run / "splits.csv")
    train_ids = assignments.loc[assignments.split.eq("train"), "sample_id"].tolist()
    expected = sorted(train_ids, key=lambda value: hashlib.sha256(f"phase5-background-42:{value}".encode()).hexdigest())[:64]
    if expected != reference["sample_ids"]:
        raise ValueError("Reference is not the recorded deterministic training-only sample")
    prepared = pd.read_csv(PROJECT_DIR / "ml_workspace/data/phase3/training.csv").set_index("sample_id")
    background = pd.read_csv(reference_dir / "background.csv").set_index("sample_id")
    pd.testing.assert_frame_equal(background, prepared.loc[expected, FEATURE_COLUMNS], check_dtype=False)
    raw = pd.read_csv(PROJECT_DIR / "ml_workspace/data/phase3/dataset.csv")
    probes = raw[raw.sample_id.isin(sorted(set(train_ids) - set(expected))[:8])].copy()
    probes["history_coverage"] = probes.history_coverage.map(json.loads)
    results = {}
    with threadpool_limits(limits=2):
        for model_id in MODEL_NAMES:
            prediction = VersionedPredictionService(model_id=model_id)
            explanation = VersionedExplanationService(prediction)
            explained = explanation.explain(prediction.predict(probes.copy()))
            if len(explained) != len(probes) or any(item["status"] != "ok" for item in explained.shap_explanation):
                raise ValueError(f"Explanation unavailable for {model_id}")
            results[model_id] = {
                "rows_checked": len(explained), "units": explanation.units,
                "max_output_additivity_error": max(item["additivity_error"] for item in explained.shap_explanation),
                "max_score_reconstruction_error": max(abs(item["reconstructed_score"] - item["predicted_score"]) for item in explained.shap_explanation),
                "all_verified": all(item["additivity_verified"] for item in explained.shap_explanation),
            }
    source_paths = ["backend/services/versioned_prediction_service.py", "backend/services/versioned_explanation_service.py", "shared/risk_ranking.py", "ml_workspace/scripts/prepare_shap_background.py", "ml_workspace/scripts/validate_shap.py"]
    return {"valid": True, "models": results, "background_rows": len(background),
            "background_partition": "train", "background_values_match_source": True,
            "network_used": False, "fit_performed": False,
            "purpose": "explanation reconstruction only; not model performance",
            "code_sha256": {p: hashlib.sha256((PROJECT_DIR / p).read_bytes()).hexdigest() for p in source_paths}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = validate()
    text = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text)
