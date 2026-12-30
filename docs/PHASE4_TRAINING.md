# Phase 4: reproducible local training and evaluation

This is the Phase 4 experiment record. [Phase 5](PHASE5_EXPLANATIONS.md) now
integrates its selected pipeline into new repository scans without retraining.

Phase 4 trains Logistic Regression, Random Forest and XGBoost using the separate
Phase 3 dataset. All three complete pipelines are saved. No paid API, network
request, new dependency, deployment work or application-model replacement is needed.

The new comparison is visible in **How It Works > Model Evaluation**, above the
clearly labeled inherited-model evaluation. FastAPI serves it through
`GET /model-evaluation/phase4`. If the bundle is absent or its hashes fail, the
comparison is unavailable while existing repository predictions keep working.

## Data and leakage controls

Training first validates Phase 3 artifact hashes, labels, source cutoffs and the
prepared subset. Only its 25 named corrected measurements are model inputs.
Repository URLs, paths, dates, identities and future evidence remain metadata.
Unknown outcomes never enter fitting or scoring.

An additional label-independent cohort rule excludes bundled/vendor/external path
segments and every source digest occurring in multiple repositories. This catches
copied fmt code inside spdlog and shared empty files. **52 rows are excluded**,
with IDs and reasons recorded in `cohort_exclusions.csv`; Phase 3 remains unchanged.
There are 1,303 experimental rows and all 12 positive outcomes remain. This is not
proof that all near-duplicates or common-library dependencies have been detected.

Repositories are sorted by `SHA256("42:" + repo_url)`. The first half are training,
the next one validation, and the rest test. Assignment never uses labels; inadequate
class support fails instead of searching seeds. The experiment records:

| Partition | Repositories | Rows | Positive | Negative |
| --- | --- | ---: | ---: | ---: |
| Training | JSON-java, Gson, spdlog | 897 | 7 | 890 |
| Validation | fmt | 229 | 2 | 227 |
| Test | Requests, itsdangerous | 177 | 3 | 174 |

Within training, leave-one-repository-out folds choose parameters using mean
repository average precision. Each fold has independent preprocessing and weights.
Whole repositories stay together, including repeated file snapshots.

## Fitting and selection

The saved pipeline performs these operations in order:

1. Validate the ordered feature allowlist and nonnegative finite-or-missing values.
2. Apply `log1p` to measurements while retaining missing values.
3. Impute each feature using the fitting fold's median. An entirely missing fitting
   feature uses zero and retains its position.
4. Standardize features for Logistic Regression using that fitting fold only.
5. Fit the classifier. LR and RF use balanced class weights; XGBoost's positive
   weight is the fitting fold's negative/positive ratio. There is no oversampling.

The small fixed search uses two candidates per model:

| Model | Candidates | Other fixed settings |
| --- | --- | --- |
| Logistic Regression | C = 0.1, 1.0 | liblinear, balanced weights, max 2,000 iterations |
| Random Forest | max depth = 4, 8 | 100 trees, min leaf 2, sqrt features, balanced weights |
| XGBoost | max depth = 2, 3 | 80 trees, learning rate 0.05, min child weight 2, CPU histogram |

This gives 18 inner-fold fits and three final training-partition fits per run.
Search is sequential and numerical/estimator threads are capped at two.
No early stopping or fitting uses validation or test repositories.

After the training-only parameter search, each model's threshold maximizes F1 on
the validation repository over a fixed 0.01..0.99 grid. Ties prefer the threshold
closest to 0.5, then the higher threshold. Model selection uses validation average
precision, then validation F1, then model ID. `selection.json` is saved before test
inference. The fitted training model is retained; validation is not merged back
into fitting after threshold selection.

All three frozen models are then evaluated on the same test repositories. Test
results must not guide parameter, threshold, seed or winner changes. The result
table's selected marker means **validation choice**, not highest test score.

## Measured pilot results

| Model | Validation AP | Threshold | Test precision | Test recall | Test F1 | Test AP | Test ROC-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression (validation choice) | 0.558824 | 0.99 | 0.166667 | 0.333333 | 0.222222 | 0.072090 | 0.557471 |
| Random Forest | 0.080128 | 0.14 | 0.125000 | 0.333333 | 0.181818 | 0.109185 | 0.737548 |
| XGBoost | 0.162500 | 0.72 | 0.000000 | 0.000000 | 0.000000 | 0.049286 | 0.663793 |

AP means scikit-learn **average precision**, not trapezoidal PR curve area.
Constant-score test AP is 0.016949, the positive prevalence. Always predicting
negative achieves 0.983051 accuracy while finding none of the positives. Its high
accuracy illustrates why accuracy alone is insufficient. The constant training-
prevalence reference has better test Brier/log loss than these fitted models;
the class-weighted scores must not be presented as calibrated defect probabilities.

