# Final local demo and API-key timing

## When do I need to enter an API key?

**Only when you choose to demonstrate the real Groq LLM.** Complete the normal local
demo first using Mock agent or Local evidence report. Predictions, SHAP, ranking,
model comparison, history, CSV/PDF and mock/local review reports require no Groq key.
Final automated verification also needs no key and forces live calls off.

| Input/credential | Where it belongs | Needed for this demo? |
| --- | --- | --- |
| Public GitHub repository URL | Repository input page | Yes for a normal online repository scan. |
| GitHub personal access token | Optional GitHub authentication controls | Optional; separate from Groq and unrelated to local ML inference. |
| Groq Free-account key | Ignored `backend/.env`, only when ready for live LLM verification | Optional. Never enter it in a GitHub-token field, frontend file, source control or chat. |

## Start the application

Use the existing environment. From `D:\sem-7\ML_project\SDP-for-GitHub`, run in
terminal 1:

```powershell
.\.venv\Scripts\python.exe scripts/run_local.py
```

In terminal 2:

```powershell
cd D:\sem-7\ML_project\SDP-for-GitHub\frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open `http://127.0.0.1:5173`. API docs are at `http://127.0.0.1:8000/docs`.
`/health` identifies the active Logistic Regression pipeline. Keep the backend
database URL blank for SQLite. If dependencies are not installed, follow
[LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md); no new packages were added in Phase 7.

## Demonstration sequence without Groq

1. Open Repository Input. Enter a small public Python/Java/C++ repository, for
   example Requests. Use Local Cache Mode, select a branch and commit, and leave
   **Model default** selected. A normal GitHub scan needs internet. An optional
   GitHub token may help if metadata requests are rate-limited; it is not a Groq key.
2. Start prediction and observe async job progress. After completion, point out
   the model/run identity and uncalibrated-score notice. The default threshold is
   0.99, selected during the recorded validation experiment.
3. Show source/history coverage. A file cap or unusable measurements must be visible;
   do not describe the ranked list as a guaranteed whole-repository assessment.
4. Show up to five highest-scored files. They need not all have high scores or be
   above the classification threshold. Top-five priority is relative ordering.
5. Expand numerical SHAP for one file. Identify signed contributions, baseline and
   units. For LR, sigmoid of the reconstructed log-odds gives the model score.
   Show the verified numerical check and the distinction between raw/imputed inputs.
6. Filter/select rows and export CSV. Original scan ranks, top-five flags and full
   SHAP evidence remain. The PDF/print report includes selected rows plus the clearly
   labeled scan-wide top five; save it through the browser's print-to-PDF feature.
7. Open **Software Quality Review Agent**, leave **Mock agent (no network)** selected
   and click Generate. Clearly state that the LLM decisions are simulated while
   predictions and SHAP are real. Show review/testing suggestions and scope limits.
8. Copy the review, export its PDF print view, or download JSON from technical details. Open Prediction History and reopen the scan. Confirm
   that rankings, SHAP and the saved review remain without a new provider call.
9. Open How It Works > Model Evaluation. Compare all three actual pilot results.
   Explain why LR is selected on validation even though RF has higher test AP.
10. End with limitations: 12 assistant-reviewed positive outcomes, three test
    positives, strong language/domain shift, weak outcome labels and no calibration.
    Do not claim that the project proves any particular file defective.

The two manual threshold presets are labeled by their actual cutoffs, 0.35 and
0.65. Both are below the current 0.99 model default; the higher manual preset can
still flag more files than the model default. Scores and ranking do not change
when only the classification threshold changes.

## Optional: enter your Groq key after the local demo works

You may do this **now, after the completed local work, when you want real LLM
recommendations**. It is not a prerequisite for using the ML application.

1. Obtain your own key from your Groq Free account. Keep paid billing disabled.
   The application cannot determine an account's billing tier, and model/limit
   availability may change. The [Phase 6 guide](PHASE6_QUALITY_REVIEW.md) records
   the checked official API contract and quota implications.
2. Create `backend/.env` from the example only if it does not exist. Do not
   overwrite an existing `.env` with other settings. Edit these backend-only values:

   ```dotenv
   GROQ_ENABLE_LIVE=true
   GROQ_API_KEY=your_own_free_tier_key
   GROQ_MODEL=qwen/qwen3.8-27b
   ```

3. Stop and restart the backend. Settings are loaded at startup; an existing shell
   environment variable takes precedence over `.env`. No frontend key is needed.
4. Visit `http://127.0.0.1:8000/quality-review/status`. `groq_ready: true` means the
   local configuration is present, **not** that the key/model was tested remotely.
5. Refresh or reopen the saved scan. Choose **Groq free tier**, then click Generate
   once. Page loading alone never invokes Groq. The request sends aliases and compact
   evidence, not repository source or real paths.
6. A successful live report has `mode: groq` and a positive live-request count.
   Compare its paths, ranks and scores with the saved scan. They must remain grounded
   in the Python tools. Keep the scope/uncalibrated-score notices visible.
7. If the result says `local_fallback`, it is a local report, not proof of live
   success. Missing/invalid credentials, quota exhaustion, provider errors or an
   invalid LLM plan all fall back locally without retries or paid-provider switching.
8. Set `GROQ_ENABLE_LIVE=false` again when you want a strictly offline agent demo.

No real Groq account/key was used during implementation or final automated checks.
Live verification remains an optional user-run check. Do not paste your key into chat.

## Repeat all automated checks

From the project root, with normal app servers stopped if you want to reduce RAM use:

```powershell
.\.venv\Scripts\python.exe scripts/verify_local.py
```

This runs checks sequentially, installs nothing, preserves the recorded models/data,
uses temporary Git/SQLite for workflows, and clears live Groq credentials in child
processes. It records outcomes in `.local/phase7-verification.json`. Stop on any
failure and inspect the named check rather than regenerating protected manifests.

The HTTP smoke starts its own loopback servers on temporary ports, exercises the
actual API and serves built React assets, then stops its own processes. It does
not close your other servers, execute a remote repository or test browser rendering.

## Viva questions and honest answers

| Question | Answer |
| --- | --- |
| Does a score prove a bug? | No. It is an uncalibrated model score for a future reviewed correction proxy. |
| Why not report high accuracy as success? | Always predicting negative gets 98.3051% test accuracy and finds none of the three positive outcomes. |
| Why LR when RF has better test AP? | Model selection used validation only; changing the winner using test results would contaminate evaluation. |
| Are labels human-verified? | No. Reviews are recorded as assistant source reviews, with evidence and uncertainty retained. |
| Does SHAP explain causes? | No. It decomposes this model's output relative to a training reference. |
| What does the agent actually do? | It calls the model and SHAP tools, retrieves the top five, and selects validated review/testing suggestions. Python writes factual content. |
| Are mock predictions fake? | No. Only LLM decisions are mocked; model scores and SHAP remain actual. |
| Is the Groq key needed to predict files? | No. Only an explicitly requested live LLM review needs it. |
| Is deployment complete? | Deployment is intentionally outside the approved project scope. |
