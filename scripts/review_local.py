"""Create a mock/local quality report for a saved scan; never contact an LLM API."""
import argparse
import json
import os
from pathlib import Path
import sys

PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(PROJECT_DIR / "backend"))
for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "2"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history-id", required=True, help="ID of a saved versioned prediction")
    parser.add_argument("--mode", choices=["mock", "local"], default="mock")
    parser.add_argument("--output", type=Path, help="Optional NEW JSON file; review is also stored with history")
    args = parser.parse_args()
    if args.output and args.output.exists():
        parser.error("Use a new output path to preserve existing reports")
    from config import settings
    if settings.database_url:
        raise SystemExit("Local review mode uses SQLite. Clear DATABASE_URL in your shell and backend/.env.")
    from services.prediction_history_service import PredictionHistoryService
    from services.versioned_prediction_service import VersionedPredictionService
    from services.versioned_explanation_service import VersionedExplanationService
    from services.quality_review_service import QualityReviewService
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=2):
        predictor = VersionedPredictionService()
        service = QualityReviewService(PredictionHistoryService(), predictor, VersionedExplanationService(predictor), settings)
        report = service.create(args.history_id, args.mode)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(report["report_text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
