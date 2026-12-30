# Phase 2 changes and local validation

Recorded 2026-12-29, Windows x64 / Python 3.13.2 in the project's `.venv`, Node
22.22.3 / npm 10.9.8. This extends Phase 1; see `PHASE1_VALIDATION.md` for the earlier
baseline inventory. Only Phases 1–2 are authorized. No Phase 3 dataset rebuild or
Phase 4 training was performed. No remote repository or LLM API was contacted.

## Changes

| Area/files | What changed |
| --- | --- |
| `shared/feature_extraction.py` | Python AST/token measurements; Lizard Java/C++ function/LOC/complexity; explicit invalid-source handling; deterministic bounded scans and coverage. |
| `shared/source_paths.py` | One supported-language/exclusion/test-file/path-safety policy for both workflows. |
| `shared/process_metrics.py` | Bounded first-parent history with rename tracking, exact-path churn, complete/truncated/unavailable evidence, null missing values and a documented recent-change frequency. One batch log plus at most one detailed previous-change diff per file; bounded cache. |
| `shared/feature_transforms.py` | Existing caps/log/scaling and training-stat calculation moved to one numerically unchanged implementation. |
| `shared/legacy_metrics.py`, `shared/model_inputs.py` | Versioned upstream compatibility definitions and guards against feeding corrected features to the inherited estimator. |
| `shared/__init__.py`, `backend/services/__init__.py` | Shared package and root import support, including the existing `cd backend` workflow. |
| Backend metric/process/transform services | Existing service entry points now delegate to shared modules. Training and runtime corrected features use the same code. |
| `prediction_service.py`, `explanation_service.py` | Prediction and SHAP select the same frozen v1 inputs; explanation text uses those input values rather than the separately measured v2 values. SHAP's numerical-evidence redesign remains Phase 5. |
| `defect_prediction_pipeline.py`, `prediction_job_service.py`, `backend/main.py` | Per-run coverage survives both synchronous and asynchronous paths, including empty scans; CSV appends measured features and JSON evidence. |
| `report_service.py`, `backend/models/request_models.py` | Corrected measurements and coverage included in file results/CSV schemas; shared test-file detector. |
| `prediction_history_service.py` | Two additive JSON-text columns preserve run/file measurement metadata; existing rows and history remain usable. |
| ML extraction/build/append/enrichment scripts | Shared extractors, source-snapshot history anchor, consistent inclusion/flagging of tests, schema guards, v2 output filenames, and preserved unavailable history. Collection was not run; weak label logic still awaits Phase 3. |
| `train_github_dataset_model.py` | Imports shared transforms; refuses v2 input in the inherited training workflow. No split/evaluation changes or fitting in Phase 2. |
| `frontend/src/components/FeatureCoverage.tsx` | Coverage panel and clear inherited-model compatibility explanation; older runs show missing coverage honestly. |
| `PredictionTable.tsx`, `PredictionResultPage.tsx`, frontend prediction types | Measured LOC/complexity/history status, nullable missing history, coverage metadata, and separate full-scan versus selected-export row counts. |
| `requirements/local.in`, `requirements/local.lock.txt`, backend/ML requirements | Lizard 1.26.2 and its small dependencies; full local lock now contains 42 packages. No paid library, LLM SDK, notebook server, or GPU package added. |
| Backend feature tests and existing integration/local smoke tests | Known snippets, Git histories, parity, compatibility, schema guards, SQLite migration, async metadata, history/CSV round trips. Static-only fixture history is supplied explicitly, not represented as real history. |
| Frontend `FeatureCoverage.test.tsx` | Coverage omissions, missing history semantics, version explanation, and older-run behavior. |
| README, local guide, roadmap, ML contract and Phase 2 docs | Current approval scope, definitions, compatibility boundary, usage and remaining limitations. |

## Observed checks

| Check | Result |
| --- | --- |
| `scripts/test_local.py` | 46 backend tests: 45 passed, one skipped because this Windows account cannot create symlinks. |
| `npm test` | Six frontend test files, 14 tests passed, one worker. |
| `npm run build` | TypeScript and Vite build passed locally; no publication. |
| Targeted ESLint on new coverage components/test, edited prediction table and types | Passed. |
| `npm run lint` | Same six inherited errors as Phase 1. No new error category or count; lint rules were not weakened. |
| `scripts/check_local_baseline.py` | Nine inherited dataset/model/evaluation files still match; required legacy features and the installed package lock match. |
| `pip check` | No broken requirements. |
| `git diff --check` | Passed after removing an extra trailing blank line. |
| Deployment/npm lock comparison | `Dockerfile`, `render.yaml`, `DEPLOYMENT.md`, `.dockerignore`, `frontend/vercel.json`, production environment example and `frontend/package-lock.json` unchanged. |

## What the tests establish

- Known Python source ignores comment/string/docstring keywords, counts actual AST
  operations, handles nested definitions once, comprehensions/match cases and encodings.
- Java/C++ fixtures exclude literal/comment keywords from control-flow counts and
  recognize functions/complexity, including raw-string examples.
- Training/runtime adapters produce identical corrected static/history measurements.
- Root-level generated/vendor directories are pruned; tests are included and flagged;
  selection is deterministic; omissions, traversal, oversized and unreadable files are
  reported. The real symlink test is present but unverified on this account.
- Git fixtures verify renames with spaces, anchor/future exclusion, recency, root/new
  files, history caps, real local shallow clones, binary numstat and timestamp anomalies.
- History lookup failure produces null corrected inputs rather than false zero counts.
- Inherited model scores remain based on its original definitions; SHAP uses the same
  feature values. This is compatibility checking, not predictive-performance evaluation.
- Real local Git/model/tree-SHAP/API/history/CSV processing works without a Groq key.
  Old SQLite rows survive metadata-column addition. Async and empty scans retain coverage.

## Known limitations and boundary

Full lint remains at six pre-existing page errors: two effect/state errors, one unused
catch variable, and three Fast Refresh export errors. The installed Starlette still
emits the inherited HTTPX TestClient deprecation warning; functional tests pass.

The saved model remains v1 and uncalibrated; corrected v2 measurements are separate.
Some OO metrics remain proxies; C-like standalone `<`/`>` comparisons are omitted to
avoid template/generic confusion; Lizard is not full compiler validation. Git rename
detection is heuristic, and shallow counts can only describe observed history.
Coverage is explicitly reported rather than claiming completeness.

The original keyword labels, contradictory examples and evaluation leakage remain
documented, not silently repaired or relabeled here. Building defensible labels and
retraining all three estimators are the next separately approved phases. No accuracy,
F1 or probability-quality improvement is claimed. No top-five or agent work was started.
