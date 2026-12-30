"""Backend adapter for shared history extraction and explicit v1 compatibility."""
import pandas as pd
from git import Repo

from shared.legacy_metrics import LegacyProcessExtractor
from shared.process_metrics import BUG_KEYWORDS, HistoryExtractor


class ProcessMetricService:
    BUG_KEYWORDS = BUG_KEYWORDS

    def __init__(self, history_limit=200, recent_days=90):
        self.history_limit = history_limit
        self.recent_days = recent_days

    def enrich_with_process_metrics(self, metrics_df, repo_path, commit_sha):
        if metrics_df.empty:
            return metrics_df
        with Repo(repo_path) as repo:
            target = repo.commit(commit_sha)
            extractor = HistoryExtractor(repo, self.history_limit, self.recent_days)
            legacy = LegacyProcessExtractor(self.history_limit, self.recent_days)
            rows = []
            for _, row in metrics_df.iterrows():
                merged = row.to_dict()
                merged.update(extractor.extract_for_file(target, row['file_path']))
                if 'legacy_model_features' in merged:
                    merged['legacy_model_features'] = {**merged['legacy_model_features'], **legacy.extract_for_file(repo, target, row['file_path'])}
                rows.append(merged)
            enriched = pd.DataFrame(rows, dtype=object)
            enriched.attrs.update(metrics_df.attrs)
            return enriched

    def extract_for_file(self, repo, target_commit, file_path):
        return HistoryExtractor(repo, self.history_limit, self.recent_days).extract_for_file(target_commit, file_path)
