"""Validate snapshot/label provenance offline, without loading models or fitting them."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

from labeling import LABEL_SCHEMA, as_utc, label_window, review_key, stable_id, validate_reviews
from snapshot_dataset import FEATURE_COLUMNS, apply_labels, feature_history_usable, file_hash, read_json, read_jsonl


def validate_bundle(output_dir, verify_hashes=True):
    output_dir = Path(output_dir)
    manifest = read_json(output_dir / "dataset_manifest.json")
    errors = []
    if verify_hashes:
        for name, expected in manifest["files"].items():
            path = output_dir / name
            if not path.is_file() or file_hash(path) != expected["sha256"]:
                errors.append(f"Checksum mismatch or missing file: {name}")
    if errors:
        return {"valid": False, "errors": errors}
    rows = read_jsonl(output_dir / "feature_rows.jsonl")
    events = read_jsonl(output_dir / "events.jsonl")
    reviews = read_json(output_dir / "label_reviews.json")["reviews"]
    collection = read_json(output_dir / "collection_manifest.json")
    try:
        labeled = apply_labels(rows, events, reviews)
    except (ValueError, KeyError) as error:
        return {"valid": False, "errors": [str(error)]}
    if manifest["label_schema_version"] != LABEL_SCHEMA or manifest["model_feature_columns"] != FEATURE_COLUMNS:
        errors.append("Wrong label schema or model-feature allowlist")
    repo_info = {info["repo_url"]: info for info in collection["repositories"]}
    ids = set()
    by_event = {event["event_id"]: event for event in events}
    for row in labeled:
        identifier = row["sample_id"]
        if identifier in ids or identifier != stable_id(row["repo_url"], row["source_commit_used"], row["file_path"]):
            errors.append(f"Duplicate or inconsistent snapshot identity: {identifier}")
        ids.add(identifier)
        if row["feature_cutoff_sha"] != row["source_commit_used"] or as_utc(row["feature_cutoff_at"]) != as_utc(row["snapshot_at"]):
            errors.append(f"Features are not anchored to the source snapshot: {identifier}")
        snapshots = repo_info[row["repo_url"]]["snapshots"]
        if not any(s["source_commit_used"] == row["source_commit_used"] and s["snapshot_at"] == row["snapshot_at"] for s in snapshots):
            errors.append(f"Snapshot absent from pinned repository provenance: {identifier}")
        start, end = as_utc(row["label_window_start"]), as_utc(row["label_window_end"])
        if row["defect"] is not None and (not row["outcome_history_complete"] or as_utc(row["observed_through"]) < end):
            errors.append(f"Labeled incomplete observation window: {identifier}")
        for event_id in row["future_event_ids"]:
            event = by_event[event_id]
            if event["repo_url"] != row["repo_url"] or not start < as_utc(event["committed_at"]) <= end:
                errors.append(f"Outcome outside the file's repository/window: {identifier}")
        if row["defect"] == 1 and not row["qualifying_fix_ids"]:
            errors.append(f"Positive without reviewed fix evidence: {identifier}")
        if row["defect"] == 0 and row["unreviewed_candidate_ids"]:
            errors.append(f"Negative with unresolved fix candidate: {identifier}")
        if row["training_eligible"] and (row["static_status"] != "ok" or not feature_history_usable(row["history_coverage"])):
            errors.append(f"Incomplete features allowed for training: {identifier}")
    # Compare exported CSV labels/eligibility with independently reapplied decisions.
    import pandas as pd
    frame = pd.read_csv(output_dir / "dataset.csv", keep_default_na=False)
    exported = frame.set_index("sample_id").to_dict(orient="index")
    if len(frame) != len(labeled) or set(exported) != ids:
        errors.append("CSV rows differ from source snapshot records")
    else:
        for row in labeled:
            actual = exported[row["sample_id"]]
            expected_label = "" if row["defect"] is None else str(row["defect"])
            if str(actual["defect"]) != expected_label or str(actual["training_eligible"]).lower() != str(row["training_eligible"]).lower():
                errors.append(f"CSV outcome differs from evidence: {row['sample_id']}")
            for name in FEATURE_COLUMNS:
                expected = row.get(name)
                if expected is None:
                    if actual[name] != "":
                        errors.append(f"Missing feature was filled silently: {row['sample_id']}:{name}")
                elif not math.isclose(float(actual[name]), float(expected), rel_tol=1e-12, abs_tol=1e-12):
                    errors.append(f"CSV feature differs from source: {row['sample_id']}:{name}")
    counts = {str(label): sum(r["defect"] == label for r in labeled) for label in [0, 1]}
    counts["unknown"] = sum(r["defect"] is None for r in labeled)
    if manifest["rows"] != len(labeled) or manifest["label_counts"] != counts:
        errors.append("Manifest summary differs from actual rows")
    eligible = [r for r in labeled if r["training_eligible"]]
    training_path = output_dir / "training.csv"
    if training_path.is_file():
        training = pd.read_csv(training_path, keep_default_na=False)
        expected_columns = ["sample_id", "repo_url", "file_path", "source_commit_used", "snapshot_at", *FEATURE_COLUMNS, "defect"]
        if training.columns.tolist() != expected_columns or set(training.sample_id) != {r["sample_id"] for r in eligible} or training.sample_id.duplicated().any():
            errors.append("Prepared training CSV contains unexpected fields/rows or duplicates")
    else:
        errors.append("Prepared training CSV is missing")
    negative_path = output_dir / "negative_audit.json"
    if negative_path.is_file():
        by_sample = {r["sample_id"]: r for r in labeled}
        for audit in read_json(negative_path)["reviews"]:
            row = by_sample.get(audit["sample_id"])
            if row is None or row["defect"] != 0 or row["source_commit_used"] != audit["source_commit_used"]:
                errors.append("Negative audit does not match a current negative source snapshot")
    eligible_counts = Counter(str(r["defect"]) for r in eligible)
    can_train = all(eligible_counts[str(label)] > 0 for label in [0, 1]) and len({r["repo_url"] for r in eligible}) >= 3
    warnings = []
    if not can_train:
        warnings.append("Not ready for repository-held-out three-model evaluation: both labels and at least three repositories are needed")
    if any(r.get("reviewer_kind") == "assistant" for r in reviews):
        warnings.append("Some reviews are assistant reviews, not human verification; human review remains recommended")
    if any(int(r["defect"] == 1) for r in eligible) and sum(r["defect"] == 1 for r in eligible) < 30:
        warnings.append("Few eligible positive examples: treat this as a pilot corpus, not strong performance evidence")
    return {"valid": not errors, "errors": errors, "warnings": warnings, "rows": len(labeled), "label_counts": counts, "training_eligible_rows": len(eligible), "eligible_label_counts": dict(eligible_counts), "basic_training_prerequisites_met": can_train,
            "per_repository": {repo: {"rows": sum(r["repo_url"] == repo for r in labeled), "eligible_positive": sum(r["repo_url"] == repo and r["training_eligible"] and r["defect"] == 1 for r in labeled)} for repo in sorted(repo_info)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, default=Path(__file__).resolve().parents[1] / "data/phase3")
    parser.add_argument("--verify-git", action="store_true", help="Replay a deterministic sample from local pinned Git blobs/history and verify decided review diffs")
    parser.add_argument("--cache-dir", type=Path, default=Path(__file__).resolve().parents[2] / ".local/dataset-repos")
    parser.add_argument("--sample-per-repo", type=int, default=3)
    args = parser.parse_args()
    result = validate_bundle(args.dataset_dir)
    if result["valid"] and args.verify_git:
        replay = verify_git_provenance(args.dataset_dir, args.cache_dir, args.sample_per_repo)
        result["git_replay"] = replay
        result["valid"] = replay["valid"]
    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


def verify_git_provenance(output_dir, cache_dir, sample_per_repo=3):
    import hashlib
    from snapshot_dataset import cached_repo, patch_for_event
    from shared.feature_extraction import extract_source_bytes, STATIC_FEATURES, MAX_SOURCE_BYTES
    from shared.process_metrics import HistoryExtractor, PROCESS_FEATURES
    if sample_per_repo < 1:
        raise ValueError("Git replay sample must be positive")
    output_dir = Path(output_dir)
    collection = read_json(output_dir / "collection_manifest.json")
    rows = read_jsonl(output_dir / "feature_rows.jsonl")
    events = {event["event_id"]: event for event in read_jsonl(output_dir / "events.jsonl")}
    reviews = read_json(output_dir / "label_reviews.json")["reviews"]
    checked, errors, diffs = [], [], 0
    for spec in collection["config"]["repositories"]:
        with cached_repo(spec, cache_dir) as repo:
            available = sorted([row for row in rows if row["repo_url"] == spec["repo_url"] and row["static_status"] == "ok"], key=lambda row: row["sample_id"])
            extractor = HistoryExtractor(repo)
            for row in available[:sample_per_repo]:
                commit = repo.commit(row["source_commit_used"])
                blob = commit.tree / row["file_path"]
                data = blob.data_stream.read()
                if blob.hexsha != row["source_blob_sha"] or hashlib.sha256(data).hexdigest() != row["source_sha256"]:
                    errors.append(f"Source blob mismatch: {row['sample_id']}")
                    continue
                static = extract_source_bytes(data, row["file_path"])
                history = extractor.extract_for_file(commit, row["file_path"])
                for name in [*STATIC_FEATURES, *PROCESS_FEATURES, "recent_change_frequency"]:
                    actual = static.get(name) if name in STATIC_FEATURES else history.get(name)
                    if actual != row.get(name):
                        errors.append(f"Git feature replay mismatch: {row['sample_id']}:{name}")
                checked.append(row["sample_id"])
            for review in reviews:
                if review["repo_url"] != spec["repo_url"] or review["decision"] == "pending":
                    continue
                identifier = review_key(review["repo_url"], review["commit_sha"], review["path_before"], review["path_after"])
                digest = hashlib.sha256(patch_for_event(repo, events[identifier]).encode()).hexdigest()
                if digest != review["diff_sha256"]:
                    errors.append(f"Reviewed patch mismatch: {identifier}")
                diffs += 1
    return {"valid": not errors, "errors": errors, "snapshot_rows_replayed": len(checked), "sample_ids": checked, "reviewed_diffs_checked": diffs, "network_used": False}


if __name__ == "__main__":
    sys.exit(main())
