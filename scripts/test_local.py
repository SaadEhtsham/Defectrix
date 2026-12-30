"""Run backend tests with temporary SQLite storage and bounded numerical threads."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    project_dir = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    # Tests must never use an inherited external database or a user's history file.
    env["DATABASE_URL"] = ""
    env["PREDICTION_MODEL_MODE"] = "versioned"
    env["GROQ_ENABLE_LIVE"] = "false"
    env["GROQ_API_KEY"] = ""
    env["MAX_PREDICTION_WORKERS"] = "1"
    env["MAX_SOURCE_FILES_PER_RUN"] = "500"
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[name] = "2"
    with tempfile.TemporaryDirectory(prefix="sdp-local-tests-") as directory:
        env["PREDICTION_HISTORY_DB_PATH"] = str(Path(directory) / "test-history.db")
        env["SDP_TEMP_REPO_DIR"] = str(Path(directory) / "repos")
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "backend/tests", "-v"],
            cwd=project_dir,
            env=env,
            check=False,
        )
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
