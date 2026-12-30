# Phase 6: Groq Software Quality Review Agent

Phase 6 adds a small tool-calling agent to the existing local application. It uses
the Phase 5 model and SHAP services, not a separate prediction system. Default
**mock mode requires no key and makes no network calls**. Optional Groq support is
implemented and tested with mocked HTTP responses only; no live LLM call was made.
No new packages, paid services, deployment changes or model retraining were needed.

## Architecture

```mermaid
flowchart LR
  A[Saved versioned scan] --> B[Bound Python tools]
  B <--> C[Mock planner or opt-in Groq]
  B --> D[Actual scores, top five, numerical SHAP]
  C --> E[Validated recommendation IDs]
  D --> F[Python report builder]
  E --> F
  F --> G[SQLite, result page, text and JSON downloads]
```

Each request is bound to one server-stored `history_id`. The agent cannot supply
probabilities or select a different repository/history item. Its read-only tools are:

| Tool | Actual work |
| --- | --- |
| `run_prediction()` | Reconstruct the saved corrected feature frame, call the active saved pipeline and verify that scores match the original scan. |
| `get_top_five_files()` | Use the shared full-precision ranking and return up to five file aliases, ranks and scores. |
| `get_shap_explanations()` | Call the real fixed-reference SHAP service for those files, retaining all signed contributions, units and reconstruction checks. |

The model is replayed once before any provider request to reject stale/legacy or
incomplete evidence. Agent tool calls then use that cached result. SHAP is computed
once for at most five files. No repository is cloned again, no source is executed,
and no new training takes place. A scan with no scored files gets a local empty
report without contacting an LLM.

The normal mock transcript is three turns: request prediction, request top-five/SHAP
tools, then provide the final recommendation plan. The same loop handles Groq's
function-call messages. It is bounded to four LLM turns and six tool invocations.

## Grounding the report

The LLM selects from a small review/testing action catalog and references only
actual file IDs and supplied SHAP factor names. It cannot write factual narrative,
numbers, scores, diagnoses or arbitrary code. Pydantic rejects extra fields,
invented files/features, duplicate recommendations and unsupported actions.
All required tools must be called before a final LLM plan can be accepted.

Python inserts actual paths, exact scores, ranks, signed SHAP observations, model
identity, scope and limitations. The final order stays the actual risk order even
if the LLM returns a different order. Recommendations are future actions such as
checking control flow, reviewing recent edits, and adding boundary/regression tests.
They never claim that code was inspected or a test already passed.

Only compact numerical evidence and aliases `F1`..`F5` are sent to Groq. Source code,
repository URLs, commit messages, real paths and API keys are not put into prompts.
Keys are used only in the HTTP authorization header. Provider error bodies and raw
LLM responses are not echoed into reports. Tool names are an explicit allowlist;
there are no shell, filesystem-write, arbitrary URL or arbitrary Python tools.

An unavailable SHAP result stays unavailable. No replacement explanation is invented.
Unknown tools, wrong arguments, malformed final JSON, provider failures, quota errors
or an exhausted request budget cause a **local evidence report**, clearly marked as
fallback. Its recommendations use documented rules rather than a hidden second LLM.
There is no automatic provider switch, retry loop, upgrade or paid-tier fallback.

## Modes and persistence

| Mode | LLM behavior | Evidence |
| --- | --- | --- |
| `mock` (default) | Deterministic simulated LLM tool calls and plan; visibly labeled mock. | Actual replayed model and fresh SHAP. |
| `local` | No LLM or simulated conversation; deterministic recommendations. | Actual replayed model and fresh SHAP. |
| `groq` | Only after credentials plus explicit live configuration and a Generate action. | Same Python tools; fallback if anything fails. |
| `local_fallback` (response only) | Groq/plan unavailable; no accepted LLM advice is presented. | Actual Python evidence and local recommendations. |

One review runs at a time. Predictions and history remain separate from the LLM
connection. Reports are saved in the additive `quality_reviews` SQLite table and
can be reopened without another provider call. Deleting a prediction removes its
associated reports through the existing foreign-key policy. Existing prediction
records and model artifacts are preserved.

Legacy scans or scans from a different model digest must be scanned again before
review. The agent will not invent missing measurements or silently compare scores
from different models.

## Use locally without credentials

Restart the backend after this update. Use the existing `.venv` and React launcher:

```powershell
# Terminal 1, project root
.\.venv\Scripts\python.exe scripts/run_local.py

# Terminal 2
cd frontend
npm.cmd run dev
```

Open a new prediction or reopen a versioned scan from Prediction History. Under
**Software Quality Review Agent**, keep **Mock agent (no network)** selected and
click **Generate quality review**. Inspect real scores, numerical observations,
review priorities and testing suggestions. Copy the review, export its PDF print
view, or download JSON from technical details. Reopening the
scan shows its latest saved report and does not call an LLM.

An older browser result lacking a history ID can be reopened through Prediction
History. Sync and async prediction responses now include their saved history ID.
The agent always reads server-side evidence, never a client-submitted score list.

Optional command-line use for an existing saved history ID:

