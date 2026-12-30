import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import QualityReviewPanel from "./QualityReviewPanel";
import { createQualityReview, fetchLatestQualityReview, fetchQualityReviewStatus, getApiErrorMessage } from "../services/api";
import type { QualityReviewReport } from "../types/prediction";
import { buildReviewPdfHtml } from "../utils/reviewReport";

vi.mock("../services/api", () => ({ createQualityReview: vi.fn(), fetchLatestQualityReview: vi.fn(), fetchQualityReviewStatus: vi.fn(), getApiErrorMessage: vi.fn() }));

const report: QualityReviewReport = {
  review_id: "fixture-review", history_id: "fixture-history", created_at: "2026-12-30T00:00:00Z",
  requested_mode: "mock", mode: "mock", fallback_reason: null,
  summary: "UI fixture only; not performance evidence.", scope: "No source inspection or tests executed.", evidence_source: "fixture",
  model_metadata: { model_id: "logistic_regression", model_name: "Logistic Regression", feature_schema: "source-v2", run_id: "fixture", model_sha256: "fixture", score_kind: "uncalibrated", target: "fixture", default_threshold: 0.99, limitations: [] },
  scan_coverage: {}, prediction_coverage: {}, tool_trace: ["run_prediction", "get_top_five_files", "get_shap_explanations"],
  top_files: [{ file_id: "F1", file_path: "src/fixture.py", risk_rank: 1, risk_score: 0.2, observations: ["Actual model evidence appears here."],
    shap_explanation: { status: "unavailable", reason: "fixture" }, focus_features: [], review_recommendations: ["Review source logic."], testing_recommendations: ["Consider boundary tests."] }],
  llm: { provider: "mock", model: null, live_requests_attempted: 0, mock_turns: 3 }, limitations: ["Uncalibrated scores."], report_text: "Software quality review fixture.",
};
const launch = () => fireEvent.click(screen.getByRole("button", { name: "Generate quality review" }));
const openSaved = async () => {
  vi.mocked(fetchLatestQualityReview).mockResolvedValue({ review: report });
  render(<QualityReviewPanel historyId="fixture-history" />);
  fireEvent.click(await screen.findByRole("button", { name: "Open quality review" }));
};

