# Phase 7: final local validation - 2026-12-30

All seven implementation phases are complete within the approved local scope.
Optional real-Groq verification and a human browser walkthrough remain user-run
checks. Deployment is excluded. No live LLM call, package installation, retraining,
dataset relabeling or deployment configuration change occurred in Phase 7.

## Changes

- Fixed the five existing ESLint errors: asynchronous initial history/feedback
  loading now handles unmounts, and shared helpers live outside page components.
- Preserved manual refresh and history-delete controls; added two refresh tests.
- Moved PDF/filter utilities unchanged into `frontend/src/utils/predictionReport.ts`
  and the history setting helper into `historySettings.ts`. Existing report/filter
  tests now import those utilities directly; Fast Refresh no longer rejects exports.
- Replaced hosted-server wake-up guidance with local backend connection messages.
- Renamed threshold presets to their actual manual cutoffs, distinguishing them
  from the validation-selected model default. No scores or thresholds were retuned.
- Added two end-to-end API tests spanning actual Python/Java/C++ extraction,
  invalid source, capped scans, partial coverage, async prediction, SHAP, ranking,
  history, selected CSV, mock/Groq-disabled review, feedback and deletion.
- Added `scripts/verify_local.py` for sequential verification without installations
  or live credentials, plus `smoke_local_http.py` for actual loopback servers.
- Added the semester report and final demo/API-key guide, and updated current
  setup/roadmap documentation. Previous phase validation files remain historical.

## Recorded verification

The complete `scripts/verify_local.py` run passed all ten checks:

| Check | Actual result |
| --- | --- |
| Inherited artifact/package baseline | Nine protected inherited files and locked package versions passed. |
| Python dependency consistency | `pip check`: no broken requirements. |
| Backend/integration suite | 111 tests: **110 passed, one skipped** because this Windows account cannot create symlinks. |
| Dataset provenance | 1,495 snapshots validated; 1,343 negative, 12 positive, 140 unknown. Unknown outcomes remain outside fitting. |
| Saved model/evaluation replay | Three models, **1,218 validation/test predictions** replayed; no repository overlap. |
| Numerical SHAP | Eight additional training snapshots per model, 24 reconstructions; fixed training-only reference and source values verified. |
| Full frontend ESLint | **Passed with no errors.** The five previously reported lint errors are resolved. |
| Frontend tests | **30 passed** across nine test files. |
| TypeScript/Vite build | Passed locally; no publication/deployment occurred. |
| Real loopback HTTP smoke | Built React HTML/entry asset, Uvicorn health, CORS, async prediction, SHAP, history, CSV and mock review passed. |

The orchestrator records exit codes and measured check durations in
`.local/phase7-verification.json`. These are verification durations, not model
performance benchmarks. A portable completion record is also retained under
`ml_workspace/results/phase7/`. The HTTP smoke report explicitly states that no
real-browser rendering was checked and that temporary fixtures are not performance data.

Existing Starlette/HTTPX and Pydantic legacy-validator deprecation warnings remain.
They are not test failures. Peak RAM, live GitHub service availability, browser PDF
printing and live Groq availability were not measured by these automated checks.

## Workflow evidence

The multi-language integration fixture has nine supported files. Its eight-file
test cap omits one file; one scanned Python file has invalid syntax. The API returns
seven scored files with explicit source and prediction coverage, rather than
inventing scores for the omitted/invalid files. All seven published explanations
pass additivity, and exactly five files appear in the scan-wide ranking.

Reopening history preserves model identity and SHAP. Exporting only ranks one and
seven keeps those original ranks and the correct top-five flag. A mock review
uses the actual replayed model and SHAP and keeps the actual top-file paths. A
Groq request with live mode disabled returns local fallback with zero provider
requests. Deleting the temporary scan removes its saved reviews. A separate
all-invalid fixture produces no scores, no top-five claims and a local empty review.

The real HTTP smoke uses actual Node/Vite preview and Uvicorn listeners on temporary
loopback ports. Requests travel through HTTP, not only an in-process test client.
It substitutes only remote collection with temporary local Git; extraction,
saved-model prediction, SHAP, jobs, SQL and export/report logic remain real. It
shuts down its own servers and deletes its temporary data afterward.

## Requirement completion and interpretation

| Proposal requirement | Final implementation |
| --- | --- |
| Public GitHub URL | Existing GitHub/Git collection retained; URL validation and local-pipeline integration checked. Online GitHub availability remains external. |
| Source and relevant history | Shared supported-file extraction at the chosen commit and preceding first-parent history, with explicit coverage. |
| LOC, complexity, modifications, change rate, fix history | Corrected source-v2 measurements, nullable history and documented proxies. |
| File-level defect risk | Selected saved LR pipeline returns uncalibrated review-risk scores for eligible files. |
| LR, RF and XGBoost | All three saved, evaluated on repository-separated partitions and replay-checked. |
| Five highest-risk files | Stable unrounded ranking and file-path tie-break, fewer than five when appropriate. |
| SHAP explanations | Numerical contributions, baseline, units, reconstruction checks and fixed training-only reference. |
| Performance comparison | Actual Phase 4 results shown separately from inherited historical results; validation-only selection. |
| CSV export | Selected rows retain original scan ranks, scores, model provenance and full numerical evidence. |
| Quality Review Agent | Actual bound Python tools plus validated mock/local or opt-in Groq planning; saved text/JSON reports. Live Groq is not yet verified. |

Functional completion is not scientific validation of reliable defect prediction.
The pilot still has 12 assistant-reviewed positives, three in the test partition,
and substantial language/domain shift. Its target is an observed future correction,
not proven defect presence at the source snapshot. No new performance results or
improvement claims were introduced in Phase 7.

## Handoff and optional live step

Use [FINAL_DEMO_AND_API_SETUP.md](FINAL_DEMO_AND_API_SETUP.md) for the demonstration,
manual browser checks and **exactly when to add your own Groq key**. Do the mock/local
demo first. Enter a key only if you want the real LLM step; all completed checks
and the ML application work without it. No actual `.env` credential file was edited
by this phase, and live mode remains an explicit user configuration.

The final report is [SEMESTER_REPORT.md](SEMESTER_REPORT.md). Add your own submission
cover details and real screenshots if required by your instructor; no screenshots
or user-study results have been fabricated. Keep the recorded weak-label/data-size
limitations in the submitted report. Deployment remains a separate decision.