```powershell
.\.venv\Scripts\python.exe scripts/review_local.py --history-id YOUR_SAVED_ID --mode mock --output .local/review-demo.json
```

This CLI supports only mock/local modes, never Groq. It saves the report with the
scan and optionally writes a new JSON file; it refuses to overwrite that file.

## Optional Groq free-tier configuration

No key was obtained, configured or used during implementation. Keep these defaults
in the optional `backend/.env` while developing:

```dotenv
GROQ_ENABLE_LIVE=false
GROQ_API_KEY=
GROQ_MODEL=qwen/qwen3.8-27b
```

When you choose to test live Groq, use **your own Free account without paid billing**,
put your key only in the ignored backend `.env`, and explicitly set
`GROQ_ENABLE_LIVE=true`. Restart the backend, check `/quality-review/status`, select
Groq in the drawer, then click Regenerate Review. Merely loading a page or changing
the mode never invokes Groq. The first Generate quality review request defaults to mock.
The software cannot verify an account's billing plan; configuration readiness does
not prove that a model is available or that the account is on the Free plan.
Do not enable paid billing. Quota failures produce a local report.

The only remote inference endpoint is `https://api.groq.com/openai/v1/chat/completions`.
This is Groq's endpoint and protocol; no OpenAI API or SDK is used. The default model
is Qwen. The adapter limits configuration to model IDs listed in Groq's free-plan
table when checked; it never silently substitutes another model.

Groq's tool-call message format follows its official
[tool-use documentation](https://console.groq.com/docs/tool-use/overview) and
[chat API reference](https://console.groq.com/docs/api-reference).

### Free usage implications, checked 2026-12-30

Groq's published Free table lists the configured Qwen model at 10 requests/minute,
100/day, 8,000 tokens/minute and 200,000/day. Exact organization limits and model
availability may differ; check your console. A normal three-request review has a
request-only upper bound of 33 reviews/day, or 25 at the four-request cap, before
token or minute limits reduce that number. These are quota arithmetic, not promised
capacity. See [Groq rate limits](https://console.groq.com/docs/rate-limits).

Each completion is capped at 900 tokens, so four turns allow at most 3,600 completion
tokens. Each serialized request is capped at 18,000 bytes; byte size is not a token
count. Actual usage is retained only when supplied by Groq. There are no fabricated
token counts, provider timings or live success claims. Mock/local reports consume
zero Groq requests. Timeouts are ten seconds per HTTP operation, with no automatic
retry; redirects are disabled and no alternate API endpoint is configurable.

## API and implementation files

| Endpoint | Purpose |
| --- | --- |
| `GET /quality-review/status` | Configuration readiness without exposing a key or making a provider call. |
| `POST /quality-reviews` | Body: `history_id`, optional `mode` (`mock`, `local`, `groq`). |
| `GET /quality-reviews/{review_id}` | Reopen the saved report. |
| `GET /quality-reviews/latest/{history_id}` | Latest saved report or null. |

Core code is in `review_tools.py`, `review_llm.py` and `quality_review_service.py`
under `backend/services/`. API/request/config wiring reuses the existing backend.
`QualityReviewPanel.tsx` adds report controls, persistence loading and downloads to
the existing result page. API/types add the new request/response structures.
No heavy agent framework, local LLM, embedding store or new database service is used.

## Verification and remaining limits

```powershell
.\.venv\Scripts\python.exe scripts/test_local.py
.\.venv\Scripts\python.exe scripts/check_local_baseline.py
.\.venv\Scripts\python.exe -m pip check
cd frontend
npm.cmd test
npm.cmd run build
```

Sixteen new backend tests exercise actual saved models with mock LLMs or mock HTTP:
tool use, score/rank identity, provider wire format, privacy of aliases, missing
credentials, quota/timeout fallback, bounded loops, rejected invented values,
unavailable SHAP, empty scans, stale models, persistence and API responses.
Five React tests cover key-free defaults, no automatic generation, persistence,
fallback labels and errors. A race between loading an old report and generating
a new one was found and fixed so the old load cannot overwrite the new report.

Validation on 2026-12-30: the full backend suite ran 109 tests (108 passed, one
Windows symlink-permission skip). All 28 frontend tests passed; TypeScript/Vite
build and targeted ESLint checks passed. The expanded temporary-Git integration
smoke test also passed separately. Baseline hashes, locked packages and `pip check`
passed. Existing project-wide lint errors and dependency deprecation warnings from
earlier phases remain; no new targeted lint errors were introduced.

The existing temporary-Git API smoke test also generates a mock review from its
real prediction and verifies its score/SHAP. Test-runner environment settings force
live mode off and clear the inherited key. Groq's actual network/model behavior
remains untested until you configure your own free-tier credentials.

This is a constrained recommendation agent. It does not read source, prove defects,
run upstream tests or write patches. Model scores remain uncalibrated, SHAP remains
non-causal, and the pilot still has only 12 assistant-reviewed positive outcomes.
Phase 7 is now complete; see [final validation](PHASE7_VALIDATION.md) and
[demo/API setup](FINAL_DEMO_AND_API_SETUP.md). Deployment is outside project scope.
