"""Archived Phase 2 keyword-label builder; not a Phase 3 dataset.
Retained for reference, not used by the corrected collection command.
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import shutil
import re
import tempfile
import pandas as pd
from git import Repo

from extract_java_metrics import SUPPORTED_SOURCE_EXTENSIONS, extract_metrics_from_source
from shared.source_paths import is_supported_source_path, safe_source_file
from shared.process_metrics import HistoryExtractor, is_bug_fix_message, author_key, utc
import json


NON_BUG_KEYWORDS = [
    "feature", "refactor", "docs", "style",
    "cleanup", "rename", "format", "comment",
    "update", "add", "remove", "improve"
]

BOT_AUTHOR_KEYWORDS = [
    "dependabot",
    "renovate",
    "github-actions",
    "pre-commit-ci"
]

PROCESS_HISTORY_LIMIT = 200
RECENT_CHANGE_DAYS = 90


def is_bug_fix_commit(message):
    return is_bug_fix_message(message)


def is_non_bug_commit(message):
    message = message.lower()
    return any(re.search(rf"\b{re.escape(keyword)}\b", message) for keyword in NON_BUG_KEYWORDS)


def is_merge_commit(commit):
    return len(commit.parents) > 1


def is_merge_message(message):
    message = message.lower()
    merge_keywords = [
        "merge branch", "merge pull request", "merge remote",
        "merge origin", "merge main", "merge master",
        "merged", "resolving conflicts", "resolved conflict", "conflict"
    ]
    return any(keyword in message for keyword in merge_keywords)


def is_bot_commit(commit):
    author_text = f"{commit.author.name} {commit.author.email}".lower()
    return any(keyword in author_text for keyword in BOT_AUTHOR_KEYWORDS)


def should_exclude_file(file_path):
    # Test files are included and flagged consistently in collection and serving.
    return not is_supported_source_path(file_path)


def safe_repo_name(repo_url):
    name = repo_url.rstrip("/").replace(".git", "").split("/")[-1]
    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", name)
    return safe_name[:24]


def clone_repository(repo_url, output_dir):
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)

    print(f"\nCloning repository: {repo_url}")
    repo = Repo.clone_from(
        repo_url,
        output_dir,
        multi_options=["--config", "core.longpaths=true"],
        allow_unsafe_options=True
    )
    repo.git.config("core.longpaths", "true")
    return repo


def get_changed_source_files(commit):
    changed_files = []

    if not commit.parents:
        return changed_files

    parent = commit.parents[0]
    diffs = parent.diff(commit)

    for diff in diffs:
        file_path = diff.b_path

        if not file_path:
            continue

        if should_exclude_file(file_path):
            continue

        changed_files.append(file_path)

    return changed_files


def to_git_path(file_path):
    return str(file_path).replace('\\', '/')


def as_utc(value):
    return utc(value)


def get_file_history(repo, commit_sha, file_path):
    hashes = repo.git.log('--follow', '--first-parent', '--format=%H',
        f'--max-count={PROCESS_HISTORY_LIMIT}', commit_sha, '--', f':(literal){to_git_path(file_path)}').splitlines()
    return [repo.commit(sha) for sha in hashes]


def get_file_stats(commit, file_path):
    changes = HistoryExtractor(commit.repo)._changes(commit)
    item = next((c for c in changes if c['new_path'] == to_git_path(file_path)), None)
    return {'lines_added': item['added'] if item else None,
            'lines_deleted': item['deleted'] if item else None,
            'code_churn': item['added'] + item['deleted'] if item and item['added'] is not None and item['deleted'] is not None else None}


def extract_process_metrics(repo, commit, file_path, extractor=None):
    extractor = extractor or HistoryExtractor(repo, PROCESS_HISTORY_LIMIT, RECENT_CHANGE_DAYS)
    return extractor.extract_for_file(commit, to_git_path(file_path))


def safe_checkout(repo, commit_sha):
    repo.git.reset("--hard")
    repo.git.clean("-fd")
    repo.git.checkout(commit_sha)


def build_dataset_for_repo(repo_url, max_commits=500, max_rows_per_repo=800):
    repo_name = safe_repo_name(repo_url)
    repo_dir = os.path.join(
        tempfile.gettempdir(),
        "sdpds",
        repo_name
    )

    repo = clone_repository(repo_url, repo_dir)

    rows = []
    seen_file_commits = set()

    commits = list(repo.iter_commits("--all", max_count=max_commits))

    print(f"Total commits scanned for {repo_name}: {len(commits)}")

    skipped_merge = 0
    skipped_bot = 0
    skipped_unlabelled = 0
    skipped_no_supported_source = 0
    language_counts = {}
    history_extractor = HistoryExtractor(repo, PROCESS_HISTORY_LIMIT, RECENT_CHANGE_DAYS)

    for index, commit in enumerate(commits, start=1):
        try:
            if len(rows) >= max_rows_per_repo:
                print(f"Reached max rows for {repo_name}: {max_rows_per_repo}")
                break

            commit_sha = commit.hexsha
            commit_message = commit.message.strip().replace("\n", " ")

            if is_merge_commit(commit) or is_merge_message(commit_message):
                skipped_merge += 1
                continue

            if is_bot_commit(commit):
                skipped_bot += 1
                continue

            bug_fix = is_bug_fix_commit(commit_message)
            non_bug = is_non_bug_commit(commit_message)

            if bug_fix:
                label = 1
            elif non_bug:
                label = 0
            else:
                skipped_unlabelled += 1
                continue

            changed_source_files = get_changed_source_files(commit)

            if not changed_source_files:
                skipped_no_supported_source += 1
                continue

            print(f"[{repo_name}] [{index}/{len(commits)}] {commit_sha[:8]} | defect={label}")

            for file_path in changed_source_files:
                try:
                    if len(rows) >= max_rows_per_repo:
                        break

                    file_commit_key = (commit_sha, file_path)

                    if file_commit_key in seen_file_commits:
                        continue

                    seen_file_commits.add(file_commit_key)

                    if label == 1 and commit.parents:
                        checkout_commit = commit.parents[0].hexsha
                    else:
                        checkout_commit = commit_sha

                    safe_checkout(repo, checkout_commit)

                    full_file_path = safe_source_file(repo_dir, file_path)

                    if not os.path.exists(full_file_path):
                        continue

                    metrics = extract_metrics_from_source(full_file_path)
                    if metrics['static_status'] != 'ok':
                        print(f"Skipped source with unavailable metrics: {file_path}")
                        continue
                    # Static and history features use the same source snapshot.
                    metrics.update(extract_process_metrics(repo, repo.commit(checkout_commit), file_path, history_extractor))
                    metrics['history_coverage'] = json.dumps(metrics['history_coverage'], sort_keys=True)

                    metrics["repo_name"] = repo_name
                    metrics["repo_url"] = repo_url
                    metrics["commit_sha"] = commit_sha
                    metrics["source_commit_used"] = checkout_commit
                    metrics["file_path"] = file_path
                    metrics["commit_message"] = commit_message
                    metrics["defect"] = label

                    rows.append(metrics)
                    language = metrics.get("language", "Unknown")
                    language_counts[language] = language_counts.get(language, 0) + 1

                except Exception as e:
                    print(f"Skipped file {file_path}: {e}")

        except Exception as e:
            print(f"Skipped commit {commit.hexsha[:8]}: {e}")

    print(f"\nFinished repo: {repo_name}")
    print("Rows collected:", len(rows))
    print("Skipped merge commits:", skipped_merge)
    print("Skipped bot commits:", skipped_bot)
    print("Skipped unlabelled commits:", skipped_unlabelled)
    print("Skipped commits without supported source files:", skipped_no_supported_source)
    print("Rows by language:", language_counts)

    return rows


def read_repo_list(path="data/repositories.txt"):
    with open(path, "r", encoding="utf-8") as file:
        repos = [
            line.strip()
            for line in file.readlines()
            if line.strip() and not line.strip().startswith("#")
        ]

    return repos


if __name__ == "__main__":
    max_commits_input = input("Enter max commits per repo, example 500: ").strip()
    max_rows_input = input("Enter max rows per repo, example 800: ").strip()

    if max_commits_input:
        max_commits = int(max_commits_input)
    else:
        max_commits = 500

    if max_rows_input:
        max_rows_per_repo = int(max_rows_input)
    else:
        max_rows_per_repo = 800

    repos = read_repo_list()

    all_rows = []

    for repo_url in repos:
        try:
            rows = build_dataset_for_repo(repo_url, max_commits, max_rows_per_repo)
            all_rows.extend(rows)
        except Exception as e:
            print(f"Failed repository {repo_url}: {e}")

    df = pd.DataFrame(all_rows)

    os.makedirs("data", exist_ok=True)

    output_path = "data/github_defect_dataset_v2.csv"
    backup_path = "data/github_defect_dataset_v2_latest_backup.csv"

    if df.empty:
        raise ValueError("No dataset rows were collected. Try increasing max commits or checking repository URLs.")

    if os.path.exists(output_path):
        shutil.copy2(output_path, backup_path)
        print(f"Previous dataset backed up to: {backup_path}")

    df = df.drop_duplicates(
        subset=["repo_url", "commit_sha", "file_path", "defect"],
        keep="first"
    )

    df.to_csv(output_path, index=False)

    print("\nCombined dataset completed.")
    print(f"Saved to: {output_path}")
    print("Dataset shape:", df.shape)

    if not df.empty:
        print("\nLabel distribution:")
        print(df["defect"].value_counts())

        print("\nRows by repository:")
        print(df["repo_name"].value_counts())

        if "language" in df.columns:
            print("\nRows by language:")
            print(df["language"].value_counts())