describe("QualityReviewPanel", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(getApiErrorMessage).mockImplementation((_error, fallback) => fallback);
    vi.mocked(fetchQualityReviewStatus).mockResolvedValue({ default_mode: "mock", groq_ready: false, groq_model: "fixture", max_llm_requests: 4, live_enabled: false, free_account_required: true });
    vi.mocked(fetchLatestQualityReview).mockResolvedValue({ review: null });
    vi.mocked(createQualityReview).mockResolvedValue(report);
  });

  it("keeps unsaved results usable without generating a review", () => {
    render(<QualityReviewPanel />);
    expect(screen.getByText(/Open this scan from Prediction History/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate quality review" })).toBeDisabled();
    expect(createQualityReview).not.toHaveBeenCalled();
    expect(fetchQualityReviewStatus).not.toHaveBeenCalled();
  });

  it("opens a non-modal drawer on explicit request and labels the mock evidence", async () => {
    render(<QualityReviewPanel historyId="fixture-history" />);
    await waitFor(() => expect(fetchLatestQualityReview).toHaveBeenCalledWith("fixture-history"));
    expect(createQualityReview).not.toHaveBeenCalled();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    launch();
    expect(await screen.findByRole("article", { name: "Review summary" })).toHaveTextContent(report.summary);
    expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal", "false");
    expect(screen.getByRole("option", { name: "Groq free tier" })).toBeDisabled();
    expect(createQualityReview).toHaveBeenCalledWith("fixture-history", "mock");
    expect(screen.getByText("Mock review")).toHaveAttribute("title", expect.stringContaining("LLM responses are simulated"));
    expect(screen.getByText("Full report").closest("details")).not.toHaveAttribute("open");
    fireEvent.click(screen.getByText("Full report"));
    for (const name of ["Executive Summary", "Quality Assessment", "Priority Files", "SHAP Insights", "Recommended Actions", "Testing Recommendations", "Model Limitations"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
  });

  it("closes and reopens a saved report without another provider request", async () => {
    await openSaved();
    expect(screen.getByRole("article", { name: "Review summary" })).toHaveTextContent(report.summary);
    fireEvent.click(screen.getByRole("button", { name: "Close assistant" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open quality review" })).toHaveFocus();
    fireEvent.click(screen.getByRole("button", { name: "Open quality review" }));
    expect(screen.getByRole("article", { name: "Review summary" })).toHaveTextContent(report.summary);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(createQualityReview).not.toHaveBeenCalled();
  });

  it("can close during a pending request, reopen it, and receive the response", async () => {
    let resolve!: (value: QualityReviewReport) => void;
    vi.mocked(createQualityReview).mockReturnValue(new Promise((done) => { resolve = done; }));
    render(<QualityReviewPanel historyId="fixture-history" />);
    launch();
    expect(screen.getByRole("status")).toHaveTextContent("Review request in progress");
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close assistant" }));
    fireEvent.click(screen.getByRole("button", { name: "View review in progress" }));
    await act(async () => resolve(report));
    expect(screen.getByRole("article", { name: "Review summary" })).toHaveTextContent(report.summary);
    expect(createQualityReview).toHaveBeenCalledTimes(1);
  });

  it("passes local and ready Groq modes only on explicit regeneration", async () => {
    vi.mocked(fetchQualityReviewStatus).mockResolvedValue({ default_mode: "mock", groq_ready: true, groq_model: "fixture", max_llm_requests: 4, live_enabled: true, free_account_required: true });
    await openSaved();
    fireEvent.change(screen.getByRole("combobox", { name: "Review mode" }), { target: { value: "local" } });
    expect(createQualityReview).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Regenerate Review" }));
    await waitFor(() => expect(createQualityReview).toHaveBeenCalledWith("fixture-history", "local"));
    await waitFor(() => expect(screen.getByRole("button", { name: "Regenerate Review" })).toBeEnabled());
    fireEvent.change(screen.getByRole("combobox", { name: "Review mode" }), { target: { value: "groq" } });
    fireEvent.click(screen.getByRole("button", { name: "Regenerate Review" }));
    await waitFor(() => expect(createQualityReview).toHaveBeenLastCalledWith("fixture-history", "groq"));
  });

  it("labels local fallback and preserves a report when regeneration fails", async () => {
    vi.mocked(createQualityReview).mockResolvedValue({ ...report, mode: "local_fallback", fallback_reason: "missing_key" });
    render(<QualityReviewPanel historyId="fixture-history" />);
    launch();
    expect(await screen.findByText(/this is a local evidence report/)).toBeInTheDocument();
    vi.mocked(createQualityReview).mockRejectedValue(new Error("fixture"));
    fireEvent.click(screen.getByRole("button", { name: "Regenerate Review" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Predictions remain available");
    expect(screen.getByRole("article", { name: "Review summary" })).toHaveTextContent(report.summary);
    expect(screen.getByRole("button", { name: "Regenerate Review" })).toBeEnabled();
  });

  it("copies the report and opens a designed PDF print view without a text download", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    const write = vi.fn();
    const preview = { opener: {}, document: { open: vi.fn(), write, close: vi.fn() }, focus: vi.fn() };
    const open = vi.spyOn(window, "open").mockReturnValue(preview as unknown as Window);
    await openSaved();
    fireEvent.click(screen.getByRole("button", { name: "Copy Review" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(report.report_text));
    fireEvent.click(screen.getByRole("button", { name: "Export as PDF" }));
    expect(write).toHaveBeenCalledWith(buildReviewPdfHtml(report));
    expect(preview.opener).toBeNull();
    expect(within(screen.getByRole("dialog")).queryByText(/Download.*TXT/)).not.toBeInTheDocument();
    open.mockReturnValue(null);
    fireEvent.click(screen.getByRole("button", { name: "Export as PDF" }));
    expect(screen.getByText(/Allow the report window/)).toHaveAttribute("role", "status");
    open.mockRestore();
  });

  it("escapes report content in the printable HTML", () => {
    const html = buildReviewPdfHtml({ ...report, summary: '<script>alert("fixture")</script>' });
    expect(html).toContain("&lt;script&gt;");
    expect(html).not.toContain("<script>");
    expect(html).toContain("@page{size:A4");
    expect(html).toContain("Print / Save as PDF");
  });

  it("answers follow-up questions from the saved review without another LLM request", async () => {
    await openSaved();
    fireEvent.change(screen.getByRole("textbox", { name: "Ask about this scan" }), { target: { value: "What tests should I add?" } });
    fireEvent.click(screen.getByRole("button", { name: "Send question" }));
    const answer = screen.getByRole("article", { name: "Assistant answer" });
    expect(answer).toHaveTextContent("Consider boundary tests.");
    expect(answer).toHaveTextContent("No tests have been run");
    expect(screen.getByText("What tests should I add?")).toBeInTheDocument();
    expect(createQualityReview).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Close assistant" }));
    fireEvent.click(screen.getByRole("button", { name: "Open quality review" }));
    expect(screen.getByRole("article", { name: "Assistant answer" })).toHaveTextContent("Consider boundary tests.");
  });

  it("sends with Enter, ignores blank input, and does not invent unknown-file evidence", async () => {
    await openSaved();
    const input = screen.getByRole("textbox", { name: "Ask about this scan" });
    expect(screen.getByRole("button", { name: "Send question" })).toBeDisabled();
    fireEvent.change(input, { target: { value: "Why is missing.py risky?" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(screen.getByRole("article", { name: "Assistant answer" })).toHaveTextContent("File not in this review");
    expect(input).toHaveValue("");
    expect(createQualityReview).not.toHaveBeenCalled();
  });

  it("groups repeated recommendations instead of repeating the same paragraph for every file", async () => {
    vi.mocked(fetchLatestQualityReview).mockResolvedValue({ review: { ...report, top_files: [report.top_files[0], { ...report.top_files[0], file_id: "F2", file_path: "src/other.py", risk_rank: 2 }] } });
    render(<QualityReviewPanel historyId="fixture-history" />);
    fireEvent.click(await screen.findByRole("button", { name: "Open quality review" }));
    fireEvent.click(screen.getByRole("button", { name: "Suggest tests" }));
    const answer = screen.getByRole("article", { name: "Assistant answer" });
    expect(within(answer).getAllByText("Consider boundary tests.")).toHaveLength(1);
    expect(answer).toHaveTextContent("Applies to all 2 priority files.");
  });

  it("retrieves the selected file's recorded SHAP status through its explain action", async () => {
    await openSaved();
    fireEvent.click(screen.getByRole("button", { name: "Explain src/fixture.py" }));
    const answer = screen.getByRole("article", { name: "Assistant answer" });
    expect(answer).toHaveTextContent("Score explanation");
    expect(within(answer).getByRole("status")).toHaveTextContent("SHAP unavailable: fixture");
    expect(createQualityReview).not.toHaveBeenCalled();
  });
});
