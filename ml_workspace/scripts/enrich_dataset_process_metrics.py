import os
import shutil
import json

import pandas as pd
from git import Repo

from build_multi_repo_dataset import (
    clone_repository,
    extract_process_metrics,
    safe_repo_name,
)


DATASET_PATH = "data/github_defect_dataset_v2.csv"
BACKUP_PATH = "data/github_defect_dataset_v2_before_process_metrics.csv"
from shared.process_metrics import PROCESS_FEATURES
PROCESS_COLUMNS = [*PROCESS_FEATURES, "recent_change_frequency"]


def row_needs_enrichment(row):
    if any(column not in row for column in PROCESS_COLUMNS):
        return True
    count_columns = ['file_change_count', 'file_bug_fix_count', 'recent_file_change_count', 'author_file_change_count']
    if any(pd.isna(row[column]) for column in count_columns):
        return True
    coverage = row.get('history_coverage')
    if not isinstance(coverage, str):
        return True
    try:
        return json.loads(coverage).get('status') not in {'complete', 'truncated'}
    except (ValueError, AttributeError):
        return True


def needs_enrichment(df):
    return any(column not in df for column in PROCESS_COLUMNS) or any(row_needs_enrichment(row) for _, row in df.iterrows())


def enrich_dataset():
    if not os.path.exists(DATASET_PATH):
        raise FileNotFoundError(f"Dataset not found: {DATASET_PATH}")

    df = pd.read_csv(DATASET_PATH)
    if 'feature_schema_version' not in df or not df['feature_schema_version'].eq('source-v2').all():
        raise ValueError('Refusing to mix legacy and corrected feature schemas; Phase 3 must rebuild a versioned dataset.')


    missing_columns = any(column not in df for column in PROCESS_COLUMNS)
    for column in [*PROCESS_COLUMNS, 'history_coverage']:
        if column not in df.columns:
            df[column] = pd.Series([None] * len(df), dtype=object)
        else:
            df[column] = df[column].astype(object)

    if not missing_columns and not needs_enrichment(df):
        print("Dataset already contains process metrics. No changes required.")
        return

    shutil.copy2(DATASET_PATH, BACKUP_PATH)
    print(f"Backup created: {BACKUP_PATH}")

    repo_urls = df["repo_url"].dropna().unique().tolist()

    for repo_index, repo_url in enumerate(repo_urls, start=1):
        repo_name = safe_repo_name(repo_url)
        repo_dir = os.path.join("data", "process_metric_repos", repo_name)

        print(f"\n[{repo_index}/{len(repo_urls)}] Processing repository: {repo_url}")

        if os.path.exists(repo_dir):
            repo = Repo(repo_dir)
            repo.git.fetch("--all", "--tags", "--prune")
        else:
            repo = clone_repository(repo_url, repo_dir)

        repo_mask = df["repo_url"] == repo_url
        repo_rows = df[repo_mask]

        for row_number, (row_index, row) in enumerate(repo_rows.iterrows(), start=1):
            if row_number % 50 == 0:
                print(f"  Enriched {row_number}/{len(repo_rows)} rows")

            if not missing_columns and not row_needs_enrichment(row):
                continue

            try:
                commit = repo.commit(row["source_commit_used"])
                process_metrics = extract_process_metrics(repo, commit, row["file_path"])

                for column, value in process_metrics.items():
                    df.at[row_index, column] = json.dumps(value, sort_keys=True) if isinstance(value, dict) else value

            except Exception as error:
                print(
                    f"  Skipped {str(row.get('commit_sha', ''))[:8]} "
                    f"{row.get('file_path', '')}: {error}"
                )

    # Keep failed/absent history unavailable; never manufacture zero change counts.
    df.to_csv(DATASET_PATH, index=False)

    print("\nProcess metric enrichment completed.")
    print(f"Updated dataset: {DATASET_PATH}")
    print(f"Dataset shape: {df.shape}")


if __name__ == "__main__":
    # Phase 3 pins feature snapshots. In-place enrichment would invalidate provenance.
    # The legacy helper above remains available for archived v2 CSV workflows.
    from validate_dataset import main
    raise SystemExit(main())
