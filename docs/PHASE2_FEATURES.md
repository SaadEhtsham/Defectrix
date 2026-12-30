# Phase 2 — shared feature extraction and coverage

Phase 2 is implemented locally. No dataset was rebuilt, no labels regenerated, and
no model retrained. Phases 3–7 still require explicit approval. Deployment files
are unchanged. No LLM key, SDK, or API call is used.

## One extractor, with a necessary model compatibility boundary

`shared/feature_extraction.py`, `source_paths.py`, `process_metrics.py`, and
`feature_transforms.py` supply the common extraction/filtering/history/transformation
logic. Backend services and ML collection scripts are small adapters to those modules.

The inherited XGBoost model was trained on different metric definitions. Feeding it
corrected values under the old column names would change its inputs without retraining.
Consequently, a scan produces both:

- **`source-v2` measured features:** corrected source metrics and explicit Git coverage.
  These appear in the file table, API `feature_extraction`, SQLite history, and CSV.
- **`legacy-v1` model inputs:** frozen upstream definitions in `shared/legacy_metrics.py`.
  Prediction and SHAP both use these same inputs. They preserve the old limitations,
  including legacy missing-history fallbacks, for compatibility only.

`shared/model_inputs.py` refuses corrected-only inputs for the inherited model rather
than silently mixing schemas. A compatibility test checks unchanged scores from known
inherited inputs; a separate test verifies SHAP uses and describes those same inputs.
Changing the estimator to v2 is Phase 4 work, after Phase 3 creates defensible labels.
No accuracy improvement is claimed by this extraction change.

## Corrected static definitions

Python uses standard-library `ast` and `tokenize`; it never executes imports or code.
Java/C++ use the free Lizard 1.26.2 library for function detection, physical source LOC,
and per-function cyclomatic complexity. The lock also records its small `pathspec`
and `Pygments` dependencies. No compiler, language server, notebook, or GPU is needed.

| Measurement | v2 definition and limits |
| --- | --- |
| Python LOC | Physical lines occupied by non-comment tokens, excluding module/class/function docstrings. Multiline executable string tokens occupy their source lines. |
| Java/C++ LOC | Lizard's physical non-comment source line count. Literals are source data, not control-flow keywords. |
| Python functions/returns/comparisons/assignments | AST nodes; comments, docstrings, and literal keyword text do not count as operations. Python encoding cookies and UTF-8 BOM are supported. |
| Python complexity | One base per `def`/`async def`, plus `if`, loops, exception handlers, conditional expressions, boolean alternatives, comprehension generators/filters and non-default match cases/guards. Nested definitions are counted once. Module/class decisions are recorded separately in the file total; a nonempty module with no functions has one base. Defaults/decorators are not part of a function body. Lambda definitions are not counted as named functions. |
| Java/C++ complexity | Sum of Lizard's per-function cyclomatic complexities; `max_function_complexity` also records the largest. A file with no recognized functions has a function-complexity total of zero. Lizard is lightweight token analysis, not a full compiler or syntax validator. |
| `wmc` | v2 file complexity total, instead of the old raw method/keyword formula. |
| Java/C++ `comparisonsQty` | Only unambiguous `==`, `!=`, `<=`, `>=` operators after masking comments/literals. Standalone `<` and `>` are deliberately omitted because generic/template brackets cannot reliably be separated without a full parser. This is a partial comparison count, not all comparisons. |
| `dit`, `cbo`, `rfc`, `nosi`, `lcom`, nesting | Documented proxies remain for compatibility with the project's feature vocabulary. They are not full inheritance, coupling or cohesion analysis. C-like proxy counts mask strings/comments, including raw strings and Java text blocks. Python proxies use AST nodes. |

Invalid Python syntax yields `static_status=unavailable` and null corrected metrics,
not a fictitious zero-complexity file. Unsupported byte encodings are reported as
unreadable. Java/C++ token analysis does not certify that source compiles.

## File selection and bounded resource use

- Training and serving use the same supported extensions and component-based exclusions.
  `.git`, virtual environments, `__pycache__`, build/generated/vendor/third-party,
  `node_modules`, and `dist` directories are pruned before reading source files.
