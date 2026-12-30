# Local development - completed local project

This project is local-only. The React/FastAPI application now uses the versioned
Phase 4 Logistic Regression pipeline on corrected measurements, with numerical SHAP
and a scan-wide top-five list. The inherited predictor remains an explicit option.
See [Phase 2 features](PHASE2_FEATURES.md) and [Phase 3 dataset provenance](PHASE3_DATASET.md). Phase 4 has trained three separate pilot models; see [training and results](PHASE4_TRAINING.md). See [Phase 5 explanations and ranking](PHASE5_EXPLANATIONS.md) for the active integration. No paid API, subscription, LLM SDK,
Groq key, PostgreSQL server, Docker, or hosted service is required. Public GitHub scans
still require an internet connection; the tests below use local fixtures and no LLM.

## Tested baseline

- Windows x64, Python 3.13.2, Node.js 22.22.3, npm 10.9.8, Git 2.55.0.windows.5.
- `requirements/local.lock.txt` pins the full tested Python runtime/test dependency
  closure. It targets Windows x64 with Python 3.13; other platforms/versions are not
  verified by this lock. `requirements/local.in` records the direct dependency inputs.
- `frontend/package-lock.json` is the existing npm dependency lock; use `npm ci`.
- NumPy 2.3.5, pandas 2.3.3, scikit-learn 1.7.2, XGBoost 3.2.0, SHAP 0.51.0.
  Lizard 1.26.2 supplies Java/C++ measurements. The inherited model embeds XGBoost 3.2.0. The rest of its original training
  environment is unknown; the local lock must not be described as that environment.

## Install once (PowerShell, from the project root)

```powershell
cd D:\sem-7\ML_project\SDP-for-GitHub
python --version
node --version
git --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements/local.lock.txt
.\.venv\Scripts\python.exe -m pip check
cd frontend
npm.cmd ci --no-audit --no-fund
cd ..
```

Use Python 3.13 and Node 22.22.3 for this baseline. The first installation downloads
free packages; subsequent tests do not require online services. Commands use the
virtual environment's Python directly, so PowerShell activation or execution-policy
changes are unnecessary. Do not install the old unpinned requirements on top of this
environment. The legacy requirements remain for compatibility with upstream workflows.

## Optional local settings

Defaults work without `.env` files. If you want editable settings, copy each example
only if the corresponding `.env` file does not already exist:

```powershell
Copy-Item backend/.env.example backend/.env
Copy-Item frontend/.env.example frontend/.env
```

`backend/config.py` reads `backend/.env`; existing shell variables take precedence.
Leave `DATABASE_URL` blank to use local SQLite. Blank optional storage paths use
working defaults. Frontend Vite reads `frontend/.env` itself. These local `.env` files
are ignored by Git. Do not add keys to source files or the repository.

The review agent now works in mock/local modes without a key. A missing
`GROQ_API_KEY` has no effect on predictions, SHAP, CSV or history. Live Groq remains
disabled by default and has not been called during implementation. See
[Phase 6](PHASE6_QUALITY_REVIEW.md) before optionally configuring your own Free account.

## Run locally (two terminals)

Terminal 1, project root:

```powershell
.\.venv\Scripts\python.exe scripts/run_local.py
```

The launcher binds only to `127.0.0.1:8000`, uses one server process with reload off,
defaults to one prediction worker/500 source files, and caps numerical thread pools
at two. It refuses a nonblank `DATABASE_URL` to prevent accidental external storage.
It does not train models or call an LLM. The optional `.env` and shell values can
adjust scan and prediction-worker settings; keep one worker for an 8 GB laptop.

Terminal 2:

```powershell
cd D:\sem-7\ML_project\SDP-for-GitHub\frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open:

- Application: http://127.0.0.1:5173
- Backend health: http://127.0.0.1:8000/health
- FastAPI documentation: http://127.0.0.1:8000/docs

Stop each terminal with Ctrl+C. No background service is installed.

## Verify locally

Project root:

```powershell
.\.venv\Scripts\python.exe scripts/check_local_baseline.py
.\.venv\Scripts\python.exe scripts/test_local.py
cd frontend
npm.cmd test
npm.cmd run build
cd ..
```

The checker verifies nine inherited files against recorded SHA-256 checksums,
the dataset feature contract, and every pinned Python package version. It never
loads pickle files or contacts a service. `--artifacts-only` skips package checks.
Do not regenerate the manifest merely to hide an unexplained mismatch.

The test runner isolates SQLite and temporary repositories, sets one worker and
two numerical threads, and runs the existing plus Phase 1/2/3/4/5/6/7 backend tests. Its smoke
test uses a tiny temporary Git repository and the actual saved model, SHAP, API,
history, model-comparison endpoint, and CSV export. It replaces remote collection
with the local fixture. Synthetic fixture scores are not model-performance results.
Frontend tests use one worker to reduce peak RAM use. The build writes local `dist/`
output only; it does not publish anything.

The results now include a source/history coverage panel and corrected LOC/complexity
under each file path. CSV and reopened history retain this measurement evidence.
Predictions/SHAP use corrected features with the saved versioned preprocessing.
The original feature definitions remain confined to explicit legacy mode. New
scans preserve model identity, numerical SHAP and original ranks in history/CSV.

For a manual online check, enter a small public repository containing Python, Java,
or C++, use Local Cache Mode, select a commit, and predict. Confirm results, SHAP text,
history, model comparison, and CSV export. A GitHub token is optional locally; rate
limits may affect unauthenticated commit listing. No remote-repository scan is part
of the offline test suite.

## Verify the Phase 3 dataset

From the project root, with the existing `.venv`:

```powershell
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_dataset.py --verify-git
.\.venv\Scripts\python.exe ml_workspace/scripts/analyze_github_dataset.py
```

The first command checks artifact hashes, labels, cutoff consistency and a local
Git replay. Omit `--verify-git` if the ignored repository caches are unavailable.
Neither command trains a model or contacts an LLM. See
[Phase 3 validation](PHASE3_VALIDATION.md) for actual counts and limitations.
Application startup and existing prediction behavior remain unchanged.

## Verify the Phase 4 models

```powershell
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_training_run.py
```

This checks all three saved pipelines and their predictions without fitting new
models. The new comparison is available in **How It Works > Model Evaluation**
and at `http://127.0.0.1:8000/model-evaluation/phase4` after starting the backend.
The comparison distinguishes the new pilot models from historical inherited
results. New scans use the validation-selected Logistic Regression pipeline. No Groq key or internet connection is needed.
See [Phase 4 training](PHASE4_TRAINING.md) for measured results and reproduction.

