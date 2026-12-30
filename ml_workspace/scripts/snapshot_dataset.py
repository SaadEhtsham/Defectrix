"""Local, bounded snapshot collection. Source/features and future outcomes stay separate."""
from collections import Counter, OrderedDict
from datetime import timedelta
import hashlib
from importlib import metadata
import json
from pathlib import Path
import subprocess
import sys

PROJECT_DIR = Path(__file__).resolve().parents[2]
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import pandas as pd
from git import Repo
from labeling import LABEL_SCHEMA, as_utc, is_fix_candidate, label_window, references, review_key, stable_id, validate_reviews
from shared.feature_extraction import MAX_SOURCE_BYTES, STATIC_FEATURES, extract_source_bytes
from shared.process_metrics import HistoryExtractor, PROCESS_FEATURES
from shared.source_paths import is_supported_source_path, repo_path, should_exclude_path, test_file_reason

FEATURE_COLUMNS = [*STATIC_FEATURES, *PROCESS_FEATURES, "recent_change_frequency"]
JSON_COLUMNS = ["history_coverage", "future_event_ids", "qualifying_fix_ids", "unreviewed_candidate_ids", "ineligible_reasons", "feature_missing_columns"]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=True, allow_nan=False) + "\n", encoding="utf-8")


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n")


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def code_fingerprints():
    paths = ["ml_workspace/scripts/snapshot_dataset.py", "ml_workspace/scripts/labeling.py", "shared/feature_extraction.py", "shared/process_metrics.py", "shared/source_paths.py"]
    return {p: file_hash(PROJECT_DIR / p) for p in paths}


def canonical_repo_url(value):
    from urllib.parse import urlparse
    parsed = urlparse(value)
    parts = parsed.path.strip("/").removesuffix(".git").split("/")
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com" or len(parts) != 2 or not all(parts) or parsed.query or parsed.fragment:
        raise ValueError("Collection accepts public https://github.com/owner/repository URLs only")
    return f"https://github.com/{parts[0]}/{parts[1]}"


def cached_repo(spec, cache_dir, download_missing=False):
    url = canonical_repo_url(spec["repo_url"])
    cache_name = repo_path(spec["cache_name"])
    if "/" in cache_name:
        raise ValueError("Cache names must be a single path component")
    path = (Path(cache_dir).resolve() / cache_name)
    if not (path / ".git").is_dir():
        if not download_missing:
            raise FileNotFoundError(f"Missing Git cache: {path}. Download public history explicitly first.")
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--no-checkout", "--single-branch", url + ".git", str(path)], check=True, timeout=240)
    repo = Repo(path)
    actual_url = canonical_repo_url(repo.remotes.origin.url)
    if actual_url.lower() != url.lower():
        repo.close()
        raise ValueError("Cached repository origin does not match its configured identity")
    return repo


def changed_paths(repo, commit):
    if not commit.parents:
        return []
    output = repo.git.diff("--no-ext-diff", "--no-textconv", "--name-status", "-z", "-M", commit.parents[0].hexsha, commit.hexsha)
    fields = output.split("\0")
    changes = []
    index = 0
    while index < len(fields) and fields[index]:
        status = fields[index]
        index += 1
        before = fields[index]
        index += 1
        if status.startswith(("R", "C")):
            after = fields[index]
            index += 1
        else:
            after = before
        if is_supported_source_path(before) or is_supported_source_path(after):
            changes.append({"change_type": status, "path_before": before, "path_after": after})
    return changes


def patch_for_event(repo, event):
    return repo.git.diff("--no-ext-diff", "--no-textconv", "--no-color", "-M", event["parent_sha"], event["commit_sha"], "--", f":(literal){event['path_before']}", f":(literal){event['path_after']}")


def source_blobs(tree):
    stack = [tree]
    blobs = []
    while stack:
        for item in stack.pop():
            if should_exclude_path(item.path):
                continue
            if item.type == "tree":
                stack.append(item)
            elif item.type == "blob" and item.mode != 0o120000 and is_supported_source_path(item.path):
                blobs.append(item)
    return blobs


