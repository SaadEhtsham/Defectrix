# Phase 1 implementation and validation

Recorded 2026-12-29. Scope: reproducible **local** development only.
Phases 2–7 are not implemented and still require explicit approval.

## What changed

| File | Change |
| --- | --- |
| `requirements/local.in` | Direct inputs for a lightweight local runtime; no paid provider, agent SDK, notebook server, or PostgreSQL driver required. |
| `requirements/local.lock.txt` | Exact versions of 39 installed runtime/test packages for the tested Windows x64/Python 3.13 environment. |
| `.node-version` | Records tested Node.js 22.22.3. |
| `scripts/run_local.py` | Loopback-only backend launcher; no reload, one server process, default one prediction worker/500 files, two numerical threads, SQLite guard. |
| `scripts/test_local.py` | Backend test runner using temporary SQLite and repository storage, with bounded workers/threads. |
| `scripts/check_local_baseline.py` | Offline file-integrity, feature-contract, and installed-package verification; does not deserialize model pickles. |
| `ml_workspace/models/model_manifest.json` | SHA-256/size records for nine inherited dataset/model/evaluation files, feature order, threshold, known provenance and limitations. |
| `backend/config.py` | Loads optional backend `.env` without overriding shell variables; blank optional paths now use valid defaults. |
| `backend/.env.example` | Local origins, one prediction worker, comments explaining blank paths and deferred Groq configuration. |
| `backend/backend requirements.txt` | Adds `python-dotenv`, needed by the configuration loader; legacy dependencies retained. |
| `backend/tests/test_local_baseline.py` | Five tests covering configuration, artifact corruption/missing files, and a real offline Git→features→model→SHAP→API→SQLite→CSV smoke flow without a Groq key. |
| `frontend/vite.config.ts` | One frontend test worker to limit peak RAM. |
| `ml_workspace/requirements.txt` | Clarifies that notebook/visualization dependencies are optional and separate from the local runtime lock. |
| `.gitignore` | Ignores `.local/` repository caches and installation logs/cache. |
| `README.md`, `frontend/README.md` | Local setup commands and scope; existing app functionality and upstream attribution retained. |
| `docs/LOCAL_DEVELOPMENT.md` | Installation, startup, verification, storage, resource limits, troubleshooting, and missing-key behavior. |
| `docs/ML_PROTOCOL.md` | Existing 19-feature contract, weak labels, score/explanation interpretation, and unresolved ML limitations. |
| `docs/ROADMAP.md` | Approved seven-phase roadmap with local/free-only constraints and Groq free-tier/mocked-agent policy. |
| `docs/PHASE1_VALIDATION.md` | This inventory and observed validation results. |

The isolated `.venv/`, `frontend/node_modules/`, local build output, temporary
test files and local SQLite are ignored runtime artifacts, not new training data.
No dataset or estimator was regenerated. The original training environment is
unknown; the new lock records the environment used to verify this inherited model.

## Environment actually used

Windows x64; Python 3.13.2; pip 24.3.1; Node.js 22.22.3; npm 10.9.8;
Git 2.55.0.windows.5. Package versions are in `requirements/local.lock.txt`.
No notebook server, GPU package, agent SDK, paid API, or LLM service was used.
Package downloads used PyPI/npm; no public-repository API scan was needed.

## Checks and observed results

| Command/check | Observed result |
| --- | --- |
| `python scripts/check_local_baseline.py` using `.venv` | PASS: nine inherited file checksums, required dataset features/row count, and 39 pinned packages match. |
| `.venv` Python `-m pip check` | PASS: no broken requirements. |
| `.venv` Python `scripts/test_local.py` | PASS: 19 backend tests (14 existing, five new). |
| `npm test` in `frontend` | PASS: five test files, 11 tests, one worker. |
| `npm run build` in `frontend` | PASS: TypeScript and Vite build. This writes local build artifacts; nothing is published. |
| Frontend `eslint vite.config.ts` from installed `.bin` | PASS for the modified TypeScript configuration. |
| `npm run lint` in `frontend` | FAIL: six existing errors in unchanged page files; details below. |
| Actual `scripts/run_local.py` startup | PASS: server starts on `127.0.0.1:8000`; HTTP `/health` and `/openapi.json` return 200. |
| Local `/health` | `status=ok`, `database_backend=sqlite`, `max_source_files_per_run=500`, `prediction_jobs.max_workers=1`. |
| `git diff --check` | PASS: no patch whitespace errors. |
| Dataset/model and deployment configuration comparison | Inherited files match the manifest; Docker/Render/deployment files and npm lock remain unchanged. |

The new smoke fixture is a tiny temporary Git repository with two commits. Only
remote collection is replaced. Historical feature extraction, saved-model inference,
tree SHAP, report generation, API serialization, SQLite persistence, CSV export,
health and three-model transparency use actual project code. Fixture probabilities
are checked for valid range only; they are not evidence of predictive accuracy.

## Known baseline lint/deprecation issues

Full frontend lint finds six errors in files not modified by Phase 1:

- `FeedbackPage.tsx`: one `react-hooks/set-state-in-effect` error.
- `HowItWorksPage.tsx`: one unused caught error variable.
- `PredictionHistoryPage.tsx`: one effect/state error and one Fast Refresh export error.
- `PredictionResultPage.tsx`: two Fast Refresh export errors.

These were recorded rather than changing unrelated UI behavior or weakening lint
rules. Functional frontend tests and the local build pass. The installed Starlette
also warns that its HTTPX TestClient adapter is deprecated in favor of HTTPX2. The
existing adapter works in all backend tests; no adapter migration was needed here.

## Remaining limitations and approval boundary

This is a runnable baseline, not a claim that the inherited labels, random split,
reported metrics, complexity approximations, history coverage, or explanation units
are scientifically valid. These issues remain documented in `ML_PROTOCOL.md` and
are assigned to later approved phases. No relabeling, training, model-comparison
replacement, numerical-SHAP redesign, top-five feature, or review agent was added.

The application runs without a Groq key because Phase 1 has no agent dependency.
Phase 6 must use mocked LLM responses before any separately authorized calls with
the user's own configured free-tier credentials. Groq failure or missing credentials
must never disable the existing prediction application.

Deployment remains out of scope. `Dockerfile`, `render.yaml`, `DEPLOYMENT.md`,
`.dockerignore`, `frontend/vercel.json` and production environment examples were not
changed. No hosting account, production server, or deployment pipeline was used.
