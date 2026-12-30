"""Merge validated snapshot bundles into a new version without changing either input."""
from pathlib import Path

from snapshot_dataset import file_hash, read_json, read_jsonl, review_key, save_dataset
from validate_dataset import validate_bundle


def merge_unique(first, second, key):
    result = {}
    for item in [*first, *second]:
        identifier = key(item)
        if identifier in result and result[identifier] != item:
            raise ValueError("Conflicting snapshot, event, review or repository provenance; resolve explicitly")
        result[identifier] = item
    return list(result.values())


def append_bundles(base_dir, additional_dir, output_dir):
    base, additional, output = map(lambda p: Path(p).resolve(), [base_dir, additional_dir, output_dir])
    if output in {base, additional} or (output / "dataset_manifest.json").exists():
        raise ValueError("Append must write a new version, not modify an existing bundle")
    for source in [base, additional]:
        validation = validate_bundle(source)
        if not validation["valid"]:
            raise ValueError(f"Input bundle failed validation: {validation['errors']}")
    a, b = [read_json(path / "collection_manifest.json") for path in [base, additional]]
    for name in ["horizon_days", "sample_seed", "snapshot_dates", "max_files_per_snapshot", "as_of"]:
        if a["config"].get(name) != b["config"].get(name):
            raise ValueError(f"Incompatible collection policy: {name}")
    if a["collection_code_sha256"] != b["collection_code_sha256"]:
        raise ValueError("Cannot append data extracted with different implementations")
    rows = merge_unique(read_jsonl(base / "feature_rows.jsonl"), read_jsonl(additional / "feature_rows.jsonl"), lambda r: r["sample_id"])
    events = merge_unique(read_jsonl(base / "events.jsonl"), read_jsonl(additional / "events.jsonl"), lambda r: r["event_id"])
    reviews = merge_unique(read_json(base / "label_reviews.json")["reviews"], read_json(additional / "label_reviews.json")["reviews"], lambda r: review_key(r["repo_url"], r["commit_sha"], r["path_before"], r["path_after"]))
    config = {**a["config"], "repositories": merge_unique(a["config"]["repositories"], b["config"]["repositories"], lambda r: r["repo_url"].lower())}
    collection = {**a, "config": config, "repositories": merge_unique(a["repositories"], b["repositories"], lambda r: r["repo_url"].lower()), "parent_manifest_sha256": [file_hash(base / "dataset_manifest.json"), file_hash(additional / "dataset_manifest.json")]}
    return save_dataset(output, rows, events, reviews, collection)