The selected LR test confusion matrix is `[[169, 5], [2, 1]]`, ordered
`[[TN, FP], [FN, TP]]`. Its 0.99 threshold was selected on just two validation
positives and is unstable. RF has higher test AP, but the winner stays LR because
test data cannot be used for selection. No post-test tuning was performed.

Evaluation exports accuracy, positive precision/recall/F1, ROC-AUC, AP, balanced
accuracy, Brier score, log loss, confusion matrices, class support and per-repository
results. ROC-AUC/AP are null when a repository has only one observed class;
undefined ranking metrics are not converted into perfect or zero scores.

## Artifacts and local commands

Run from the project root, using the existing `.venv`:

```powershell
# Check the recorded experiment, including all three saved-model replays.
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_training_run.py

# Train a reproducibility run into a NEW directory; never overwrite run-001.
.\.venv\Scripts\python.exe ml_workspace/scripts/train_github_dataset_model.py --output-dir .local/my-phase4-reproduction

# Test the application and training safeguards.
.\.venv\Scripts\python.exe scripts/test_local.py
```

`--no-model-replay` validates exported evidence without deserializing models.
Model replay loads only trusted locally generated joblib files. Checksums detect
accidental changes; they are not authentication for externally supplied pickles.
Do not change the split seed or tune settings in response to these test results.

The canonical bundle is `ml_workspace/results/phase4/run-001/`:

| Artifact | Purpose |
| --- | --- |
| `models/*.joblib` | Three complete raw-measurement pipelines, about 57 KiB combined. |
| `protocol.json` | Split/search/preprocessing/selection rules written before fitting. |
| `cohort_exclusions.csv`, `splits.csv` | Excluded identities and exact partition membership. |
| `search_results.json` | Parameters and repository-held-out fold scores. |
| `selection.json` | Validation-only winner, thresholds and parameters, frozen before testing. |
| `evaluation.json`, `model_comparison.csv` | Actual metrics, baselines, class support and limitations. |
| `predictions.csv` | Validation/test file scores, labels and thresholds for each model. |
| `run_manifest.json` | Dataset/code/artifact hashes, package versions and provenance. |

`shared/model_artifacts.py::predict_saved` loads a chosen pipeline and accepts only
the ordered corrected feature frame. It applies the saved preprocessing before
inference. It does not accept legacy measurements or produce SHAP text.

The old trainer is preserved in
`ml_workspace/scripts/archive/train_github_dataset_phase3_legacy.py` as historical
code. The active trainer is import-safe and writes versioned artifacts rather than
overwriting the inherited nine-file baseline.

## Interpretation and phase boundary

Validation on 2026-12-29 used the existing Python virtual environment:

- Backend: 79 tests, 78 passed and one Windows symlink-permission skip.
- Frontend: 17 tests passed; TypeScript/Vite build passed.
- Saved-model validator: three models, 1,218 validation/test predictions replayed,
  no repository overlap, no network. Median/scaler parameters matched training only.
- Reproducibility: a second run in ignored `.local/phase4-reproduction/` had identical
  serialized models, partitions, search, choices, evaluation and comparison CSV.
  Exported RF scores differed by at most 1.11e-16 from parallel floating-point
  accumulation; LR/XGBoost scores and all predicted labels were identical.
- Baseline hashes and locked dependencies passed; `pip check` found no broken
  requirements. No deployment files or frontend lockfile were changed.

Implementation files are `shared/training_pipeline.py`,
`shared/model_artifacts.py`, `ml_workspace/scripts/phase4_training.py`, the updated
training CLI and new `validate_training_run.py`. FastAPI adds one read-only endpoint;
React adds `Phase4Evaluation.tsx`, API/types and a panel on `HowItWorksPage.tsx`.
Twelve training safeguard tests, one API test and three React tests cover the new
behavior. Existing tests continue exercising the inherited model, SHAP, history
and CSV flow. Existing Starlette/HTTPX deprecation warnings remain.

Twelve assistant-reviewed positives, one validation repository and correlated
snapshots cannot establish reliable generalization. A future fix does not prove
the defect existed at the snapshot, and a negative does not prove defect-free
code. Review censoring, keyword screening and repository/language differences
remain material limitations. No confidence intervals are claimed from treating
these correlated snapshots as independent observations.

Phase 5 has now integrated the selected versioned model with live prediction,
numerical SHAP for its actual preprocessing/model, and consistent top-five ranking.
The experiment artifacts remain unchanged. See its separate validation record. Phase 6 Groq work and
Phase 7 integration/documentation also remain separate.
