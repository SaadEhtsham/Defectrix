# Phase 5: versioned prediction, numerical SHAP and top five

Phase 5 connects the Phase 4 validation-selected **Logistic Regression** pipeline to
new repository scans. It uses corrected `source-v2` measurements and the pipeline's
saved log transform, median imputation and scaling. The inherited predictor remains
available explicitly; old datasets, models, evaluation files and history are preserved.
No models were retrained, no LLM API was contacted, and no dependencies were added.

## What the user sees

- A scan-wide list of the five highest-scored files, or fewer when fewer were scored.
  It includes test files, which retain their test-file flag.
- The model name/run identity, its uncalibrated-score warning and dataset limitations.
- A numerical SHAP section for each scored file: baseline, signed contributions,
  output units, reconstructed output/score and additivity check.
- Raw feature values beside the actual fitted classifier input. Missing values are
  marked as imputed rather than displayed as observed zeroes.
- Source/history coverage and the paths/reasons of files that could not be scored.
  An omitted or unscored file may have greater risk than any displayed file.
- History and CSV preserve the same model identity, raw score, numerical evidence
  and scan ranks. Selected exports retain original ranks; they do not create a new
  top-five list from the selected subset. PDF shows the original scan top five and
  a numerical reconstruction summary; CSV contains all contributions.

The existing API field `defect_risk_probability` and CSV header `Risk Probability`
remain for compatibility. Their meaning is an **uncalibrated model risk score**.
Likewise `Defective`/`Non-defective` are compatibility labels for above/below a review
threshold, not verified ground truth. Fixed High/Medium/Low display bands remain
heuristics (0.70/0.40), independent of the classification threshold.

## Exact model and threshold

`VersionedPredictionService` verifies the Phase 4 run hashes and loads the saved
pipeline as a whole. It selects only the ordered 25-feature allowlist. Corrected
measurements are never sent through the inherited preprocessing, and a legacy
feature payload does not override corrected values.

The default is the validation-selected LR threshold **0.99**. Custom thresholds
accept finite values from 0.01 through 0.99; the frontend, API and services agree.
An override changes threshold labels, not scores, SHAP contributions or ranking.
This unusually high fitted threshold reflects the tiny validation set and must
not be treated as evidence of calibration.

Files need valid static measurements and usable history. A known 200-change cap
is accepted with its coverage flag; shallow/error/ambiguous history is excluded,
matching the Phase 3 eligibility policy. Legitimately nullable measurements, such
as a new file's previous-change age, use the saved training imputer. Exclusions
are reported in `prediction_coverage`, independently of source scan coverage.

## Fixed SHAP reference and units

`ml_workspace/results/phase5/background.csv` contains 64 **training file snapshots**.
They are chosen by a deterministic sample-ID hash from Phase 4's training partition,
without labels, validation/test rows or current prediction requests. The reference
manifest pins its values and fitted-run digest. Runtime validates its hash and
training membership. The offline checker also compares every background value
with the original prepared training subset.

| Model | Explainer | Explained output | Reconstruction |
| --- | --- | --- | --- |
| Logistic Regression (active) | LinearExplainer | Positive-class log-odds after fitted preprocessing | baseline + all SHAP values = decision output; sigmoid(total) = risk score |
| Random Forest | Interventional TreeExplainer | Positive-class probability output | baseline + all SHAP values = risk score |
| XGBoost | Interventional TreeExplainer | Raw positive-class margin, in log-odds | baseline + all SHAP values = margin; sigmoid(total) = risk score |

All three are supported by the versioned services and checked offline; LR remains
the active validation choice. Explainers operate on the fitted transformed features,
which map one-to-one to the 25 raw feature names. A log-odds contribution is **not**
a percentage-point contribution. A margin baseline transformed by sigmoid is not
the mean background probability. Contributions describe the model relative to its
reference; feature dependence and interventional assumptions prevent causal claims.

Every published explanation retains all 25 signed values and verifies both its
output sum and reconstructed score against the actual prediction. Numerical
tolerance is `atol=2e-5, rtol=2e-5`, allowing tree-model floating-point differences.
The reported error is retained. Only the largest five absolute contributions drive
the short text; they are never presented as the complete additive sum.

A SHAP computation/shape/additivity failure marks the explanation unavailable and
retains the prediction. It does not invent replacement factors. A missing or
tampered reference is rejected during initialization instead of silently choosing
a request-dependent reference.

## Ranking and persistence

