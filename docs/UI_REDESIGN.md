# Defectrix frontend

The React/Vite application uses a minimal navy navigation sidebar, readable text,
light backgrounds and blue actions. The display name is Defectrix; the project remains **GitHub Code Defect
Prediction Using Machine Learning**, based on SDP for GitHub.

## Latest refinements

- Removed the workspace selector, workspace labels, user avatars and placeholder W.
- Increased normal interface text to 14–16 px, with 12–13 px secondary labels and
  larger headings. Mobile form inputs use 16 px where appropriate.
- Replaced the marketing-style home page with a scan action, actual recent scans,
  and three short capability links. Recent results open through the existing API.
- Removed repeated slogans and helper paragraphs from results, scanning, history,
  feedback and the guide. Metric documentation and historical evaluation remain
  available in expandable sections.
- The review drawer now follows a conversation layout: a compact review summary,
  the five priority files, a message composer and suggested follow-up questions.
  The full seven-section report stays collapsed until requested. Copy, PDF,
  regenerate and JSON actions remain available.
- Follow-up questions retrieve saved scores, SHAP, recommendations and limitations.
  They use deterministic local retrieval, not a new free-form LLM conversation.
  The interface labels this as saved evidence. Unknown files and unavailable
  explanations are reported explicitly; scores are never inferred from a prompt.
- Identical recommendations are grouped once across files. Longer recommendation
  and limitation lists expand on demand. The report PDF still contains all data.
- Existing mock/local/Groq review generation remains unchanged. Follow-ups do not
  send additional requests to Groq or inspect source code.

Latest checks: 51 frontend tests across 13 files, lint and TypeScript/Vite build.
Headless Edge checked desktop (1440 px), tablet (768 px) and phone (390 px), including
saved-evidence follow-ups, close/reopen, filters with the drawer open, CSV download,
PDF rendering, missing-key behavior and page overflow. No live Groq calls were made.
Local screenshots and the browser record are in ignored `.local/defectrix-*.png`
and `.local/defectrix-browser-check.json`.

## Changes

- Home: scan action, supported languages, recent scans and short capability links.
  Recent scans come from the existing history endpoint; no sample scores are shown.
- Scan Repository: restyled form, labelled inputs, concise clone-mode descriptions
  and expandable storage details. Branch/tag/commit selection, token/cache modes,
  thresholds, backend job progress and cancellation are retained.
- Results: repository/commit/threshold/coverage context; five summary cards; risk
  distribution; scan-wide top-five priorities; language counts and average scores.
  Total scanned and total scored remain separate when files cannot be scored.
- File explorer: existing search, language/risk/threshold/score filters, sorting,
  row/group selection and CSV/PDF exports. Source files and likely test files remain
  separate. Insights expand within the table, preserving the original scan rank.
  Corrected source/process measurements, historical narratives and all numerical
  SHAP details remain accessible. CSV failures and blocked PDF windows show errors
  without clearing the selection.
- SHAP: the five largest signed contributions appear as diverging bars. Units,
  baseline, reconstruction, additivity, preprocessing/imputation and all recorded
  contributions remain available in expandable technical details. No SHAP values,
  predictions or metric calculations were changed.
- Quality assistant: an explicit request opens a non-modal right drawer. Closing
  it does not cancel the request or discard its result. Reopening a saved report
  does not create another model/provider request. The rest of the page remains
  interactive. Loading reflects the pending backend request; there are no invented
  progress percentages or simulated backend stages.
- The review has seven sections: Executive Summary, Quality Assessment, Priority
  Files, SHAP Insights, Recommended Actions, Testing Recommendations and Model
  Limitations. It supports copying the actual report, exporting a designed A4 PDF
  print view, regeneration and JSON download under technical details.
- History, How It Works/model evaluation and Feedback use the shared layout. Current
  pilot evaluation and inherited historical results remain clearly distinguished.
- Old page styles and two unused explanation components were replaced by the
  shared stylesheet and expandable numerical evidence. Existing GitHub/PAT guide
  images and selection panels remain available.

Backend services, endpoints, training, datasets, model files, score calculations,
SHAP calculations and deployment configurations were not changed for this redesign.
The frontend report type only adds optional repository/commit fields that the
existing review API already returns. There are no new dependencies, subscriptions,
external fonts or paid API integrations.

## Main files

