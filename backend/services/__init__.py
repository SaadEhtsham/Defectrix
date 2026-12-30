"""Allow the existing `cd backend; uvicorn main:app` workflow to find shared code."""
from pathlib import Path
import sys

PROJECT_DIR = str(Path(__file__).resolve().parents[2])
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)
