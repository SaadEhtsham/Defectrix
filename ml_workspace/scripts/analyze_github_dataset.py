"""Summarize validated Phase 3 data; never rewrite inherited dataset files."""
import argparse
import json
from pathlib import Path
import pandas as pd
from validate_dataset import validate_bundle


def analyze(dataset_dir):
    dataset_dir = Path(dataset_dir)
    result = validate_bundle(dataset_dir)
    if not result['valid']:
        raise ValueError(f"Dataset validation failed: {result['errors']}")
    frame = pd.read_csv(dataset_dir / 'dataset.csv')
    result['languages'] = frame.language.value_counts().to_dict()
    result['label_reasons'] = frame.label_reason.value_counts().to_dict()
    result['test_file_rows'] = int(frame.is_potential_test_file.sum())
    result['reviewer_kinds'] = json.loads((dataset_dir / 'dataset_manifest.json').read_text())['reviewer_kinds']
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset-dir', type=Path, default=Path(__file__).resolve().parents[1] / 'data/phase3')
    parser.add_argument('--legacy', action='store_true', help='Read-only summary of the inherited CSV')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.legacy:
        frame = pd.read_csv(Path(__file__).resolve().parents[1] / 'data/github_defect_dataset.csv')
        result = {'status': 'inherited weak-label dataset; not Phase 3', 'rows': len(frame), 'labels': frame.defect.value_counts().to_dict()}
    else:
        result = analyze(args.dataset_dir)
    text = json.dumps(result, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text+'\n', encoding='utf-8')
    print(text)
