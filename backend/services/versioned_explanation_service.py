"""Numerical SHAP on the exact fitted preprocessing, with a pinned reference."""
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import shap
from scipy.special import expit

from config import settings
from shared.model_artifacts import read_json
from shared.training_pipeline import FEATURE_COLUMNS


class VersionedExplanationService:
    def __init__(self, prediction_service, background_dir=None):
        self.prediction = prediction_service
        self.model = prediction_service.model
        self.model_id = prediction_service.model_id
        folder = Path(background_dir or Path(settings.ml_workspace_dir) / "results/phase5")
        self.reference = read_json(folder / "explanation_manifest.json")
        digest = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
        if self.reference["run_manifest_sha256"] != digest(prediction_service.run_dir / "run_manifest.json") or self.reference["background_sha256"] != digest(folder / "background.csv"):
            raise ValueError("SHAP reference does not match the fitted model run")
        if self.reference["background_partition"] != "train" or self.reference["model_feature_columns"] != FEATURE_COLUMNS:
            raise ValueError("SHAP reference must contain only the training feature contract")
        background = pd.read_csv(folder / "background.csv")
        train = pd.read_csv(prediction_service.run_dir / "splits.csv")
        if background.sample_id.tolist() != self.reference["sample_ids"] or background.sample_id.duplicated().any() or len(background) != self.reference["background_rows"] or not set(background.sample_id).issubset(set(train.loc[train.split.eq("train"), "sample_id"])) or not 1 <= len(background) <= 64:
            raise ValueError("Invalid training-only SHAP reference identities")
        transformed = self.model[:-1].transform(background[FEATURE_COLUMNS])
        classifier = self.model.named_steps["classifier"]
        self.units = "probability" if self.model_id == "random_forest" else "log_odds"
        if self.model_id == "logistic_regression":
            self.explainer = shap.LinearExplainer(classifier, transformed)
            self.explainer_type = "linear"
        else:
            self.explainer = shap.TreeExplainer(classifier, data=transformed,
                feature_perturbation="interventional", model_output="probability" if self.units == "probability" else "raw")
            self.explainer_type = "tree"

    def explain(self, frame):
        if frame.empty:
            return frame
        raw = frame[FEATURE_COLUMNS]
        transformed = self.model[:-1].transform(raw)
        try:
            explained = self.explainer(transformed)
            values, bases = np.asarray(explained.values), np.asarray(explained.base_values)
            if values.ndim == 3:  # RF: select positive-class probability.
                values, bases = values[:, :, 1], bases[:, 1]
            if values.shape != (len(frame), len(FEATURE_COLUMNS)) or bases.shape != (len(frame),):
                raise ValueError("Unexpected SHAP shape")
        except Exception as error:
            return self._unavailable(frame, f"SHAP computation failed ({type(error).__name__})")
        evidence, text, warnings = [], [], []
        classifier = self.model.named_steps["classifier"]
        if self.model_id == "logistic_regression":
            outputs = classifier.decision_function(transformed)
        elif self.model_id == "xgboost":
            outputs = classifier.predict(transformed, output_margin=True)
        else:
            outputs = frame.defect_risk_probability.to_numpy()
        for position, (_, row) in enumerate(frame.iterrows()):
            contributions = values[position].astype(float)
            base, output = float(bases[position]), float(outputs[position])
            reconstructed = base + float(contributions.sum())
            score = float(row.defect_risk_probability)
            reconstructed_score = float(expit(reconstructed)) if self.units == "log_odds" else reconstructed
            verified = (np.isfinite(contributions).all() and np.isfinite([base, output, reconstructed_score]).all()
                        and np.isclose(output, reconstructed, rtol=2e-5, atol=2e-5)
                        and np.isclose(score, reconstructed_score, rtol=2e-5, atol=2e-5))
            if not verified:
                evidence.append({"status": "unavailable", "reason": "SHAP additivity verification failed"})
                text.append("Numerical explanation unavailable: SHAP additivity verification failed.")
                warnings.append("Prediction retained; do not interpret the failed explanation.")
                continue
            factors = [{"feature": name, "raw_value": None if pd.isna(row[name]) else float(row[name]),
                        "transformed_value": float(transformed[position, index]),
                        "imputed": bool(pd.isna(row[name])), "shap_value": float(contributions[index])}
                       for index, name in enumerate(FEATURE_COLUMNS)]
            ordered = sorted(factors, key=lambda item: (-abs(item["shap_value"]), item["feature"]))
            evidence.append({"status": "ok", "method": self.explainer_type, "model_id": self.model_id,
                "units": self.units, "feature_space": "fitted log1p/imputed inputs; LR also standardized",
                "reference_partition": "train", "background_rows": self.reference["background_rows"],
                "background_sha256": self.reference["background_sha256"], "shap_version": shap.__version__,
                "base_value": base, "explained_output": output, "reconstructed_output": reconstructed,
                "predicted_score": score, "reconstructed_score": reconstructed_score,
                "additivity_error": abs(output - reconstructed), "additivity_verified": True,
                "contributions": factors, "top_features": [item["feature"] for item in ordered[:5]]})
            text.append("; ".join(f"{item['feature']} ({'imputed' if item['imputed'] else item['raw_value']}) pushed the model score {'higher' if item['shap_value'] > 0 else 'lower' if item['shap_value'] < 0 else 'by zero'}: SHAP {item['shap_value']:+.6g} {self.units}" for item in ordered[:5]))
            warnings.append("Uncalibrated pilot score; SHAP explains this model, not a proven defect or its cause.")
        frame["shap_explanation"], frame["top_contributing_metrics"], frame["confidence_warning"] = evidence, text, warnings
        return frame

    def _unavailable(self, frame, reason):
        frame["shap_explanation"] = [{"status": "unavailable", "reason": reason} for _ in range(len(frame))]
        frame["top_contributing_metrics"] = "Numerical explanation unavailable."
        frame["confidence_warning"] = reason + "; prediction score retained."
        return frame