def collect_repository(repo, repo_url, config, patch_dir=None):
    """Read an already-local Git cache. No checkout, fetch, source import, or labels."""
    repo_url = canonical_repo_url(repo_url)
    head = repo.commit(config.get("ref", "HEAD")).hexsha
    chain = list(repo.iter_commits(head, first_parent=True, reverse=True))
    dates = [as_utc(commit.committed_datetime) for commit in chain]
    as_of = as_utc(config["as_of"])
    allowed = [i for i, stamp in enumerate(dates) if stamp <= as_of]
    if not allowed:
        raise ValueError("No history is observable at the requested cutoff")
    observed_index = allowed[-1]
    chain, dates = chain[:observed_index + 1], dates[:observed_index + 1]
    observed_through = dates[-1]
    is_shallow = repo.git.rev_parse("--is-shallow-repository").strip() == "true"
    snapshots = []
    seen = set()
    for requested in config["snapshot_dates"]:
        request_time = as_utc(requested)
        possible = [i for i, stamp in enumerate(dates) if stamp <= min(request_time, as_of)]
        if not possible:
            continue
        index = possible[-1]
        if chain[index].hexsha not in seen:
            snapshots.append((index, request_time))
            seen.add(chain[index].hexsha)
    if not snapshots:
        raise ValueError("No configured snapshot exists in the observed history")

    horizon = int(config.get("horizon_days", 90))
    limit = int(config.get("max_files_per_snapshot", 100))
    if horizon < 1 or limit < 1:
        raise ValueError("Horizon and sample size must be positive")
    extractor = HistoryExtractor(repo)
    static_cache = OrderedDict()
    rows, events, snapshot_metadata = [], {}, []
    change_cache = {}
    for snapshot_index, requested in snapshots:
        snapshot = chain[snapshot_index]
        stamp = dates[snapshot_index]
        end = stamp + timedelta(days=horizon)
        eligible = source_blobs(snapshot.tree)
        # Label-blind deterministic sample; no future outcomes enter selection.
        eligible.sort(key=lambda blob: stable_id(config.get("sample_seed", 42), repo_url, snapshot.hexsha, blob.path))
        selected = eligible[:limit]
        snapshot_metadata.append({"source_commit_used": snapshot.hexsha, "snapshot_at": stamp.isoformat(), "requested_at": requested.isoformat(), "eligible_files": len(eligible), "sampled_files": len(selected), "omitted_by_sampling": max(0, len(eligible) - limit)})
        current_identity = {blob.path: blob.path for blob in selected}
        row_events = {blob.path: [] for blob in selected}
        ambiguous = is_shallow or any(dates[i] <= stamp or (dates[i] < dates[i - 1] and min(dates[i], dates[i - 1]) <= end) for i in range(snapshot_index + 1, len(chain)))
        for index in range(snapshot_index + 1, len(chain)):
            if not stamp < dates[index] <= end:
                continue
            commit = chain[index]
            if commit.hexsha not in change_cache:
                change_cache[commit.hexsha] = changed_paths(repo, commit)
            changes = change_cache[commit.hexsha]
            # Apply renames as a group so order cannot alias one identity to another.
            next_identity = dict(current_identity)
            for change in changes:
                status = change["change_type"]
                before, after = change["path_before"], change["path_after"]
                original = current_identity.get(before)
                if original is None or status.startswith(("A", "C")):
                    continue
                identifier = review_key(repo_url, commit.hexsha, before, after)
                if identifier not in events:
                    message = commit.message.strip()
                    events[identifier] = {
                        "event_id": identifier, "repo_url": repo_url,
                        "commit_sha": commit.hexsha, "parent_sha": commit.parents[0].hexsha,
                        "committed_at": dates[index].isoformat(), "subject": message.splitlines()[0] if message else "",
                        **change, "candidate": is_fix_candidate(message), "references": references(message),
                        "reference_status": "unverified_issue_or_pr_reference",
                        "commit_url": f"{repo_url}/commit/{commit.hexsha}",
                    }
                    if events[identifier]["candidate"]:
                        patch = patch_for_event(repo, events[identifier])
                        events[identifier]["diff_sha256"] = hashlib.sha256(patch.encode("utf-8")).hexdigest()
                        if patch_dir is not None:
                            Path(patch_dir).mkdir(parents=True, exist_ok=True)
                            (Path(patch_dir) / f"{identifier}.patch").write_bytes(patch.encode("utf-8"))
                row_events[original].append(identifier)
                if status.startswith("R"):
                    if not is_supported_source_path(after):
                        ambiguous = True
                    next_identity.pop(before, None)
                    if after in current_identity and current_identity[after] != original:
                        ambiguous = True
                    next_identity[after] = original
                elif status.startswith("D"):
                    next_identity.pop(before, None)
            current_identity = next_identity

        for blob in selected:
            key = (blob.hexsha, Path(blob.path).suffix.lower())
            if key not in static_cache:
                if blob.size > MAX_SOURCE_BYTES:
                    static = {**dict.fromkeys(STATIC_FEATURES), "feature_schema_version": "source-v2", "static_status": "unavailable", "static_error": "oversized_source", "language": config.get("language", "unknown")}
                else:
                    try:
                        data = blob.data_stream.read()
                        static = extract_source_bytes(data, blob.path)
                        static["source_sha256"] = hashlib.sha256(data).hexdigest()
                    except (UnicodeError, ValueError):
                        static = {**dict.fromkeys(STATIC_FEATURES), "feature_schema_version": "source-v2", "static_status": "unavailable", "static_error": "unreadable_source", "language": config.get("language", "unknown")}
                static_cache[key] = static
                if len(static_cache) > 512:
                    static_cache.popitem(last=False)
            static = dict(static_cache[key])
            reason = test_file_reason(blob.path)
            row = {**static, **extractor.extract_for_file(snapshot, blob.path),
                   "sample_id": stable_id(repo_url, snapshot.hexsha, blob.path),
                   "repo_url": repo_url, "repo_name": repo_url.split("github.com/")[1],
                   "file_path": blob.path, "source_commit_used": snapshot.hexsha,
                   "source_blob_sha": blob.hexsha, "snapshot_at": stamp.isoformat(),
                   "snapshot_requested_at": requested.isoformat(),
                   "feature_cutoff_sha": snapshot.hexsha, "feature_cutoff_at": stamp.isoformat(),
                   "observation_tip_sha": chain[-1].hexsha, "observed_through": observed_through.isoformat(),
                   "outcome_history_complete": not ambiguous,
                   "future_event_ids": sorted(set(row_events[blob.path])),
                   "is_potential_test_file": bool(reason), "test_file_reason": reason,
                   "horizon_days": horizon}
            rows.append(row)
    info = {"repo_url": repo_url, "collection_head_sha": head, "observation_tip_sha": chain[-1].hexsha,
            "observed_through": observed_through.isoformat(), "as_of": as_of.isoformat(),
            "is_shallow": is_shallow, "first_parent_commits": len(chain), "snapshots": snapshot_metadata}
    return rows, list(events.values()), info


