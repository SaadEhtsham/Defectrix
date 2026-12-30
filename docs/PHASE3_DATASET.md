# Phase 3: snapshot outcomes and dataset provenance

This phase builds a new **local research dataset**. It does not retrain or replace
the application model. The inherited CSV, estimator and evaluation files remain
unchanged by Phase 3. [Phase 4](PHASE4_TRAINING.md) now provides separate trained
pilot artifacts; [Phase 5](PHASE5_EXPLANATIONS.md) now integrates the selected model.

## Target and uncertainty

Each example is one supported source file at an immutable Git snapshot. Features
come from that snapshot and its preceding history only. The outcome asks whether
the file receives a reviewed correction during the following **90 days**.

| Value | Meaning |
| --- | --- |
| `1` | A file-level diff in the future window was reviewed and accepted as a correction. This does not prove the defect existed at the snapshot time. |
| `0` | No observed qualifying correction in a completely observed window, with no unresolved fix candidate for that file. This is not a claim that the file is defect-free. |
| Empty / `unknown` | Incomplete future observation, unresolved candidate, shallow history or ambiguous temporal evidence. Never silently converted to zero. |

Messages containing fix/bug/regression/correction terms are **candidates**, not labels.
All changed files do not inherit a commit label. Each accepted/rejected file has its
own reviewer record and pinned diff digest. A new regression-test addition or a
documentation-only edit can therefore be rejected even when another file in the same
commit receives a positive review. Ambiguous changes remain pending.

Bare `#123` references may identify issues or pull requests. They are stored as
unverified references, not asserted to be confirmed bug issues. The collection uses
public Git history, not authenticated issue APIs. Reviews record the reviewer kind:
**assistant review is not human verification**. Upstream source tests are not executed.

## Local corpus and resource choices

`ml_workspace/data/repositories_phase3.json` specifies six small public repositories:
Requests, itsdangerous, JSON-java, Gson, fmt and spdlog. This retains Python, Java and
C++ representation while avoiding automatic full clones of the large original
Bitcoin/OpenCV/Electron/Spring/Kafka/Elasticsearch/Django/pandas list. The original
`repositories.txt` is preserved.

- Four fixed calendar requests: January, April, July and October 2024.
- Each request resolves to the latest observed first-parent commit at or before it.
- The outcome window begins at the **actual source commit time**, not the requested
  calendar date. Identical resolved snapshots are sampled only once.
- At most 100 eligible files per snapshot, ranked by a deterministic SHA-256 of
  seed/repository/source commit/path. Selection is independent of future outcomes.
- Test files are included and flagged consistently with Phase 2. No label balancing,
  invented examples, synthetic positives or oversampling is performed.
- Features reuse the Phase 2 extractor. Static bytes are read from Git blobs directly;
  no checkout, repository imports, build hooks, external diff drivers or text conversion.
- Blob size, static cache, process-history search and diff cache stay bounded. Repos
  are handled one at a time. Existing local numerical thread/worker limits remain.
- Source snapshots, repository observation heads, observation end times, code hashes,
  package versions and file hashes are recorded. Later tip movement cannot silently
  change an already collected bundle.

The configured `as_of` is an upper bound. Observation coverage ends at the pinned
repository tip's recorded commit time; a request date alone never proves a complete
90-day outcome window. Git time is metadata, not a trusted wall-clock certificate.

## File identity and temporal rules

The collector walks only first-parent descendants of a selected snapshot. It maps
renames forward, stops a file identity at deletion, and does not join a newly added
file to a deleted predecessor merely because their names match. Renames are Git
heuristics rather than perfect identity. Shallow or temporally ambiguous evidence
is censored. Fixes outside the window do not label a snapshot.

`feature_cutoff_sha` equals `source_commit_used`, and `feature_cutoff_at` equals
`snapshot_at`. `source_blob_sha` and `source_sha256` identify the exact bytes measured.
The same history-extraction function used by the application is called at the source
commit, never at a later fixing commit. Missing values remain missing. Labels,
future references, dates and review evidence are excluded from the explicit
`model_feature_columns` allowlist.

A history truncated solely at the known 200-file-change cap remains usable as a
bounded measurement. Its coverage flag and nullable change rate remain visible.
Shallow history, extraction errors and uncertain dates make a row ineligible.
Phase 4 must handle missing values inside its training folds.

## Bundle files

The default directory is `ml_workspace/data/phase3/`:

| File | Purpose |
| --- | --- |
| `dataset.csv` | All sampled snapshots, corrected measurements, three-state outcomes, eligibility flags and evidence IDs. Unknown examples remain visible. |
| `training.csv` | Only eligible labeled rows, with 25 allowed features, target and grouping identifiers. Identifiers are for splitting, never model inputs. No models have been fitted. |
| `feature_rows.jsonl` | Snapshot measurements before labeling; enables review updates without re-extracting source or adding future information to features. |
| `events.jsonl` | Matched future file changes, immutable parent/commit/path evidence, candidate status and candidate diff digests. |
| `label_reviews.json` | Explicit file-level review decisions, reviewer identity/kind, review time, evidence kind and rationale. |
| `collection_manifest.json` | Configuration, pinned Git heads/snapshots, sampling coverage, collector fingerprints and an inspection copy of its implementation. |
| `dataset_manifest.json` | Artifact hashes, exact feature allowlist, measured label/eligibility counts and labeling implementation fingerprints. |
| `audit_queue.json` | Deterministic repository-stratified queue of unresolved candidates. It never automatically accepts them. |
| `negative_audit.json` | Twelve assistant spot checks of negative windows against local Git path history; not proof of defect-free code. |
| `reproduction_config.json` | Collection recipe with immutable repository observation heads instead of movable HEAD references. |
| `validation_report.json`, `analysis_summary.json` | Recorded validation and actual dataset summaries when generated. |

Git caches and full review patches are ignored local artifacts under `.local/`.
The original 2,797-row CSV and model bundle remain protected by the Phase 1 checker.
There is no automatic connection between the new dataset and live predictions.

## Commands (project root, PowerShell)

Use the existing `.venv`; no new Python packages or paid services are needed.

```powershell
# Collect from existing local Git caches into a NEW version directory.
.\.venv\Scripts\python.exe ml_workspace/scripts/build_multi_repo_dataset.py --action collect --output-dir ml_workspace/data/phase3-new

# Reproduce the existing source samples with their original observation heads:
.\.venv\Scripts\python.exe ml_workspace/scripts/build_multi_repo_dataset.py --action collect --config ml_workspace/data/phase3/reproduction_config.json --output-dir ml_workspace/data/phase3-replay

# Explicitly download missing public Git caches only when wanted:
# add --download-missing to the collect command (internet needed, no API key).

# Create a pending review queue; inspect the pinned commit/file diffs before deciding.
.\.venv\Scripts\python.exe ml_workspace/scripts/build_multi_repo_dataset.py --action audit-queue --output-dir ml_workspace/data/phase3 --audit-limit 24

# Apply an edited review file. Previous exported revision is backed up.
.\.venv\Scripts\python.exe ml_workspace/scripts/build_multi_repo_dataset.py --action relabel --output-dir ml_workspace/data/phase3 --reviews path/to/reviews.json

# Offline artifact checks and a sampled replay from the local pinned Git history.
.\.venv\Scripts\python.exe ml_workspace/scripts/validate_dataset.py --verify-git
.\.venv\Scripts\python.exe ml_workspace/scripts/analyze_github_dataset.py
.\.venv\Scripts\python.exe scripts/test_local.py
```

Collection refuses to overwrite an existing bundle. Review updates validate decisions
before replacing exports. Prior CSV, review and manifest revisions are kept under
`revisions/<previous-manifest-hash-prefix>/`. Recollection starts without review
decisions; explicitly apply the original review file to reproduce its labels.
Collection and later labeling/export implementations have separate fingerprints;
the original collector source is retained in the collection manifest.
The append CLI takes `--base-dir`, `--additional-dir` and
`--output-dir`; it writes a new version, checks compatible policies/code, and rejects
conflicting snapshot/event/review identities instead of choosing a label silently.
In-place feature enrichment of the current bundle is not allowed: its old CLI now
validates the pinned bundle. Legacy keyword collection/enrichment helpers remain for
reference; they are not the Phase 3 dataset workflow.

`05_dataset_provenance.ipynb` is an optional, unexecuted reading/inspection notebook.
It shows unknown outcomes and the feature allowlist and does not fit models. The
original notebooks remain available for the inherited workflow.

## Limits that must stay visible in the semester report

This is a small, sampled observational corpus. Fix intent and file attribution can
be wrong; candidate detection can miss corrections without recognizable wording;
an accepted future fix may address code introduced after the snapshot. Neither a
positive nor a negative is proof of latent defect presence/absence at snapshot time.
Unreviewed candidates are censored, so review coverage can also bias the labeled
subset. Human checking and additional repositories/windows may be needed.

No predictive performance is measured in Phase 3. Phase 4 must use the explicit
feature allowlist and repository-separated training/validation/test evaluation,
handle nullable historical values within each training fold, and report class
imbalance and per-repository limitations rather than assuming this pilot is sufficient.
