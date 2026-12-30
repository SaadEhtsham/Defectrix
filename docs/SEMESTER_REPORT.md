# GitHub Code Defect Prediction Using Machine Learning

Semester-project report based on the implemented local application. Add your own
name, student ID, course, instructor and submission date to the submission cover.
This report distinguishes measured results from proposed future improvements.

## Abstract

This project adapts the existing SDP-for-GitHub application to prioritize source
files for review using machine learning. A user selects a public GitHub repository
and commit. The application measures source size, complexity and prior changes,
then returns file-level risk scores, numerical SHAP explanations and the five
highest-scored files. Logistic Regression, Random Forest and XGBoost are trained
and compared using separate repositories for fitting, validation and testing.
A quality review agent calls Python prediction and explanation tools to produce
grounded review and testing suggestions. Mock and local modes work without an API
key; optional Groq support is implemented but not live-verified.

The collected pilot contains 1,495 file snapshots and only 12 reviewed positive
outcomes. Labels indicate an observed future correction, not a proven defect at
the original snapshot. Logistic Regression was selected using validation results;
its test F1 was 0.222222 on a test partition containing three positive examples.
The project demonstrates a reproducible local workflow, not reliable general
defect detection or calibrated defect probabilities.

## 1. Problem and objectives

Reviewers cannot always examine every file equally closely. This project asks
whether measurable source and change-history signals can help order a review
queue. It does not replace code review, tests, compilers or static analyzers.

The implemented objectives are public-repository input; source/history collection;
shared feature extraction; file-level ML scores; three-model comparison; top-five
ranking; numerical SHAP; CSV export; and a tool-using quality review agent.
The application runs locally using free libraries. Deployment was excluded.