def feature_history_usable(coverage):
    """A known 200-change cap is a bounded feature, not a missing Git history.

    Keep its cap flag/null rate visible; reject shallow/error/date uncertainty.
    """
    return coverage["status"] == "complete" or (
        coverage["status"] == "truncated"
        and set(coverage.get("reasons", [])) == {"file_history_limit"}
        and coverage.get("is_shallow") is False
    )


def apply_labels(rows, events, reviews):
    review_index = validate_reviews(reviews)
    event_index = {event["event_id"]: dict(event) for event in events}
    if len(event_index) != len(events):
        raise ValueError("Duplicate event identities")
    for identifier, review in review_index.items():
        if identifier not in event_index:
            raise ValueError("Review does not refer to a collected event")
        event = event_index[identifier]
        if review["decision"] != "pending" and review["diff_sha256"] != event.get("diff_sha256"):
            raise ValueError("Review diff digest does not match collected evidence")
        if review["decision"] == "accept_fix" and not event["candidate"]:
            raise ValueError("Only a collected fix candidate can be accepted")
        event["review_decision"] = review["decision"]
    labeled = []
    seen = set()
    for raw in rows:
        row = dict(raw)
        if row["sample_id"] in seen:
            raise ValueError("Duplicate snapshot/file identity; refusing to choose a conflicting label")
        seen.add(row["sample_id"])
        future = [event_index[identifier] for identifier in row["future_event_ids"]]
        outcome = label_window(row["snapshot_at"], row["observed_through"], future, row["horizon_days"], row["outcome_history_complete"])
        row.update(outcome)
        reasons = []
        if row["label_status"] != "labeled":
            reasons.append(row["label_reason"])
        if row.get("static_status") != "ok":
            reasons.append("unavailable_static_metrics")
        if not feature_history_usable(row["history_coverage"]):
            reasons.append("incomplete_feature_history")
        row["training_eligible"] = not reasons
        row["ineligible_reasons"] = reasons
        row["feature_missing_columns"] = [name for name in FEATURE_COLUMNS if row.get(name) is None]
        labeled.append(row)
    return labeled


