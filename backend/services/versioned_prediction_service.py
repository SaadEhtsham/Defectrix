"""Use the Phase 4 pipeline on the corrected measurements it was fitted on."""
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from config import settings
from shared.model_artifacts import read_json, verify_artifact_hashes
from shared.training_pipeline import FEATURE_COLUMNS, MODEL_NAMES


class VersionedPredictionService:
    feature_schema = "source-v2"

    def __init__(self, run_dir=None, model_id=None):
        self.run_dir = Path(run_dir or Path(settings.ml_workspace_dir) / "results/phase4/run-001")
        self.manifest = verify_artifact_hashes(self.run_dir)
        self.model_id = model_id or self.manifest["selected_model"]
        if self.model_id not in MODEL_NAMES:
            raise ValueError("Unknown Phase 4 model")
        self.model_path = str(self.run_dir / "models" / f"{self.model_id}.joblib")
        self.features_path = str(self.run_dir / "run_manifest.json")
        self.threshold_path = str(self.run_dir / "selection.json")
        self.transform_stats_path = self.model_path  # Preprocessing is inside this pipeline.
        self.model = joblib.load(self.model_path)
        self.feature_names = FEATURE_COLUMNS
        self.feature_transform_stats = {}
        self.prediction_threshold = read_json(self.threshold_path)["thresholds"][self.model_id]
        self.metadata = {
            "model_id": self.model_id, "model_name": MODEL_NAMES[self.model_id],
            "feature_schema": self.feature_schema, "run_id": self.run_dir.name,
            "model_sha256": self.manifest["files"][f"models/{self.model_id}.joblib"]["sha256"],
            "target": "reviewed file correction in the next 90 days; not confirmed latent defects",
            "score_kind": "uncalibrated model risk score", "selected_using": "validation only",
            "default_threshold": self.prediction_threshold,
            "limitations": read_json(self.run_dir / "evaluation.json")["limitations"],
        }

    @staticmethod
    def exclusion_reason(row):
        if row.get("feature_schema_version") != "source-v2" or row.get("static_status") != "ok":
            return "unavailable_corrected_source_metrics"
        coverage = row.get("history_coverage", {})
        usable = coverage.get("status") == "complete" or (
            coverage.get("status") == "truncated" and coverage.get("is_shallow") is False
            and set(coverage.get("reasons", [])) == {"file_history_limit"}
        )
        return "" if usable else "incomplete_or_unavailable_history"

    def predict(self, metrics_df, prediction_threshold=None):
        threshold = self.prediction_threshold if prediction_threshold is None else float(prediction_threshold)
        if not math.isfinite(threshold) or not 0.01 <= threshold <= 0.99:
            raise ValueError("Threshold must be finite and between 0.01 and 0.99")
        missing = set(FEATURE_COLUMNS) - set(metrics_df.columns)
        if missing and not metrics_df.empty:
            raise ValueError(f"Missing corrected feature columns: {sorted(missing)}")
        reasons = metrics_df.apply(self.exclusion_reason, axis=1) if not metrics_df.empty else pd.Series(dtype=str)
        excluded = [{"file_path": metrics_df.loc[index, "file_path"], "reason": reason}
                    for index, reason in reasons.items() if reason]
        frame = metrics_df.loc[reasons.eq("")].copy() if not metrics_df.empty else metrics_df.copy()
        if not frame.empty:
            scores = self.model.predict_proba(frame[FEATURE_COLUMNS])[:, 1].astype(float)
            if not np.isfinite(scores).all():
                raise ValueError("Model returned non-finite scores")
            frame["defect_risk_probability"] = scores
            frame["defect_prediction"] = (scores >= threshold).astype(int)
            frame["prediction_label"] = frame.defect_prediction.map({0: "Non-defective", 1: "Defective"})
            frame["prediction_threshold"] = threshold
            frame["model_feature_schema"] = self.feature_schema
            frame["model_id"] = self.model_id
        frame.attrs["prediction_coverage"] = {
            "measured_files": len(metrics_df), "predicted_files": len(frame),
            "excluded_files": excluded, "complete": not excluded,
        }
        return frame