The work reuses [Penkei/SDP-for-GitHub](https://github.com/Penkei/SDP-for-GitHub),
including its React/FastAPI application, repository interfaces, storage, feedback,
job progress and report features. It preserves the inherited artifacts for
comparison and explicit legacy compatibility. It is an adaptation, not a claim
that all original code or algorithms were written by the student.

## 2. Architecture and technology

```mermaid
flowchart TD
    A[React: public repository and commit] --> B[FastAPI job API]
    B --> C[GitHub metadata and permitted Git interfaces]
    C --> D[Shared source and prior-history extraction]
    D --> E[Saved source-v2 preprocessing and selected model]
    E --> F[Fixed-reference numerical SHAP]
    E --> G[Full-precision file ranking]
    F --> H[Results, SQLite history and CSV/PDF]
    G --> H
    H --> I[Quality review: bound Python tools]
    I <--> J[Mock planner or opt-in Groq]
    I --> K[Validated review/testing recommendations]
    K --> L[Saved review, text and JSON]
```

React displays job progress and results. FastAPI performs collection and inference.
Pandas organizes measurements and exports. Scikit-learn supplies Logistic Regression,
Random Forest, pipelines, imputation and evaluation. XGBoost provides the third
estimator. SHAP explains the exact fitted classifier inputs. SQLite stores local
history and reports. The optional LLM uses existing HTTPX, without an agent SDK,
embedding database, local LLM download or additional server.

The local launcher uses one prediction worker and two numerical threads. Scans
default to a 500-file cap, source files have a 2 MiB extraction cap, and history
search is bounded at 200 prior file changes. These are resource limits, not proof
that a complete repository has been analyzed. An 8 GB laptop is the design target;
no peak-RAM benchmark is claimed.

## 3. Data collection and label design

### 3.1 Snapshot corpus

The corpus uses six public repositories: Requests, itsdangerous, JSON-java, Gson,
fmt and spdlog. Four calendar anchors in 2024 resolve to 23 distinct immutable
repository snapshots. At most 100 eligible files per snapshot are selected by a
deterministic hash of seed/repository/commit/path, independently of future labels.
Source features come from the exact Git blob and history preceding that snapshot.

Repository observation heads, source commits, blob/content digests, dates, coverage,
review evidence, implementation fingerprints and package versions are recorded.
The original CSV is preserved; the new bundle is `ml_workspace/data/phase3/`.
Reproduction uses pinned heads rather than a movable current branch tip.

### 3.2 What the target means

The operational target is: **does this file receive a reviewed correction in the
90 days following the source snapshot?** This is a proxy for review risk.

| Target | Interpretation |
| --- | --- |
| 1 | A file-specific future diff was reviewed and accepted as a correction. The problem may have been introduced after the source snapshot. |
| 0 | No observed qualifying correction in a complete window, with no unresolved matching candidate. This does not prove defect-free code. |
| Unknown | Incomplete/ambiguous evidence or an unresolved matching fix candidate; excluded from fitting. |

Commit-message words create review candidates, not automatic positives. Review
decisions are file-specific; a test addition or documentation edit does not inherit
another file's positive label. Renames are tracked forward, and deletion/readdition
does not silently join distinct file identities. First-parent history and Git's
rename/date metadata remain imperfect observations.

There are 1,405 matched future file-change events, 274 fix candidates and 39 review
records, of which 32 are decided and seven pending. Reviews are explicitly recorded
as assistant source review, not human ground truth. Twelve negative-window spot
checks were also performed. Upstream tests and issue references were not independently
verified. Candidate wording can miss fixes and selective review can bias the subset.

### 3.3 Actual counts

| Stage | Rows | Negative | Positive | Unknown |
| --- | ---: | ---: | ---: | ---: |
| Collected snapshots | 1,495 | 1,343 | 12 | 140 |
| Prepared eligible subset | 1,355 | 1,343 | 12 | 0 |
| Phase 4 experimental cohort | 1,303 | 1,291 | 12 | 0 |

Phase 4 excludes 52 rows using label-independent rules for bundled third-party
paths and exact source content shared across repositories. This prevents known
copied fmt content in spdlog from crossing partitions. Every excluded identity
and reason is recorded. This does not prove all near-duplicate dependencies are
removed. Phase 3 remains unchanged. No synthetic positives or oversampling are used.

## 4. Feature extraction

The model allowlist contains 25 corrected measurements: 15 static inputs and ten
process inputs, including the recent change rate. Identifiers, dates and future
review evidence are never selected automatically as features.

| Group | Examples and interpretation |
| --- | --- |
| Size | Non-comment source LOC and function/method count. |
| Complexity | File and maximum function cyclomatic complexity; branches, loops, comparisons, returns and nesting. |
| Structural proxies | Import/call/inheritance/cohesion-related measurements; these are lightweight proxies, not full compiler-level coupling or cohesion analysis. |
| Historical activity | Previous modifications, prior message-matched fix activity, recent changes and recent change rate. |
| Previous edit | Age, added/deleted lines, churn and number of files in the preceding change. |
| Author history | Previous file changes by the selected commit author. |

Python uses AST/token analysis without executing repository code. Java/C++ use
Lizard and masked token measurements. Invalid Python yields unavailable metrics,
not zero complexity; C-like token parsing does not certify compilation. Training
and runtime share the same extraction functions and filtering rules. Test files
remain included and flagged.

Missing values remain missing until the fitted pipeline imputes them. Files with
unavailable static measurements or shallow/error/ambiguous history are not scored
in the versioned application. A known history-count cap is retained as a flagged,
bounded measurement. The UI reports omissions and unscored files explicitly.

## 5. Models and evaluation protocol

Logistic Regression is a regularized linear classification baseline. Random Forest
combines decision trees. Their implemented options are described in the official
[Logistic Regression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html)
and [Random Forest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html)
documentation. XGBoost supplies boosted trees using CPU histogram training and a
positive-class weight computed from each fitting fold; see its
[parameter reference](https://xgboost.readthedocs.io/en/stable/parameter.html).

Each complete saved pipeline validates the feature order, applies `log1p`, imputes
training-fold medians and, for LR, standardizes using that fitting fold. LR/RF use
balanced class weights; XGBoost uses that fold's negative/positive ratio.
Preprocessing fitted on test data can leak information; this project follows the
training-only fitting principle described in the
[scikit-learn leakage guide](https://scikit-learn.org/stable/common_pitfalls).

The fixed seed-42 repository hash order assigns three repositories to fitting,
one to validation and two to testing. No seed is searched to improve outcomes.

| Partition | Repositories | Rows | Positive |
| --- | --- | ---: | ---: |
| Training | JSON-java, Gson, spdlog | 897 | 7 |
| Validation | fmt | 229 | 2 |
| Test | Requests, itsdangerous | 177 | 3 |

Within training, leave-one-repository-out folds compare two parameter candidates
per model using mean repository average precision. The small search performs 18
fold fits and three final training-partition fits. Validation chooses each threshold
using F1 on a fixed grid, then chooses the model by validation average precision,
validation F1 and a stable tie-break. Choices are saved before test inference.
Validation is not merged back into fitting after threshold selection.

### 5.1 Measured results

| Model | Validation AP | Threshold | Test precision | Test recall | Test F1 | Test AP | Test ROC-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Logistic Regression (selected) | 0.558824 | 0.99 | 0.166667 | 0.333333 | 0.222222 | 0.072090 | 0.557471 |
| Random Forest | 0.080128 | 0.14 | 0.125000 | 0.333333 | 0.181818 | 0.109185 | 0.737548 |
| XGBoost | 0.162500 | 0.72 | 0.000000 | 0.000000 | 0.000000 | 0.049286 | 0.663793 |

AP means average precision, not trapezoidal PR-curve area. The constant-score test
AP is 0.016949. Always predicting negative reaches 0.983051 accuracy and detects no
positive outcomes, illustrating why accuracy alone is insufficient. The selected
LR test confusion matrix is `[[169, 5], [2, 1]]` in `[[TN, FP], [FN, TP]]` order.
RF has higher test AP, but the winner remains LR because test scores cannot select it.

All three class-weighted models have worse test Brier score/log loss than the
constant training-prevalence reference. Scores therefore remain uncalibrated review
hints. A 0.99 threshold selected using two validation positives is unstable; it is
not evidence of calibrated confidence. Full metrics, per-repository results,
predictions and exact partitions are preserved in the Phase 4 run bundle.

### 5.2 Interpretation limits

The training cohort contains 548 Java, 347 C++ and only two Python snapshots.
Validation contains 210 C++ and 19 Python snapshots; the test cohort contains 177
Python snapshots. Repository separation therefore also introduces substantial
language/domain shift. Very few positive outcomes, correlated snapshots and only
six repositories prevent strong generalization claims. No confidence intervals
are constructed by pretending these rows are independent observations.

These limits are reported rather than corrected by tuning after test results.
Future research should add human-reviewed outcomes and more independent repositories,
particularly Python training examples, and establish a new untouched evaluation split.

## 6. SHAP and top-five ranking

SHAP uses 64 deterministic training-only reference snapshots, never the current
request or held-out data. For LR, the baseline and signed values reconstruct the
decision log-odds; sigmoid gives the model score. Random Forest explanations sum
in positive-class output space, while XGBoost uses its raw log-odds margin. See
[LinearExplainer](https://shap.readthedocs.io/en/stable/generated/shap.LinearExplainer.html)
and [TreeExplainer](https://shap.readthedocs.io/en/stable/generated/shap.TreeExplainer.html).

The application retains all 25 contributions, units, raw/imputed/transformed values,
reference identity and numerical reconstruction error. It checks additivity before
publishing explanatory factors. A failed explanation is marked unavailable while
the prediction remains. SHAP describes the fitted model, not a causal proof of a bug.

Ranks use descending unrounded score and a deterministic file-path tie-break.
The top five cover successfully predicted supported files, not omitted/unscored or
unsupported files. Filtering the UI or selecting a CSV subset does not change
original scan ranks. History, CSV and review reports retain the same evidence.

## 7. Software Quality Review Agent

The agent is bound to a saved server-side scan. Its Python tools replay the actual
model, obtain the actual top five, and retrieve fresh numerical SHAP. Scores must
match the saved model identity and original scan before review. No additional clone
or source-code execution occurs.

Mock mode simulates the LLM but uses real model/SHAP evidence. Local mode uses no
LLM. Optional Groq mode uses its documented
[tool-call protocol](https://console.groq.com/docs/tool-use/overview), with explicit
credentials and opt-in. Only aliases and compact evidence are sent, not real paths
or source code. The LLM selects validated recommendation IDs and existing factors;
Python writes factual report content. Invented probabilities, files or explanation
features are rejected. API/quota/format failures produce a clearly labeled local
report without changing prediction, history or export behavior.

The agent recommends future review/testing actions. It does not claim to have read
the source, executed tests, proved defects or fixed code. Live Groq is optional and
has not been verified with a real account/key.

## 8. Local verification and reproducibility

The final checker `scripts/verify_local.py` runs checks sequentially using the existing
`.venv`: protected artifact/package checks, dependency consistency, backend tests,
dataset validation, saved-model replay, SHAP reconstruction, frontend lint/tests/build
and actual loopback HTTP smoke. It forces Groq off and uses temporary databases and
Git fixtures. It installs nothing and does not retrain the recorded experiment.

Integration fixtures exercise async Python/Java/C++ scans, invalid source, file caps,
partial coverage, history, selected CSV, review persistence/fallback and cleanup.
The runtime smoke serves the built React entry and a real Uvicorn API locally,
checks CORS and performs prediction-to-review requests through HTTP. This is not
a claim of real-browser visual automation or live GitHub/Groq verification.

Exact final results are recorded in [PHASE7_VALIDATION.md](PHASE7_VALIDATION.md).
Earlier phase records remain historical evidence. The lock describes the tested
local environment, not the unknown original upstream training environment.

## 9. Conclusion and future work

The project provides a reusable local system that collects measurements, applies
three reproducible ML pipelines, explains outputs numerically, ranks review work
and generates evidence-linked quality reports. Its main contribution is traceable
engineering and an honest experimental protocol, not high predictive accuracy.

Priority future work is better human-verified labeling, broader independent data,
stronger language coverage, a new held-out evaluation, and calibration checked on
sufficient data. Optional live Groq verification comes after the local workflow and
requires the user's own Free account/key. Deployment remains a separate project.

## Artifact references

- [Dataset provenance](PHASE3_DATASET.md) and `ml_workspace/data/phase3/dataset_manifest.json`.
- [Training/evaluation](PHASE4_TRAINING.md) and `ml_workspace/results/phase4/run-001/`.
- [SHAP/ranking](PHASE5_EXPLANATIONS.md) and `ml_workspace/results/phase5/`.
- [Review agent](PHASE6_QUALITY_REVIEW.md) and the server-stored review tool trace.
- [Final demo and API setup](FINAL_DEMO_AND_API_SETUP.md), including the exact API-key timing.

External documentation explains algorithms/API contracts; measured project results
come only from the repository artifacts. No screenshots, user-study findings,
performance targets or live-provider results have been invented for this report.