def save_dataset(output_dir, rows, events, reviews, collection):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    labeled = apply_labels(rows, events, reviews)
    frame = pd.DataFrame(labeled)
    if frame.empty:
        raise ValueError("No snapshot rows were collected")
    for column in JSON_COLUMNS:
        frame[column] = frame[column].map(lambda value: json.dumps(value, sort_keys=True, ensure_ascii=True))
    frame["defect"] = pd.array(frame["defect"], dtype="Int64")
    frame.to_csv(output_dir / "dataset.csv", index=False)
    group_columns = ["sample_id", "repo_url", "file_path", "source_commit_used", "snapshot_at"]
    frame.loc[frame["training_eligible"], [*group_columns, *FEATURE_COLUMNS, "defect"]].to_csv(output_dir / "training.csv", index=False)
    write_jsonl(output_dir / "feature_rows.jsonl", rows)
    write_jsonl(output_dir / "events.jsonl", events)
    write_json(output_dir / "label_reviews.json", {"schema_version": 1, "reviews": reviews})
    write_json(output_dir / "collection_manifest.json", collection)
    unknown = Counter(row["label_reason"] for row in labeled if row["defect"] is None)
    manifest = {
        "schema_version": 1, "label_schema_version": LABEL_SCHEMA, "feature_schema_version": "source-v2",
        "target": "file receives a reviewed behavioral correction within the next fixed observation window; not proof the defect existed at snapshot time",
        "negative_meaning": "no observed qualifying fix during a completely observed window; not guaranteed defect-free",
        "model_feature_columns": FEATURE_COLUMNS,
        "feature_history_policy": "complete history or an explicitly flagged 200-file-change cap; shallow/error/date uncertainty is ineligible; nullable rate retained",
        "excluded_from_model": "all identifiers, dates, outcome/evidence/review fields and labels",
        "rows": len(labeled), "label_counts": {"0": sum(r["defect"] == 0 for r in labeled), "1": sum(r["defect"] == 1 for r in labeled), "unknown": sum(r["defect"] is None for r in labeled)},
        "training_eligible_rows": sum(r["training_eligible"] for r in labeled),
        "eligible_label_counts": {str(label): sum(r["training_eligible"] and r["defect"] == label for r in labeled) for label in [0, 1]},
        "unknown_reasons": dict(unknown), "repositories": collection["repositories"],
        "review_counts": dict(Counter(r["decision"] for r in reviews)),
        "reviewer_kinds": sorted({r.get("reviewer_kind", "not_decided") for r in reviews}),
        "packages": {name: metadata.version(name) for name in ["pandas", "GitPython", "lizard"]},
        "labeling_code_sha256": code_fingerprints(),
    }
    protected = ["dataset.csv", "training.csv", "feature_rows.jsonl", "events.jsonl", "label_reviews.json", "collection_manifest.json"]
    if (output_dir / "negative_audit.json").is_file():
        protected.append("negative_audit.json")
    if (output_dir / "reproduction_config.json").is_file():
        protected.append("reproduction_config.json")
    manifest["files"] = {name: {"sha256": file_hash(output_dir / name), "bytes": (output_dir / name).stat().st_size} for name in protected}
    write_json(output_dir / "dataset_manifest.json", manifest)
    return manifest


