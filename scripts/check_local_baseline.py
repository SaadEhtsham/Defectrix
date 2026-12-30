"""Check the inherited baseline without loading pickle files or contacting a service."""

import argparse
import csv
import hashlib
from importlib import metadata
import json
from pathlib import Path
import platform
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]


def check_files(project_dir, manifest):
    errors = []
    for relative_path, expected in manifest["files"].items():
        path = project_dir / relative_path
        if not path.is_file():
            errors.append(f"Missing baseline file: {relative_path}")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected["sha256"]:
            errors.append(f"Baseline checksum differs: {relative_path}")

    dataset = project_dir / "ml_workspace/data/github_defect_dataset.csv"
    if dataset.is_file():
        with dataset.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            columns = reader.fieldnames or []
        if len(rows) != manifest["dataset"]["rows"]:
            errors.append("Baseline dataset row count differs")
        missing = set(manifest["selected_features"]) - set(columns)
        if missing:
            errors.append(f"Dataset lacks expected features: {sorted(missing)}")
    return errors


def check_packages(lock_path):
    errors = []
    for line in lock_path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, expected = line.split("==", 1)
        try:
            actual = metadata.version(name)
        except metadata.PackageNotFoundError:
            errors.append(f"Missing package: {name}=={expected}")
            continue
        if actual != expected:
            errors.append(f"Package differs: {name} expected {expected}, found {actual}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts-only", action="store_true", help="Skip installed package checks")
    args = parser.parse_args()
    manifest = json.loads((PROJECT_DIR / "ml_workspace/models/model_manifest.json").read_text(encoding="utf-8"))
    errors = check_files(PROJECT_DIR, manifest)
    if not args.artifacts_only:
        errors.extend(check_packages(PROJECT_DIR / "requirements/local.lock.txt"))
    print(f"Python {platform.python_version()} on {platform.system()} {platform.machine()}")
    print(f"Baseline: {manifest['baseline_id']} | {manifest['dataset']['rows']} dataset rows | {len(manifest['selected_features'])} features")
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print("PASS: baseline files" + ("" if args.artifacts_only else " and locked Python packages"))
    print("This checks reproducibility, not label accuracy or model generalization. No network requests made.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
