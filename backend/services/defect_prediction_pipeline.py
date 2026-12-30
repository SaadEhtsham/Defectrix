from services.github_service import GitHubService
from services.metric_extraction_service import MetricExtractionService
from services.process_metric_service import ProcessMetricService
from services.prediction_service import PredictionService
from services.explanation_service import ExplanationService
from services.report_service import ReportService
from config import settings


class PredictionResults(list):
    """Keep the existing list return type while carrying per-run scan coverage."""
    def __init__(self, results, scan_coverage, metadata=None):
        super().__init__(results)
        self.scan_coverage = scan_coverage
        self.metadata = metadata or {}


class DefectPredictionPipeline:
    def __init__(self, model_mode=None):
        self.github_service = GitHubService()
        self.metric_service = MetricExtractionService()
        self.process_metric_service = ProcessMetricService()
        mode = model_mode or settings.prediction_model_mode
        if mode == "versioned":
            from services.versioned_prediction_service import VersionedPredictionService
            from services.versioned_explanation_service import VersionedExplanationService
            self.prediction_service = VersionedPredictionService()
            self.explanation_service = VersionedExplanationService(self.prediction_service)
            self.metric_service = MetricExtractionService(include_legacy=False)
        elif mode == "legacy":
            self.prediction_service = PredictionService()
            self.explanation_service = ExplanationService(self.prediction_service.model,
                self.prediction_service.feature_names, self.prediction_service.feature_transform_stats)
        else:
            raise ValueError("Unknown prediction model mode")
        self.report_service = ReportService()

    def run(
        self,
        repo_url: str,
        commit_sha: str,
        prediction_threshold: float = None,
        use_personal_access_token: bool = False,
        github_token: str = None,
        progress_callback=None
    ) -> list:
        repo_path = None

        try:
            self._report_progress(
                progress_callback,
                "cloning",
                15,
                "Cloning repository and checking out the selected commit"
            )
            repo_path = self.github_service.clone_and_checkout(
                repo_url,
                commit_sha,
                use_personal_access_token=use_personal_access_token,
                github_token=github_token
            )

            self._report_progress(
                progress_callback,
                "extracting_metrics",
                40,
                "Scanning all supported source files in the selected commit"
            )
            metrics_df = self.metric_service.extract_from_project(
                repo_path
            )
            scan_coverage = metrics_df.attrs.get("scan_coverage", {})

            if metrics_df.empty:
                self._report_progress(
                    progress_callback,
                    "completed",
                    100,
                    "No supported source files were found"
                )
                return PredictionResults([], scan_coverage, self._metadata())

            self._report_progress(
                progress_callback,
                "extracting_process_metrics",
                55,
                "Extracting commit-history process metrics for each file"
            )
            metrics_df = self.process_metric_service.enrich_with_process_metrics(
                metrics_df=metrics_df,
                repo_path=repo_path,
                commit_sha=commit_sha
            )

            self._report_progress(
                progress_callback,
                "predicting",
                72,
                "Running the trained defect prediction model"
            )
            prediction_df = self.prediction_service.predict(
                metrics_df,
                prediction_threshold=prediction_threshold
            )

            self._report_progress(
                progress_callback,
                "explaining",
                86,
                "Generating SHAP-based metric explanations"
            )
            explained_df = self.explanation_service.explain(prediction_df)

            self._report_progress(
                progress_callback,
                "generating_report",
                95,
                "Preparing prediction report"
            )
            final_result = self.report_service.generate(explained_df)

            self._report_progress(
                progress_callback,
                "completed",
                100,
                "Prediction completed"
            )
            return PredictionResults(final_result, scan_coverage,
                self._metadata(prediction_df.attrs.get("prediction_coverage", {})))

        finally:
            if repo_path:
                self.github_service.cleanup_repo(repo_path)

    def _report_progress(
        self,
        progress_callback,
        stage: str,
        percent: int,
        message: str
    ):
        if progress_callback:
            progress_callback(stage, percent, message)

    def _metadata(self, coverage=None):
        metadata = getattr(self.prediction_service, "metadata", None)
        return {"model_metadata": metadata, "prediction_coverage": coverage or {}} if metadata else {}