## Verify Phase 5 SHAP and top five

```powershell
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_shap.py
```

New scans show the model/run identity, fixed-reference numerical SHAP, and up to
five highest-scored files. Scores are uncalibrated. The 0.99 default threshold is
not clamped; custom thresholds accept 0.01..0.99. Files with unavailable metrics or
unusable history are listed as unscored. Reopened history and selected CSV exports
keep the original ranks and explanations. Restart the backend after this update.

`PREDICTION_MODEL_MODE=legacy` explicitly selects the inherited path; default
`versioned` requires the existing Phase 4 run and Phase 5 reference. No regeneration
is needed for normal startup. See [Phase 5](PHASE5_EXPLANATIONS.md) for limitations.

## Generate a quality review without a key

Open a versioned scan in the results page (or reopen it from Prediction History),
keep **Mock agent (no network)** selected and click **Generate quality review**.
Its LLM decisions are simulated, while its model scores and SHAP evidence are real.
Reports are saved with the scan and can be downloaded as text or JSON. Reopening a
saved report does not contact Groq. The optional Local mode skips the LLM entirely.

Only one review runs at a time; at most five files receive report recommendations.
No local LLM, extra package or additional server is required. For optional Groq,
keep your account on the Free plan and use the backend-only settings documented in
[Phase 6](PHASE6_QUALITY_REVIEW.md). Never put keys in frontend files.

## Laptop resource and storage notes

- Run the backend, frontend, and one scan at a time. Close notebooks while scanning.
- Reproduce training only into a new run directory, one job at a time. Avoid running scans or notebook servers while training.
- Six Phase 3 Git caches occupy about 97 MiB under `.local/dataset-repos/`.
  The dataset workflow is sequential and requires no new Python packages or API key.
- `.venv/` and `frontend/node_modules/` are local installation folders, ignored by Git.
- The launcher keeps repository mirrors under `.local/repos/` for reuse and removes
  per-request worktrees. Mirror caches can consume disk as more repositories are used.
- Prediction/feedback data use `backend/data/prediction_history.db` by default.
  The test runner uses temporary SQLite and preserves your application history.
- Optional visualization/notebook packages remain in `ml_workspace/requirements.txt`;
  install them in a separate environment only when an approved later phase needs them.
- Existing Render/Docker/production configuration is unchanged and is not part of
  these instructions. The application's inherited ML limitations remain in
  [ML_PROTOCOL.md](ML_PROTOCOL.md) and [PHASE2_FEATURES.md](PHASE2_FEATURES.md).

## Final verification and semester demo

```powershell
.\.venv\Scripts\python.exe scripts/verify_local.py
```

The script uses the existing `.venv`, runs checks sequentially, installs nothing,
clears live Groq settings in child processes and preserves application history.
It includes full frontend lint/tests/build plus a real localhost HTTP smoke using
temporary ports, Git and SQLite. Its JSON results are under `.local/`.

See [final validation](PHASE7_VALIDATION.md), [semester report](SEMESTER_REPORT.md)
and [demo/API-key timing](FINAL_DEMO_AND_API_SETUP.md). All implementation phases
are complete. Add a Groq key only for the optional real-LLM step after mock/local
reports work. No key is required by automated final verification. Browser rendering,
PDF printing and live providers remain explicit manual checks.

## Troubleshooting

| Symptom | Local action |
| --- | --- |
| Import error | Use `.venv/Scripts/python.exe`, reinstall the lock, and run `pip check`. |
| Manifest mismatch | Identify which inherited file changed; do not claim the original baseline still matches. |
| Local launcher rejects database URL | Clear `DATABASE_URL` in both the shell and backend `.env`; local mode uses SQLite. |
| Frontend cannot reach backend | Start terminal 1; ensure the frontend URL is `http://127.0.0.1:8000` in its `.env`. |
| Port 5173 is busy | Stop the previous dev server; `--strictPort` prevents silently changing the allowed origin. |
| Scan is slow | Use a small repository and one worker; full repository mirrors may be large. |
| GitHub rate limit | Wait or use your own optional GitHub read token; this is unrelated to Groq. |
| Dependency deprecation warnings | See `PHASE1_VALIDATION.md`; they do not imply model quality was validated. |
