"""Build/relabel the versioned snapshot dataset; never replace the inherited CSV."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import json
from snapshot_dataset import PROJECT_DIR, collect, read_json, relabel, audit_queue
from archive.build_keyword_dataset_phase2 import clone_repository, safe_repo_name, build_dataset_for_repo, read_repo_list
from shared.source_paths import is_supported_source_path
from shared.process_metrics import HistoryExtractor

PROCESS_HISTORY_LIMIT = 200
RECENT_CHANGE_DAYS = 90

def should_exclude_file(file_path):
    return not is_supported_source_path(file_path)

def extract_process_metrics(repo, commit, file_path, extractor=None):
    return (extractor or HistoryExtractor(repo)).extract_for_file(commit, str(file_path).replace('\\', '/'))

def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--action', choices=['collect', 'relabel', 'audit-queue'], default='collect')
    parser.add_argument('--config', type=Path, default=PROJECT_DIR / 'ml_workspace/data/repositories_phase3.json')
    parser.add_argument('--cache-dir', type=Path, default=PROJECT_DIR / '.local/dataset-repos')
    parser.add_argument('--output-dir', type=Path, default=PROJECT_DIR / 'ml_workspace/data/phase3')
    parser.add_argument('--reviews', type=Path)
    parser.add_argument('--download-missing', action='store_true', help='Explicitly download public Git caches; no API key used')
    parser.add_argument('--audit-limit', type=int, default=24)
    args = parser.parse_args()
    if args.action == 'collect':
        result = collect(read_json(args.config), args.cache_dir, args.output_dir, args.download_missing)
    elif args.action == 'relabel':
        if args.reviews is None:
            parser.error('--reviews is required for relabel')
        result = relabel(args.output_dir, args.reviews)
    else:
        result = {'queued_file_reviews': len(audit_queue(args.output_dir, args.audit_limit))}
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
