"""Run final checks sequentially with existing dependencies; never invoke live Groq."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

PROJECT_DIR = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROJECT_DIR / ".local/phase7-verification.json")
    args = parser.parse_args()
    if Path(sys.prefix).resolve() != (PROJECT_DIR / ".venv").resolve():
        parser.error("Use the project's .venv Python for reproducible verification")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        parser.error("Node/npm are required; see docs/LOCAL_DEVELOPMENT.md")
    env = os.environ.copy()
    env.update(DATABASE_URL="", GROQ_ENABLE_LIVE="false", GROQ_API_KEY="", PREDICTION_MODEL_MODE="versioned")
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[name] = "2"
    python = sys.executable
    steps = [
        ("inherited_artifacts_and_packages", [python, "scripts/check_local_baseline.py"], PROJECT_DIR),
        ("dependency_consistency", [python, "-m", "pip", "check"], PROJECT_DIR),
        ("backend_and_integration_tests", [python, "scripts/test_local.py"], PROJECT_DIR),
        ("dataset_provenance", [python, "ml_workspace/scripts/validate_dataset.py"], PROJECT_DIR),
        ("saved_models_and_evaluation_replay", [python, "ml_workspace/scripts/validate_training_run.py"], PROJECT_DIR),
        ("numerical_shap", [python, "ml_workspace/scripts/validate_shap.py"], PROJECT_DIR),
        ("frontend_lint", [npm, "run", "lint"], PROJECT_DIR / "frontend"),
        ("frontend_tests", [npm, "test"], PROJECT_DIR / "frontend"),
        ("frontend_build", [npm, "run", "build"], PROJECT_DIR / "frontend"),
        ("loopback_http_workflow", [python, "scripts/smoke_local_http.py", "--output", str(PROJECT_DIR / ".local/phase7-http.json")], PROJECT_DIR),
    ]
    report = {"created_at": datetime.now(timezone.utc).isoformat(), "complete": False,
              "live_groq_enabled": False, "new_dependencies_installed": False, "checks": []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for name, command, cwd in steps:
        print(f"Running {name}", flush=True)
        started = time.monotonic()
        result = subprocess.run(command, cwd=cwd, env=env, check=False)
        report["checks"].append({"name": name, "exit_code": result.returncode,
                                  "elapsed_seconds": round(time.monotonic() - started, 3)})
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if result.returncode:
            print(f"Verification stopped at {name}. Report: {args.output}")
            return result.returncode
    report["complete"] = True
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"All local checks passed. Report: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
