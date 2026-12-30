"""Train the three Phase 4 models locally into a NEW versioned run directory."""
import argparse
import os
from pathlib import Path

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "2"

from phase4_training import PROJECT_DIR, train


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-dir", type=Path, default=PROJECT_DIR / "ml_workspace/data/phase3")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_DIR / "ml_workspace/results/phase4/run-001")
    parser.add_argument("--seed", type=int, default=42, help="Recorded split seed; do not change in response to test scores")
    parser.add_argument("--threads", type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    report = train(args.dataset_dir, args.output_dir, args.seed, args.threads)
    print(f"Saved three models and evaluation to {args.output_dir}")
    print(f"Selected using validation only: {report['selected_model_name']}")
    print("Pilot only: very few assistant-reviewed positives; scores are uncalibrated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
