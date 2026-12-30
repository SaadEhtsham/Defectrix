# Approved local semester-project roadmap

Project: **GitHub Code Defect Prediction Using Machine Learning**.

## Constraints for every phase

- Develop and test locally on an 8 GB RAM laptop. Reuse existing functionality.
- Free/open-source libraries only; no paid APIs, subscriptions, or paid LLM providers.
- No Render, Docker, cloud hosting, production server, or deployment pipeline work.
  Existing deployment files remain unchanged and are outside this implementation.
- No invented datasets, defect probabilities, explanations, or performance metrics.
- Preserve the React/FastAPI application and current working components.
- Each later phase requires the user's explicit approval. All seven phases are authorized and implemented locally. Optional live Groq verification awaits the user's own Free-account configuration; deployment remains excluded.

| Phase | Work | Validation and expected result |
| --- | --- | --- |
| 1 - Reproducible local baseline (complete) | Lock tested dependencies, add local startup/test commands, record inherited artifacts and feature/label limitations. | Existing tests, local API/model/SHAP smoke checks, checksum verification. No retraining. |
| 2 - Unify and correct feature extraction (complete) | Shared static/history extraction, documented complexity and coverage, consistent filtering. | Known snippets and Git histories produce matching training/runtime features. |
| 3 — Defensible labels and dataset provenance (complete) | Snapshot-based examples, future observation windows, evidence-linked fixes, explicit assistant diff reviews and negative spot checks; human verification recommended. | No contradictory labels or features from after the cutoff; complete outcome windows. |
| 4 — Retrain/evaluate all three models (complete) | Logistic Regression, Random Forest, XGBoost; isolated repositories, fold-local preprocessing, validation-only selection. | Reproducible untouched-test results, saved models/splits, no claimed target performance. |
| 5 — SHAP and top five (complete) | Numeric SHAP evidence, baseline/units, stable background, deterministic ranking, UI/CSV consistency. | Additivity and consistent rankings, including fewer than five files and truncated scans. |
| 6 — Groq Software Quality Review Agent (implementation and mock validation complete) | One LLM agent using Python tools for actual predictions, SHAP, and top-five evidence. | Mocked LLM responses first; no live calls without the user's configured Groq free-tier credentials. |
| 7 — Local integration and documentation (complete) | Local end-to-end tests, semester report, usage instructions, limitations, attribution. | Scan → prediction → explanation → top five → review → export works locally; no deployment tasks. |

## Phase 6 API policy

The user configures their own Groq Free account/key only when ready for live
verification. Mock/local reports already work without credentials. No live LLM
calls were made during Phase 6. The adapter uses existing HTTPX rather than an agent
SDK. Both a key and explicit live opt-in are required; page loading never generates
a review. Missing credentials, quota failure or invalid responses yield a local
report. No paid provider, automatic retry, upgrade or paid-tier fallback is used.
Python supplies all facts; the LLM selects validated evidence-linked recommendations.
Official public model/rate information was checked on 2026-12-30; live account/model
behavior remains unverified. See [PHASE6_QUALITY_REVIEW.md](PHASE6_QUALITY_REVIEW.md).

Phase 4 artifacts and measured pilot results: [PHASE4_TRAINING.md](PHASE4_TRAINING.md). The new models are saved separately; Phase 5 now integrates the selected model into new scans.

Phase 5 behavior and verification: [PHASE5_EXPLANATIONS.md](PHASE5_EXPLANATIONS.md). Phase 6 now adds the mocked/optional Groq review agent without changing these model artifacts.

Phase 6 local use, tool architecture and optional free-tier setup: [PHASE6_QUALITY_REVIEW.md](PHASE6_QUALITY_REVIEW.md). Phase 7 is complete; see [final validation](PHASE7_VALIDATION.md) and [demo/API setup](FINAL_DEMO_AND_API_SETUP.md).

Final handoff: [SEMESTER_REPORT.md](SEMESTER_REPORT.md), [PHASE7_VALIDATION.md](PHASE7_VALIDATION.md), and [FINAL_DEMO_AND_API_SETUP.md](FINAL_DEMO_AND_API_SETUP.md). Live Groq and manual browser checks are explicitly unclaimed, optional user-run verification.