- Test files are included and consistently flagged, preserving the existing frontend's
  separate test-file display. Neither workflow silently drops them.
- Paths must be repository-relative and remain inside the resolved root. Traversal and
  symlinked source paths are rejected; directory symlinks are not followed.
- Directories and files are sorted, so a 500-file cap selects a deterministic subset.
  Coverage still counts eligible files after the cap, without parsing their contents.
- Source measurement is capped at 2 MiB per file; oversized/unreadable files are counted.
- Scan metadata records eligible/scanned/omitted/unreadable/oversized/unsafe files and
  unavailable static measurements. `complete` refers to this eligibility policy, not
  unsupported languages or generated code excluded by policy.
- Existing local worker/thread limits remain: one prediction worker and two numerical
  threads. History entries and the detailed-diff cache are bounded. The corrected
  extractor uses one log batch and at most one detailed prior-change diff per file,
  with a per-run cache of 128 commit diffs. Legacy compatibility adds its original
  history calculation until retraining allows that compatibility path to be removed.

## Shared history policy

Training and serving both anchor features at the **source snapshot commit**, not a
later fixing commit. They follow the first-parent ancestry and Git's rename detection,
exclude the anchor's own change, and inspect up to 200 preceding file changes. Recent
activity uses a 90-day window ending at the anchor's committer time. Later descendants
are never considered. Renames are heuristic Git identity tracking, not perfect identity.

NUL-delimited paths avoid ambiguity from spaces/tabs in Git output. Churn is read from
the exact historical path, without the former suffix-match fallback.

| History status | Meaning |
| --- | --- |
| `complete` | No shallow boundary, file-history cap, timestamp anomaly, or lookup failure detected under the documented first-parent policy. |
| `truncated` | The repository is shallow, the file-change cap was reached, or ancestor timestamps are inconsistent. Counts describe observed changes and can be lower bounds. |
| `unavailable` | The file/history could not be resolved. Corrected historical values remain null, not zero. |

A shallow boundary is not treated as a real root/initial insertion. A genuinely new
file in complete history has zero **previous** changes and null previous-change age/
churn because no prior change exists. Binary numstat values remain null. Future-dated
ancestors are not clamped to zero days or counted as recent. The normalized
`recent_change_frequency` is recent count / 90 days only when coverage is complete;
otherwise it is null. Coverage is intentionally conservative for shallow repositories.

## API, history and export

Both `/predict` and asynchronous jobs return `scan_coverage`. Each file returns
`feature_extraction` with schema IDs, static status/method, corrected static/process
values, and history coverage/reasons. The results page shows coverage and per-file LOC,
complexity and history status. Older runs without metadata say coverage was not recorded.

SQLite adds two text columns for JSON metadata without dropping rows or altering
existing result columns. Tests cover an older schema and metadata round trips.
CSV retains old columns in their original order and appends measured LOC, complexity,
history status/reasons and full JSON evidence. Scan coverage refers to the original
scan even for a selected-row export; exported row count is listed separately.
The PDF layout is retained; its expansion belongs with later report work.

## Collection-script safeguards; later phases remain unapproved

Collection/append/enrichment adapters target `github_defect_dataset_v2.csv` and v2
backup filenames, preserving the inherited dataset. Append and enrichment reject
mixed schemas before cloning repositories. Missing history stays missing, and a
completed new-file history is not repeatedly enriched simply because prior age is null.
The inherited trainer shares unchanged transforms but refuses v2-labeled input;
its evaluation design is intentionally left for Phase 4.

The builder's weak keyword label rules still exist. No dataset-building, append,
enrichment or training command was run in Phase 2. Do not treat a future v2 extraction
preview as a defensibly labeled dataset: Phase 3 must implement and audit that protocol.

## Local verification

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements/local.lock.txt
.\.venv\Scripts\python.exe scripts/check_local_baseline.py
.\.venv\Scripts\python.exe scripts/test_local.py
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
```

Start the app with the same two-terminal commands in `LOCAL_DEVELOPMENT.md`. Inspect
the new coverage panel and measured LOC/complexity beneath each file path. Reopen a
saved run and export CSV to verify that evidence remains attached. No Groq key is
needed. See `PHASE2_VALIDATION.md` for the recorded results and skipped-platform test.
