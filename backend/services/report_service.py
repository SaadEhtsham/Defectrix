import pandas as pd

from services.readable_explanation_service import ReadableExplanationService
from shared.feature_extraction import STATIC_FEATURES
from shared.process_metrics import PROCESS_FEATURES
from shared.source_paths import test_file_reason


class ReportService:

    def __init__(self):
        self.readable_explanation_service = ReadableExplanationService()

    def generate(self, prediction_df: pd.DataFrame) -> list:
        if prediction_df.empty:
            return []
        if "model_feature_schema" in prediction_df and prediction_df.model_feature_schema.eq("source-v2").all():
            return self._generate_versioned(prediction_df)

        prediction_df["risk_level"] = prediction_df["defect_risk_probability"].apply(
            self._get_risk_level
        )

        prediction_df["recommendation"] = prediction_df.apply(
            lambda row: self._get_recommendation(
                row["prediction_label"],
                row["risk_level"],
                row["defect_risk_probability"]
            ),
            axis=1
        )

        prediction_df["readable_explanation"] = prediction_df.apply(
            lambda row: self.readable_explanation_service.generate(
                row["top_contributing_metrics"],
                row["risk_level"],
                row["defect_risk_probability"]
            ),
            axis=1
        )
        prediction_df["is_potential_test_file"] = prediction_df["file_path"].apply(
            self._is_potential_test_file
        )
        prediction_df["test_file_reason"] = prediction_df["file_path"].apply(
            self._get_test_file_reason
        )
        prediction_df["feature_extraction"] = prediction_df.apply(self._feature_extraction, axis=1)

        output_columns = [
            "file_path",
            "language",
            "prediction_label",
            "defect_risk_probability",
            "risk_level",
            "recommendation",
            "file_change_count",
            "file_bug_fix_count",
            "recent_file_change_count",
            "days_since_last_change",
            "last_change_churn",
            "author_file_change_count",
            "top_contributing_metrics",
            "readable_explanation",
            "confidence_warning",
            "is_potential_test_file",
            "test_file_reason",
            "feature_extraction"
        ]

        for column in output_columns:
            if column not in prediction_df.columns:
                prediction_df[column] = ""

        result_df = prediction_df[output_columns].copy()

        result_df["defect_risk_probability"] = result_df[
            "defect_risk_probability"
        ].round(4)
        result_df["is_potential_test_file"] = result_df[
            "is_potential_test_file"
        ].apply(lambda value: bool(value))

        return result_df.to_dict(orient="records")

    def _generate_versioned(self, frame):
        from shared.risk_ranking import rank_results
        records = []
        for _, row in frame.iterrows():
            score = float(row.defect_risk_probability)
            risk = self._get_risk_level(score)
            result = {name: (None if pd.isna(row.get(name)) else int(row[name])) for name in
                ["file_change_count", "file_bug_fix_count", "recent_file_change_count",
                 "days_since_last_change", "last_change_churn", "author_file_change_count"]}
            result.update({"file_path": row.file_path, "language": row.language,
                "prediction_label": row.prediction_label, "defect_risk_probability": score,
                "prediction_threshold": float(row.prediction_threshold), "model_id": row.model_id,
                "risk_level": risk, "recommendation": "Prioritize source review and targeted tests" if row.defect_prediction else "Review as capacity allows; lower score does not establish defect-free code",
                "top_contributing_metrics": row.top_contributing_metrics,
                "readable_explanation": row.top_contributing_metrics,
                "confidence_warning": row.confidence_warning,
                "shap_explanation": row.shap_explanation,
                "is_potential_test_file": self._is_potential_test_file(row.file_path),
                "test_file_reason": self._get_test_file_reason(row.file_path),
                "feature_extraction": self._feature_extraction(row)})
            records.append(result)
        return rank_results(records)

    def _get_risk_level(self, probability: float) -> str:
        if probability >= 0.7:
            return "High"
        elif probability >= 0.4:
            return "Medium"
        else:
            return "Low"

    def _get_recommendation(self, label: str, risk: str, probability: float) -> str:
        if risk == "High" or label == "Defective":
            return "Review immediately before release"

        if risk == "Medium":
            return "Review key logic when time permits"

        return "Low priority, monitor if modified later"

    def _is_potential_test_file(self, file_path: str) -> bool:
        return bool(self._get_test_file_reason(file_path))

    def _get_test_file_reason(self, file_path: str) -> str:
        return test_file_reason(file_path)

    def _feature_extraction(self, row):
        if "feature_schema_version" not in row:
            return {}
        def value(name):
            item = row.get(name)
            return item if pd.notna(item) else None
        return {
            "schema_version": row["feature_schema_version"],
            "model_schema_version": row.get("model_feature_schema", "unknown"),
            "static_status": row.get("static_status", "unavailable"),
            "static_error": row.get("static_error", ""),
            "complexity_method": row.get("complexity_method", "unknown"),
            "static_metrics": {name: value(name) for name in STATIC_FEATURES},
            "process_metrics": {name: value(name) for name in [*PROCESS_FEATURES, "recent_change_frequency"]},
            "history_coverage": row.get("history_coverage", {}),
        }
