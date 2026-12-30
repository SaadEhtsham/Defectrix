"""Read-only Python tools bound to one server-stored scan, never LLM-supplied scores."""
import numpy as np
import pandas as pd

from shared.risk_ranking import rank_results
from shared.training_pipeline import FEATURE_COLUMNS


TOOL_NAMES = ("run_prediction", "get_top_five_files", "get_shap_explanations")
TOOL_DEFINITIONS = [{"type": "function", "function": {
    "name": name, "description": description,
    "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
}} for name, description in zip(TOOL_NAMES, (
    "Re-run the actual local model on the bound scan's saved measurements and verify its scores.",
    "Return up to five highest-scored files, with local opaque file IDs and actual ranks/scores.",
    "Retrieve real numerical SHAP for those files, with units, signed factors and verified additivity.",
))]


class ReviewEvidenceError(ValueError):
    pass


class PredictionReviewTools:
    def __init__(self, prediction, prediction_service, explanation_service):
        self.saved = prediction
        self.predictor = prediction_service
        self.explainer = explanation_service
        self.frame = None
        self.top = None
        self.shap = None
        self.trace = []

    def call(self, name, arguments):
        if name not in TOOL_NAMES or arguments != {}:
            raise ReviewEvidenceError("Only bound, argument-free review tools are available")
        result = getattr(self, name)()
        self.trace.append(name)
        return result

    def run_prediction(self):
        if self.frame is None:
            metadata = self.saved.get("model_metadata") or {}
            active = getattr(self.predictor, "metadata", {})
            if metadata.get("feature_schema") != "source-v2" or not active or any(
                metadata.get(name) != active.get(name) for name in ("model_id", "model_sha256")
            ):
                raise ReviewEvidenceError("This scan does not match the active versioned model; run a new scan")
            rows = []
            for row in self.saved["results"]:
                extraction = row.get("feature_extraction") or {}
                values = {**extraction.get("static_metrics", {}), **extraction.get("process_metrics", {})}
                if extraction.get("schema_version") != "source-v2" or not set(FEATURE_COLUMNS).issubset(values):
                    raise ReviewEvidenceError("Saved measurements are incomplete; run a new scan")
                rows.append({**{name: values[name] for name in FEATURE_COLUMNS},
                    "file_path": row["file_path"], "feature_schema_version": "source-v2",
                    "static_status": extraction.get("static_status"),
                    "history_coverage": extraction.get("history_coverage", {})})
            frame = pd.DataFrame(rows)
            try:
                predicted = self.predictor.predict(frame, self.saved.get("prediction_threshold"))
            except (ValueError, TypeError) as error:
                raise ReviewEvidenceError("Saved measurements cannot be replayed; run a new scan") from error
            if len(predicted) != len(rows):
                raise ReviewEvidenceError("Some saved predictions no longer meet the measurement policy")
            expected = {r["file_path"]: r["defect_risk_probability"] for r in self.saved["results"]}
            if len(expected) != len(rows) or any(not np.isclose(float(row.defect_risk_probability), expected[row.file_path], atol=1e-10, rtol=1e-10) for _, row in predicted.iterrows()):
                raise ReviewEvidenceError("Stored scores differ from the model replay; run a new scan")
            self.frame = predicted
        return {"predicted_files": len(self.frame), "model_id": self.predictor.model_id,
                "score_kind": "uncalibrated risk score", "scores_match_saved_scan": True}

    def get_top_five_files(self):
        if self.frame is None:
            raise ReviewEvidenceError("run_prediction must be called first")
        if self.top is None:
            rows = [{"file_path": row.file_path, "defect_risk_probability": float(row.defect_risk_probability)} for _, row in self.frame.iterrows()]
            self.top = [{**row, "file_id": f"F{i}"} for i, row in enumerate(rank_results(rows)[:5], 1)]
        # Paths and repository text are not sent to the LLM.
        return [{"file_id": row["file_id"], "risk_rank": row["risk_rank"],
                 "risk_score": row["defect_risk_probability"]} for row in self.top]

    def get_shap_explanations(self):
        if self.frame is None:
            raise ReviewEvidenceError("run_prediction must be called first")
        self.get_top_five_files()
        if self.shap is None:
            if not self.top:
                self.shap = {}
            else:
                selected = self.frame.set_index("file_path", drop=False).loc[[r["file_path"] for r in self.top]].copy()
                explained = self.explainer.explain(selected)
                self.shap = {row["file_id"]: explained.loc[row["file_path"], "shap_explanation"] for row in self.top}
        compact = {}
        for file_id, explanation in self.shap.items():
            if explanation.get("status") != "ok" or not explanation.get("additivity_verified"):
                compact[file_id] = {"status": "unavailable"}
                continue
            factors = sorted(explanation["contributions"], key=lambda c: (-abs(c["shap_value"]), c["feature"]))[:3]
            compact[file_id] = {"status": "ok", "units": explanation["units"],
                "base_value": explanation["base_value"], "reconstructed_score": explanation["reconstructed_score"],
                "additivity_verified": True,
                "factors": [{"feature": c["feature"], "shap_value": c["shap_value"], "imputed": c["imputed"]} for c in factors]}
        return compact

    def ensure_evidence(self):
        for name in TOOL_NAMES:
            if name not in self.trace:
                self.call(name, {})