def collect(config, cache_dir, output_dir, download_missing=False):
    output_dir = Path(output_dir)
    if (output_dir / "dataset_manifest.json").exists():
        raise FileExistsError("Use a new output directory to preserve an existing dataset version")
    fingerprints = code_fingerprints()
    implementation = {path: (PROJECT_DIR / path).read_text(encoding="utf-8") for path in fingerprints}
    rows, events, repository_info = [], [], []
    for spec in config["repositories"]:
        print(f"Collecting pinned local snapshots: {spec['repo_url']}", flush=True)
        with cached_repo(spec, cache_dir, download_missing) as repo:
            config_for_repo = {**config, "language": spec.get("language", "unknown"), "ref": spec.get("ref", "HEAD")}
            part, evidence, info = collect_repository(repo, spec["repo_url"], config_for_repo, PROJECT_DIR / ".local/phase3-review-patches")
            rows.extend(part)
            events.extend(evidence)
            repository_info.append(info)
            print(f"  {len(part)} file snapshots, {sum(e['candidate'] for e in evidence)} file-level fix candidates", flush=True)
    if code_fingerprints() != fingerprints:
        raise RuntimeError("Collector implementation changed during collection; rerun before publishing a dataset")
    collection = {"schema_version": 1, "config": config, "repositories": repository_info, "collection_code_sha256": fingerprints, "implementation_sources": implementation, "sampling": "stable SHA-256 rank of seed/repository/snapshot/path, independent of future labels", "source_execution": False}
    return save_dataset(output_dir, rows, events, [], collection)


def relabel(output_dir, reviews_path):
    output_dir = Path(output_dir)
    reviews = read_json(reviews_path)["reviews"]
    # Validate all decisions before changing the current revision or its backup.
    apply_labels(read_jsonl(output_dir / "feature_rows.jsonl"), read_jsonl(output_dir / "events.jsonl"), reviews)
    # Keep the previous exported revision before applying a review update.
    previous = output_dir / "revisions" / file_hash(output_dir / "dataset_manifest.json")[:16]
    previous.mkdir(parents=True, exist_ok=True)
    import shutil
    for name in ["dataset.csv", "dataset_manifest.json", "label_reviews.json"]:
        if (output_dir / name).is_file():
            shutil.copy2(output_dir / name, previous / name)
    return save_dataset(output_dir, read_jsonl(output_dir / "feature_rows.jsonl"), read_jsonl(output_dir / "events.jsonl"), reviews, read_json(output_dir / "collection_manifest.json"))


def audit_queue(output_dir, limit=24):
    output_dir = Path(output_dir)
    events = [event for event in read_jsonl(output_dir / "events.jsonl") if event["candidate"]]
    decided = {review_key(r["repo_url"], r["commit_sha"], r["path_before"], r["path_after"]) for r in read_json(output_dir / "label_reviews.json")["reviews"] if r["decision"] != "pending"}
    events = [event for event in events if event["event_id"] not in decided]
    by_repo = {}
    for event in sorted(events, key=lambda event: event["event_id"]):
        by_repo.setdefault(event["repo_url"], []).append(event)
    selected = []
    while len(selected) < limit and any(by_repo.values()):
        for bucket in by_repo.values():
            if bucket and len(selected) < limit:
                selected.append({**bucket.pop(0), "decision": "pending", "reviewer": "", "reviewer_kind": "", "reviewed_at": "", "rationale": "", "evidence_kind": ""})
    write_json(output_dir / "audit_queue.json", {"schema_version": 1, "reviews": selected})
    return selected
