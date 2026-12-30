"""Start the existing FastAPI app locally with modest laptop resource limits."""

import os
from pathlib import Path
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]


def main():
    from dotenv import load_dotenv

    load_dotenv(PROJECT_DIR / "backend" / ".env", override=False)
    # Set limits before importing NumPy, XGBoost, SHAP, or the application.
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ.setdefault(name, "2")
    os.environ.setdefault("MAX_PREDICTION_WORKERS", "1")
    os.environ.setdefault("MAX_SOURCE_FILES_PER_RUN", "500")
    os.environ.setdefault("ALLOWED_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173")
    os.environ.setdefault("SDP_TEMP_REPO_DIR", str(PROJECT_DIR / ".local" / "repos"))

    sys.path.insert(0, str(PROJECT_DIR / "backend"))
    from config import settings

    if settings.database_url:
        raise SystemExit("Local mode uses SQLite. Clear DATABASE_URL in your shell and backend/.env.")

    import uvicorn
    from main import app
    from threadpoolctl import threadpool_limits

    print("Local backend: http://127.0.0.1:8000 | API docs: http://127.0.0.1:8000/docs")
    print("One server process; reload disabled to reduce RAM use. Reviews default to mock; Groq requires explicit opt-in.")
    with threadpool_limits(limits=2):
        uvicorn.run(app, host="127.0.0.1", port=8000, workers=1, reload=False)


if __name__ == "__main__":
    main()
