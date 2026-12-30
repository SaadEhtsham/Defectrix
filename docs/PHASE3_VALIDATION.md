# Phase 3 validation - 2026-12-29

Phase 3 implements a separate snapshot dataset and an evidence-based review workflow.
No model was trained, no application model was replaced, and no performance score
was invented. Phase 4 still requires explicit approval.

## Implemented changes

- Shared extraction now accepts exact Git blob bytes, preserving Phase 2 behavior.
- The active dataset builder collects immutable file snapshots, measures features
  only at their source cutoff, and observes the following 90-day window separately.
- Labels have three states: reviewed future correction, no observed qualifying
  correction, and unknown. Commit keywords only create review candidates.
- File-level reviews pin the commit, parent, paths and diff digest. Renames are
  followed; deletion and later readdition do not share a file identity.
- Deterministic sampling happens before labels. Unknown outcomes remain in
  `dataset.csv` and are excluded from the prepared `training.csv`.
- Manifests record source/blob identifiers, coverage, code and artifact hashes,
  package versions and an explicit 25-feature allowlist. Grouping identifiers,
  dates and future evidence are excluded from model inputs.
- Relabeling preserves prior revisions; append writes a new version. Old keyword
  helpers remain available in the archive. Analysis is read-only; in-place
  enrichment is replaced by provenance validation.
- Added an optional unexecuted provenance notebook, offline validator and 20
  dataset/label tests. No new Python dependencies or paid API calls were needed.

## Actual collected pilot

Six public single-branch Git caches were collected without checkout. Source code
was inspected as data; repository application code and upstream tests were not run.
Caches occupy about 97 MiB locally. Collection is sequential with bounded caches,
100 files per requested snapshot and a 200-change per-file history cap.

| Repository | File snapshots | Eligible positive outcomes |
| --- | ---: | ---: |
| Requests | 143 | 3 |
| itsdangerous | 45 | 0 |
| JSON-java | 211 | 2 |
| Gson | 400 | 1 |
| fmt | 296 | 2 |
| spdlog | 400 | 4 |
| Total | 1,495 | 12 |

The four requested calendar dates resolve to 23 distinct repository snapshots.
There are 1,405 matched future file-change events and 274 fix candidates.
Thirty-nine file-level review records contain 32 decided reviews and seven pending
reviews. Review records explicitly identify **assistant source review**, not human
verification. Twelve additional negative-window spot checks examined local Git
path history. Issue references were not independently verified through an issue API.

The resulting outcomes are **1,343 negative, 12 positive and 140 unknown**.
The prepared subset contains 1,355 labeled rows. All sampled future windows have
complete recorded coverage; the unknown outcomes here are unresolved candidates.
The original raw feature checkpoint remains unchanged after review updates:

```text
feature_rows.jsonl SHA-256:
523fab8e7afc5051ab8e3767b7bf5f2949e3d216cea8776c4026b4de218cd718
```

## Checks executed

| Check | Result |
| --- | --- |
| Full isolated backend suite | 66 tests: 65 passed, one skipped because this Windows account cannot create symlinks. |
| Dataset validation | Artifact checksums, identities, cutoff consistency, label replay, eligible subset and feature exports passed. |
| Offline Git replay | 18 file snapshots re-extracted; all 32 decided review diffs checked against pinned Git history. No network used. |
| Original artifact baseline | All nine inherited dataset/model/evaluation files and locked package versions passed. |
| Dependency consistency | `pip check`: no broken requirements. |
| Whitespace and scope | `git diff --check` passed; deployment files and frontend dependency lock unchanged. |

The backend suite includes the real inherited model/SHAP/local API smoke test,
history and CSV integration. The Starlette HTTPX deprecation warning remains.
Frontend source was unchanged in Phase 3; its Phase 2 tests/build were not repeated.

## Interpretation and next-phase boundary

This pilot is highly imbalanced: only 12 reviewed positive outcomes. Human label
checking and broader collection may be needed before meaningful evaluation. A
future correction does not establish that a defect already existed at the snapshot;
absence of an observed correction does not prove a file is defect-free. Keyword
screening can miss fixes, and censoring unreviewed candidates can bias the subset.
First-parent history and Git rename/time metadata have further limitations.

Validation confirms the recorded workflow and evidence are internally consistent;
it does not establish ground truth or predictive accuracy. The basic prerequisite
flag in the validator checks only both classes and repository count. It is not a
claim that this pilot is sufficient for reliable model comparison.

Phase 4 must implement repository-separated fitting/validation/test evaluation,
training-fold preprocessing, imbalance handling and all three requested models.
The inherited trainer must not be applied directly to this dataset. The app keeps
its inherited prediction/SHAP contract until an approved replacement is validated.

See [the dataset workflow](PHASE3_DATASET.md) for commands and
[local development](LOCAL_DEVELOPMENT.md) for application startup.