`shared/risk_ranking.py` sorts by descending **unrounded** score, then by file path
in Unicode code-point order. It assigns `risk_rank` and `is_top_five` and handles
empty scans and fewer than five files. Sync/async APIs return the same `top_five`,
`ranking`, `model_metadata` and `prediction_coverage` structure.

The frontend uses server ranks, with an equivalent deterministic fallback for
older records. Table filters/selections never change the scan-wide top five.
The top-five scope is successfully predicted supported files; scan caps and
unavailable measurements prevent claims that it covers the entire repository.

SQLite receives two additive JSON columns: `prediction_runs.prediction_context`
and `prediction_results.result_evidence`. Existing records are preserved. New
records retain numerical SHAP and model provenance when reopened; older records
show that numerical evidence was not recorded rather than manufacturing it.

CSV appends ranks, top-five flags, model ID, full SHAP JSON, baseline, units and
reconstruction status. Existing column names remain available. Its scan metadata
explains partial coverage and selected-row exports. New versioned scores are not
rounded before ranking, persistence or CSV writing.

## Run and verify locally

Use the existing `.venv`; no API key or new installation is needed. Restart the
backend to load Phase 5, then start the frontend in another terminal:

```powershell
# Terminal 1, project root:
.\.venv\Scripts\python.exe scripts/run_local.py

# Terminal 2:
cd frontend
npm.cmd run dev
```

Open `http://127.0.0.1:5173`, scan a small public Python/Java/C++ repository using
Local Cache Mode, and check model identity, the default 0.99 threshold, coverage,
top five and numerical SHAP. Reopen history and export selected CSV rows: their
original ranks and explanations should agree. GitHub collection needs internet;
the checks below are entirely offline.

```powershell
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_shap.py
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_training_run.py
.\.venv\Scripts\python.exe scripts/check_local_baseline.py
.\.venv\Scripts\python.exe scripts/test_local.py
cd frontend
npm.cmd test
npm.cmd run build
```

The reference is already prepared. `prepare_shap_background.py` supports a new output
directory if a separate reference needs reproduction; it refuses to overwrite an
existing one. No reference regeneration is needed for normal startup.

The optional backend setting `PREDICTION_MODEL_MODE=legacy` restores the inherited
prediction/explanation path explicitly. Default `versioned` requires the protected
Phase 4 run and Phase 5 reference; startup errors should be resolved by checking
those files. Never regenerate manifests simply to hide a mismatch. Legacy runs
and old history do not gain new-model numeric explanations retroactively.

## Checks and limitations

The standalone offline check verified eight additional training snapshots for each
of the three models (24 numerical reconstructions), without fitting or measuring
new predictive performance:

| Model | Maximum output additivity error | Maximum score reconstruction error |
| --- | ---: | ---: |
| Logistic Regression | 8.88e-16 | 1.39e-17 |
| Random Forest | 1.87e-9 | 1.87e-9 |
| XGBoost | 1.28e-7 | 2.07e-8 |

Actual structured results and source fingerprints are in
`ml_workspace/results/phase5/validation_report.json`. Tests cover exact pipeline
inputs, fixed-background batch invariance, missing values, SHAP failure handling,
thresholds, history/CSV identity, ranking ties, empty/small scans and async responses.
The local API smoke test uses the real versioned model, SHAP, temporary Git history
and SQLite without Groq. Legacy compatibility tests remain.

On 2026-12-30, the full backend suite ran 93 tests: 92 passed, one skipped because
the Windows account cannot create symlinks. All 23 frontend tests passed and the
TypeScript/Vite build passed. Existing Starlette/HTTPX and Pydantic validator
deprecation warnings remain. `/health` reports the active model identity.
Targeted ESLint checks passed for the new components, ranking helper and related
types/components. The full existing lint command still reports five pre-existing
errors: state updates in effects on Feedback/History pages and Fast Refresh rules
for helper exports in History/Result pages. These do not block tests or the build.

Implementation changes are concentrated in the two new versioned services,
`shared/risk_ranking.py`, the pipeline/report/API/job/history adapters, export
schemas and the React top-five/numerical-evidence components. The new background
builder and offline explanation validator require no additional packages.

The Phase 4 pilot still contains only 12 assistant-reviewed positive outcomes,
including three in the test partition. Explanation correctness does not establish
prediction accuracy, calibration or confirmed defects. No model score has been
improved or reselected based on test results in this phase.

Phase 6 now adds the [quality review agent](PHASE6_QUALITY_REVIEW.md) using mock
validation and optional Groq support. Phase 7 is now complete; see [final validation](PHASE7_VALIDATION.md). No Groq
credentials or calls are required for prediction or SHAP.
