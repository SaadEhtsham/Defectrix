# Phase 1: inherited ML baseline contract

This document describes the inherited model contract, not a corrected training protocol.
Phase 2 now measures corrected source/history features separately; see
[PHASE2_FEATURES.md](PHASE2_FEATURES.md). Prediction and SHAP still use this v1 contract
only in explicit legacy mode. New scans now use the versioned model and numerical
SHAP described in [Phase 5](PHASE5_EXPLANATIONS.md). Phase 3 supplies a separate
[snapshot dataset](PHASE3_DATASET.md), and [Phase 4](PHASE4_TRAINING.md) has trained
three separate pilot models. The selected versioned pipeline now drives new scans; original files remain unchanged.
No dataset regeneration, relabeling, retraining, feature changes, or new performance claims
are part of Phase 1. The checked-in `model_manifest.json` identifies the exact inherited
files. The Python lock describes the local verification environment, not the unknown
original training environment.

## Prediction unit and supported input

- One row is one Java, Python, or C++ file at a selected Git commit.
- Live prediction scans the supported snapshot, not only changed files.
- The local launcher defaults to 500 files, one prediction worker, and two numerical
  threads. These limits do not establish complete repository/history coverage.
- Test files can be predicted and flagged separately. Training exclusions differ.
- Source files are read as text; repository application code is not executed.

## Current feature definitions

The manifest records the required order of the 19 model inputs.

| Feature | Existing meaning and limitation |
| --- | --- |
| `nosi` | Pattern-based static method-call count. |
| `dit` | Inheritance pattern: effectively 1 or 2, not actual hierarchy depth. |
| `cbo` | Imports plus selected object creation patterns, not standard coupling analysis. |
| `rfc` | Pattern-based method calls/interactions. |
| `loc` | Nonblank lines after simple comment-prefix filtering; multiline comments/docstrings are imperfect. |
| `comparisonsQty` | Operator/keyword matches; may include strings, comments, and generic brackets. |
| `returnQty` | Return keyword matches, including possible comments/strings. |
| `wmc` | Methods plus selected control-flow matches, not standard cyclomatic complexity. |
| `lcom` | Method-count/field-count approximation, not standard cohesion analysis. |
| `totalMethods` | Pattern-based function/method count. |
| `file_change_count` | Prior path changes, limited to the available Git history and a 200-entry search. |
| `file_bug_fix_count` | Prior matching commit messages: fix/fixed/fixes/bug/bugfix/defect/fault/crash/exception/error/failure/broken/incorrect. |
| `recent_file_change_count` | Prior file changes within 90 days of the anchor commit. |
| `days_since_last_change` | Days since previous path change; 9999 when none is found. |
| `last_change_lines_added` | Insertions in the previous path change. |
| `last_change_lines_deleted` | Deletions in the previous path change. |
| `last_change_churn` | Previous insertions plus deletions. |
| `last_change_file_count` | All files changed in the preceding file-change commit. |
| `author_file_change_count` | Prior changes by the selected commit's author. |

Process inputs are capped, transformed with `log1p`, and standardized using the saved
statistics. Do not run archived standalone prediction scripts against this model:
some omit these transformations or expect absent artifacts.

## Current labels and evaluation limitations

The builder labels files from bug-keyword commits as 1 and measures their pre-fix
parent source. It labels files from selected non-bug-keyword commits as 0 and measures
their post-change source. Other messages are skipped. These are weak labels, not
confirmed file defects or proven clean files. Positive history features are anchored
to the fixing commit, not exactly the source snapshot. Nine snapshot identities in
the inherited CSV have conflicting labels.

The existing trainer uses random stratified row splits (64% fitting, 16% validation,
20% test). Related repositories, files, commits, and two exact snapshot identities
overlap training/test. Scaling includes validation data, and the winning model is
chosen by test F1. Saved metrics therefore do not establish performance on unseen
repositories. Preserve them as inherited evidence only.

## Outputs and explanation meaning

The saved XGBoost model produces a score called `defect_risk_probability` in the
existing API. It is not a verified calibrated probability. The default classification
threshold is 0.34; separate risk bands start at 0.40 and 0.70. Existing SHAP text
describes the five largest absolute contributions; numeric values, baseline, and
units are not retained in the API. The dominance warning is not statistical confidence.

## Correction sequence (Phase 1 historical plan; Phases 2-5 now complete)

Phase 2 has unified extraction and documented history coverage, with a v1 compatibility boundary. Phase 3 now provides
snapshot-time features and future-window labels with provenance, assistant diff
reviews and negative spot checks. It remains a pilot requiring human verification.
Phase 4 now uses repository-separated tuning/evaluation and preserves all three models
in a separate versioned run. Its measured pilot results are documented separately.
Phase 5 now retains numeric SHAP evidence and uses shared deterministic top-five ranking.
Metrics must be measured from the resulting experiments; no target scores are promised.