| Area | Files under `frontend/` |
| --- | --- |
| Shell/navigation | `src/App.tsx`, `src/components/Navbar.tsx`, `src/components/Icon.tsx`, `index.html` |
| Shared styling | `src/index.css`, `src/styles/app.css` |
| Pages | `src/pages/HomePage.tsx`, `RepositoryInputPage.tsx`, `PredictionResultPage.tsx`, `PredictionHistoryPage.tsx`, `HowItWorksPage.tsx`, `FeedbackPage.tsx` |
| Results/evidence | `src/components/RiskCharts.tsx`, `TopFiveRisk.tsx`, `FeatureCoverage.tsx`, `PredictionTable.tsx`, `NumericalShap.tsx`, `MetricGuide.tsx` |
| Review drawer/PDF | `src/components/QualityReviewPanel.tsx`, `FullQualityReview.tsx`, `ReviewAnswerView.tsx`, `src/utils/reviewAnswers.ts`, `reviewReport.ts`, `src/types/prediction.ts` |
| Recent scans | `src/components/RecentScans.tsx` |
| Additional interaction coverage | `src/components/QualityReviewPanel.test.tsx`, `Navbar.test.tsx`, `RecentScans.test.tsx`, `src/utils/reviewAnswers.test.ts`, `src/pages/ResultsWorkflow.test.tsx` |

## Run locally

Use two PowerShell terminals with the existing environment; no reinstall is needed.

Terminal 1, from `D:\sem-7\ML_project\SDP-for-GitHub`:

```powershell
.\.venv\Scripts\python.exe scripts/run_local.py
```

Terminal 2:

```powershell
cd D:\sem-7\ML_project\SDP-for-GitHub\frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open <http://127.0.0.1:5173>. If a frontend server was already running, refresh the
page. See [local setup](LOCAL_DEVELOPMENT.md) for first-time installation and
optional configuration. Keep one prediction worker on an 8 GB laptop.

## Verify the UI manually

1. Open Home, Scan a Repository, Prediction History, How It Works and Feedback.
   Narrow the browser window; use the mobile menu and Escape to close it.
2. Scan a small supported public repository or reopen a saved scan from History.
   Compare scanned/scored counts, commit, threshold and coverage with the saved run.
3. Filter the file explorer, sort scores and select rows across the source/test
   groups. Confirm top-five priorities stay scan-wide. Clear filters and confirm
   selections remain. Export selected CSV rows and open the PDF report.
4. Open **View insights**. Inspect signed SHAP bars, then expand numerical evidence
   and all source/history measurements. Unknown values remain unavailable, not zero.
5. Click **Generate quality review**. This first explicit request uses the default
   mock mode with actual prediction/SHAP evidence. Close the drawer while it runs,
   filter the background table, and reopen it. Ask about a priority file or use
   **Explain top file** / **Suggest tests**. Expand **Full report** for all seven sections.
6. Copy the report using the toolbar. Choose **Export as PDF**, then **Print / Save as PDF** in the
   separate report window. Allow the popup if the browser blocks it. This produces
   a real PDF via the browser print dialog, not a renamed text file.
7. Switch the drawer to Local mode and use the regenerate icon (**Regenerate Review**) to request a
   local evidence report. Mode changes alone do not send a request. Mock/local
   operation needs no Groq key. Groq remains an optional backend configuration;
   see [API setup](FINAL_DEMO_AND_API_SETUP.md). After configuring and restarting
   the backend, select Groq in the drawer and explicitly regenerate. Keys belong
   only in the ignored `backend/.env`, never frontend code or `.env.example`.

## Verification completed

- Frontend: **37 tests across 10 files passed**; ESLint and TypeScript/Vite build
  passed. Tests include drawer lifecycle, pending requests, modes, fallback/errors,
  copy/PDF behavior, HTML escaping, filters, sorting, selection and export failures.
- Backend: **111 tests ran: 110 passed and one Windows symlink test was skipped**.
- Existing dataset provenance checks, all three saved model pipelines (1,218
  replayed predictions), and 24 numerical SHAP reconstructions passed.
- Actual loopback HTTP prediction/job/history/CSV/mock-review workflow passed.
- Headless Microsoft Edge: all five pages plus results/model evaluation checked at
  desktop (1440 px) and mobile (390 px) widths; no page-level horizontal overflow
  or browser runtime exceptions. Tables use their own horizontal scrolling.
- Browser interactions used seven files from a temporary local Git repository,
  actual saved-model predictions and actual SHAP outputs, with isolated SQLite.
  Checks covered history-to-results, top five, file insights, filters while the
  drawer stayed open, mock review, close/reopen, disabled missing-key Groq option,
  selected CSV download and rendering the seven-section review to an actual PDF.
  Fixture outputs are UI test evidence, not model-performance results.
- Full verification record: ignored `.local/redesign-verification.json`. Browser
  record/screenshots/PDF: ignored `.local/redesign-browser-check.json`,
  `.local/redesign-*.png`, `.local/redesign-quality-review.pdf`. These are local
  review artifacts and are not embedded as demonstration results in the app.

Run the existing complete verifier again when needed:

```powershell
.\.venv\Scripts\python.exe scripts/verify_local.py --output .local/redesign-verification.json
```

No live Groq request or remote GitHub collection was made during this validation.
Live credentials, external rate limits and public-repository network behavior need
the optional manual online check. The app still defaults to mock reviews even if
a Groq key is configured.
