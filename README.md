<p align="center">
  <img src="frontend/assets/logo.png" alt="SDP for GitHub logo" width="120" />
</p>

# GitHub Code Defect Prediction Using Machine Learning

Semester project adapted from [Penkei/SDP-for-GitHub](https://github.com/Penkei/SDP-for-GitHub).

**Local development only. All seven implementation phases are complete.**
Live Groq verification is optional and still requires your own Free-account key.
Use the [local setup and verification guide](docs/LOCAL_DEVELOPMENT.md),
[approved roadmap](docs/ROADMAP.md), [inherited ML contract](docs/ML_PROTOCOL.md),
[Phase 1 validation record](docs/PHASE1_VALIDATION.md),
[Phase 2 features and limitations](docs/PHASE2_FEATURES.md),
[Phase 3 dataset workflow](docs/PHASE3_DATASET.md),
[Phase 3 validation record](docs/PHASE3_VALIDATION.md),
[Phase 4 training, results and verification](docs/PHASE4_TRAINING.md),
[Phase 5 prediction, SHAP and top five](docs/PHASE5_EXPLANATIONS.md), and
[Phase 6 quality review agent](docs/PHASE6_QUALITY_REVIEW.md),
[final validation](docs/PHASE7_VALIDATION.md), [semester report](docs/SEMESTER_REPORT.md),
and [demo/API-key instructions](docs/FINAL_DEMO_AND_API_SETUP.md).
No paid API or subscription is required. The quality review agent works in mock
and local modes without a key. Groq free-tier support is opt-in, disabled by default,
and tested using mocked HTTP only. No live LLM call was made.
Existing deployment configurations are retained
unchanged and are outside this project scope.

**SDP for GitHub** is the existing Software Defect Prediction application reused here. The current pipeline scans supported source files at a selected commit, subject to its configured file cap, and estimates which files may need closer review.

The application is built as a Academic Final Year Project demonstration with a React frontend, FastAPI backend, PostgreSQL storage for the live demo, SQLite fallback for local development, GitHub repository inspection, static metric extraction, machine learning prediction, dashboard visualization, report export, prediction history, and public feedback.

## Final local handoff

Start the backend with `.\.venv\Scripts\python.exe scripts/run_local.py` and the
frontend with `npm.cmd run dev` from `frontend/`. Open `http://127.0.0.1:5173`.
Use the mock review agent first; its ML and SHAP evidence are real.

```powershell
.\.venv\Scripts\python.exe scripts/verify_local.py
```

The final checker runs sequentially without live Groq credentials or installing
packages. It verifies artifacts, Python/tests/data/models/SHAP, frontend lint/tests/build
and actual localhost HTTP integration. See [final validation](docs/PHASE7_VALIDATION.md)
for measured results and remaining limits. No reliable defect-accuracy claim is made.

**When to enter the Groq API key:** only after the local/mock demo works and you
choose to test real LLM recommendations. Keep it in ignored `backend/.env`, enable
live mode explicitly and restart the backend. See the
[step-by-step setup](docs/FINAL_DEMO_AND_API_SETUP.md). You do not need a key for
ML predictions, SHAP, ranking, exports, history or mock/local reviews.

## Original upstream demo (not required for this local project)

Try the application here:

[https://sdp-for-git-hub.vercel.app/](https://sdp-for-git-hub.vercel.app/)

Please help through feedback of this application. The feedback page is public, so any feedback submitted there can be viewed by everyone who opens the page.

## Application Preview

| Home Page | Repository Input |
| --- | --- |
| <img src="readme-assets/previews/HomePage.png" alt="Home page" width="420" /> | <img src="readme-assets/previews/InputPage.png" alt="Repository input page" width="420" /> |
| Introduces the application and explains the prediction purpose. | Lets users enter a GitHub repository, choose a branch or tag, <br> select a commit, and run prediction. |

| Prediction Dashboard | Prediction Results |
| --- | --- |
| <img src="readme-assets/previews/PredictionDashboard.png" alt="Prediction dashboard" width="420" /> | <img src="readme-assets/previews/PredictionResult.png" alt="Prediction result table" width="420" /> |
| Summarizes risk distribution, high-risk files, <br> folders, and language-level results. | Shows file-level predictions, risk probability, explanations, <br> filters, and export options. |

| Prediction History | How It Works |
| --- | --- |
| <img src="readme-assets/previews/History.png" alt="Prediction history page" width="420" /> | <img src="readme-assets/previews/HowItWorks.png" alt="How It Works page" width="420" /> |
| Saves completed prediction runs so users can <br> revisit earlier results. | Explains the model workflow and evaluation evidence in <br> developer-friendly language. |

| Public Feedback |
| --- |
| <img src="readme-assets/previews/Feedback.png" alt="Public feedback page" width="420" /> |
| Allows users to submit feedback and view feedback <br> submitted by other users. |

## How The System Works

### Overall System Flow

```mermaid
flowchart TD
    A["User opens the web application"] --> B["User enters a GitHub repository link"]
    B --> C["User chooses a branch tag and commit"]
    C --> D["The application reads the changed files"]
    D --> E["The application measures code and commit history"]
    E --> F["The model estimates file risk"]
    F --> G["User reviews dashboard explanations and reports"]
    G --> H["Prediction history is saved"]
    G --> I["Public feedback can be submitted"]
```

### Application Components

```mermaid
flowchart LR
    A["Web page used by the user frontend"] --> B["Online application server backend"]
    B --> C["GitHub repository data"]
    B --> D["Code metric extractor"]
    D --> E["Trained prediction model"]
    E --> F["Risk result for each file"]
    B --> G["Database stores history and feedback"]
    F --> A
    G --> A
```

### Machine Learning Workflow

```mermaid
flowchart TD
    A["Collect training repositories"] --> B["Build file-level dataset"]
    B --> C["Extract code metrics"]
    C --> D["Add commit-history process metrics"]
    D --> E["Train candidate models"]
    E --> F["Compare model performance"]
    F --> G["Save selected model and threshold"]
    G --> H["Use saved model during prediction"]
    H --> I["Show risk score and explanation"]
```

## Key Features

- Public GitHub repository scanning by branch, tag, and commit.
- File-level defect risk prediction for Java, Python, and C++ files.
- GitHub API commit loading so large repositories do not need to be cloned just to display commit pages.
- Progress status while the backend analyzes a commit.
- Configurable prediction sensitivity for changing the defect threshold.
- Hosted temporary cloning for the live application.
- Risk dashboard with summary cards and charts.
- Separate display for normal code files and potential test files.
- File path, language, risk level, prediction label, and probability filtering.
- CSV and PDF export for selected prediction rows.
- Prediction history stored in PostgreSQL on the live demo and SQLite during local fallback.
- Public feedback page stored in PostgreSQL on the live demo and SQLite during local fallback.
- How It Works page for non-ML developers and evaluators.
- Training scripts and notebooks for model building and evaluation.

## Tech Stack

| Layer | Technology |
| --- | --- |
| Frontend | React, Vite, TypeScript |
| Backend | FastAPI, Python |
| Machine Learning | scikit-learn, XGBoost, pandas, joblib |
| Repository Access | Git, GitPython, GitHub API |
| Storage | PostgreSQL for deployment, SQLite fallback for local development |
| Deployment | Vercel frontend, Render backend |

## Limitations

- The backend is hosted on Render free tier, so it may sleep after inactivity. The first request after sleep can be slow.
- Vercel hosts only the frontend. Prediction requires the Render backend to be running.
- Large repositories may take longer to clone, scan, and predict.
- The public demo uses `MAX_SOURCE_FILES_PER_RUN=500`, which means each prediction scans up to 500 supported Java, Python, and C++ files.
- Temporary repository clones are created on the hosted backend server during prediction.
- The live demo now uses PostgreSQL for more stable feedback and prediction history. Free database or hosting limits may still apply depending on the provider plan.
- Private repository prediction is not treated as a full production feature in this version.
- The model result is a decision-support signal, not a guaranteed defect label.

## How To Setup Locally

Use the [complete local guide](docs/LOCAL_DEVELOPMENT.md). The tested baseline is
Windows x64, Python 3.13.2, Node 22.22.3, npm 10.9.8, and Git 2.55.0.windows.5.
No environment activation, database server, paid API, or Groq key is needed.

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements/local.lock.txt
.\.venv\Scripts\python.exe scripts/check_local_baseline.py
.\.venv\Scripts\python.exe scripts/test_local.py
.\.venv\Scripts\python.exe scripts/run_local.py
```

In a second terminal:

```powershell
cd frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://127.0.0.1:5173`. Backend API docs: `http://127.0.0.1:8000/docs`.
For frontend verification, run `npm.cmd test` and `npm.cmd run build` in `frontend`.
The legacy deployment notes later in this README describe the upstream project;
they are not setup steps for this local semester project.

## How To Use The Application

1. Open the live demo or local web app.
2. Go to **Scan a Repository**.
3. Enter a public GitHub repository URL.
4. Load branches or tags.
5. Select a branch or tag.
6. Load commits.
7. Select a commit.
8. Adjust prediction sensitivity if needed.
9. Run prediction and wait for progress to complete.
10. Review the dashboard and file-level results.
11. Export selected rows or revisit the run from Prediction History.
12. Submit feedback from the Feedback page if you tested the application.

Example repository URL format:

```text
https://github.com/owner/repository.git
```

The application also accepts common GitHub HTTPS repository URLs without `.git` and normalizes them internally.

## Deployment Files In This Repository

These files help the hosted backend run on Render. They are included for deploying live service, but if you are a local user, do not need to edit them.

| File | Purpose |
| --- | --- |
| `Dockerfile` | Packages the FastAPI backend with Python, Git, backend code, and model files so Render can run the API service. |
| `.dockerignore` | Keeps unnecessary local files out of the Docker image, such as `.git`, virtual environments, caches, local databases, frontend build output, and `node_modules`. |
| `render.yaml` | Optional Render blueprint configuration for backend hosting, health checks, environment variables, and database connection setup. |

## Database Storage

The deployed application use PostgreSQL so prediction history and public feedback do not disappear when the backend restarts. Which happen during SQLite.

Set this environment variable on the backend hosting service:

```text
DATABASE_URL=<your-postgresql-connection-url>
```

When `DATABASE_URL` is set, prediction history and feedback are stored in PostgreSQL. When it is not set, the backend falls back to the local SQLite file configured by `PREDICTION_HISTORY_DB_PATH`.

## Supported Languages

| Language | Extensions |
| --- | --- |
| Java | `.java` |
| Python | `.py` |
| C++ | `.cpp`, `.cc`, `.cxx`, `.hpp`, `.h`, `.hh` |

The live prediction extractor scans supported files and maps metrics into a shared feature format for the trained model.

## Prediction Result Interpretation

| Section | Meaning |
| --- | --- |
| Normal Code Files | Source files that do not match common test-folder or test-file naming patterns. |
| Potential Test Files | Files that are still predicted, but matched conservative test naming hints such as `test`, `tests`, `.spec`, or `.test`. |

Potential test files are separated instead of removed because automatic test detection can be wrong. This lets reviewers keep the prediction result while interpreting the file type with more context.

New scans use numerical SHAP with a fixed training-only reference. The expanded
explanation shows signed contributions, baseline, units and reconstruction checks:

- **Increases score** means the metric pushed the model toward a higher defect risk score.
- **Lowers score** means the metric pushed the model toward a lower defect risk score.
- **Model limitation note** distinguishes an uncalibrated score from verified defects.
- **Top five** ranks successfully predicted files using unrounded scores; limited
  coverage and unscored files remain visible. History and selected CSV exports keep
  the same scan ranks and numerical evidence.

## Machine Learning Setup

The default app uses the versioned models and pinned SHAP reference in
`ml_workspace/results/phase4/run-001/` and `ml_workspace/results/phase5/`.
It loads the validation-selected Logistic Regression model without refitting.
The inherited compatibility mode retains its original artifacts inside:

```text
ml_workspace/models/
```

Important files:

```text
github_defect_prediction_model.pkl
github_model_features.pkl
github_prediction_threshold.pkl
github_feature_transform_stats.pkl
```

If these files already exist, the application can run without retraining. Retraining is only needed when the dataset changes or when model quality needs improvement.

## Dataset and training workflow

Phase 3 adds a separate versioned dataset under `ml_workspace/data/phase3/`.
It contains 1,495 file snapshots from six repositories: 1,343 negative outcomes,
12 reviewed positive outcomes and 140 unknown outcomes. Unknown rows are excluded
from the prepared `training.csv`. Reviews are assistant source reviews, not human
verification. A future correction does not prove a defect existed at snapshot time.
This is a small, highly imbalanced pilot; no new model performance is claimed.

From the project root, using the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_dataset.py --verify-git
.\.venv\Scripts\python.exe ml_workspace/scripts/analyze_github_dataset.py
```

The Git replay uses the ignored local caches already collected on this laptop.
Artifact-only validation works without those caches: omit `--verify-git`.
See [the dataset workflow](docs/PHASE3_DATASET.md) for collection into a new
version directory, pinned reproduction, file-level review, relabeling and append
commands. Existing bundles are not overwritten by collection or append.
The original keyword builder is retained under `ml_workspace/scripts/archive/`.
In-place enrichment now validates provenance instead of changing measured features.

Phase 4 has now trained and saved all three requested models in
`ml_workspace/results/phase4/run-001/`. It excludes 52 bundled/shared-source rows
without modifying Phase 3, separates repositories, fits preprocessing inside each
training fold and selects using validation only. Logistic Regression is the
validation choice. Test results remain exploratory: the test set has only three
positive outcomes.

```powershell
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_training_run.py
```

The **How It Works > Model Evaluation** page shows this new comparison above the
inherited historical results. Phase 5 now uses the versioned model for new scans,
with numerical SHAP, a fixed reference and consistent scan-wide top-five ranking.
The default threshold is 0.99; scores remain uncalibrated pilot estimates. See [Phase 4 training](docs/PHASE4_TRAINING.md) for actual results,
artifact descriptions and the command to reproduce training in a new directory.

Verify Phase 5 without an API key or network:

```powershell
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_shap.py
```

See [Phase 5 local instructions](docs/PHASE5_EXPLANATIONS.md) to run the app,
inspect numerical explanations and compare reopened history with CSV exports.

## Software Quality Review Agent

On a new or reopened versioned scan, use **Software Quality Review Agent > Mock
agent > Generate quality review**. The LLM responses are simulated; the agent calls
the actual model, ranks its top five files and retrieves fresh numerical SHAP.
It saves review/testing recommendations with the scan and supports text/JSON downloads.

Groq is optional. Missing credentials, disabled live mode, quota errors or invalid
LLM responses produce a clearly labeled local report. The application never switches
to a paid provider or upgrades a plan. Use your own free Groq account only; live
availability has not been verified. See [Phase 6 setup and usage limits](docs/PHASE6_QUALITY_REVIEW.md).

## ML Teaching Notebooks

The `ml_workspace/notebooks` folder contains report-friendly notebooks that explain the machine learning workflow step by step.

| Notebook | Purpose |
| --- | --- |
| `01_dataset_building.ipynb` | Repository collection and dataset overview charts. |
| `02_process_metric_enrichment.ipynb` | Commit-history process metrics and their distributions. |
| `03_model_training_optimization.ipynb` | Model comparison and training outputs. |
| `04_model_evaluation_feature_importance.ipynb` | Confusion matrix and feature importance evidence. |

Install notebook visualization dependencies with:

```powershell
cd ml_workspace
pip install -r requirements.txt
```

## Notes For Evaluation

- High-risk files should be reviewed more carefully, tested more thoroughly, or inspected for complexity and coupling.
- Model quality depends on dataset size, label balance, and repository relevance.
- Static metrics do not capture runtime failures, developer intent, production incidents, or test coverage quality.
- The feedback page is public so evaluators and testers can leave visible comments about the application.

## License

This repository is prepared as an academic Final Year Project. Add a formal license file if the project will be published or reused outside the university submission context.





