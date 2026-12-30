import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PredictionResultPage from "./PredictionResultPage";
import { exportPredictionReport } from "../services/api";
import type { PredictionResponse, PredictionResult } from "../types/prediction";

vi.mock("../services/api", () => ({
  exportPredictionReport: vi.fn(), fetchQualityReviewStatus: vi.fn().mockResolvedValue({ groq_ready: false }),
  fetchLatestQualityReview: vi.fn().mockResolvedValue({ review: null }),
  getApiErrorMessage: (_error: unknown, fallback: string) => fallback,
}));
const rows: PredictionResult[] = [
  { file_path: "src/main.py", language: "Python", risk_rank: 1, defect_risk_probability: .82, risk_level: "High", prediction_label: "Defective", recommendation: "Check branching logic.", top_contributing_metrics: "fixture only" },
  { file_path: "src/Worker.java", language: "Java", risk_rank: 2, defect_risk_probability: .64, risk_level: "Medium", prediction_label: "Defective", recommendation: "Review normal cases.", top_contributing_metrics: "fixture only" },
  { file_path: "tests/test_main.py", language: "Python", risk_rank: 3, defect_risk_probability: .31, risk_level: "Low", prediction_label: "Non-defective", recommendation: "Check boundaries.", top_contributing_metrics: "fixture only", is_potential_test_file: true },
];
const response: PredictionResponse = { history_id: "fixture", repo_url: "https://github.com/local/fixture", commit_sha: "12345678", prediction_threshold: .5, total_files_scanned: 4, results: rows, top_five: rows };
const renderResults = () => render(<MemoryRouter initialEntries={[{ pathname: "/prediction-result", state: { predictionResponse: response } }]}><PredictionResultPage /></MemoryRouter>);

describe("Results workflow", () => {
  beforeEach(() => vi.clearAllMocks());

  it("keeps the scan ranking unchanged when filters narrow the file explorer", () => {
    renderResults();
    const priorities = screen.getByRole("region", { name: "Five highest-risk files" });
    expect(within(priorities).getAllByRole("listitem")).toHaveLength(3);
    fireEvent.change(screen.getByLabelText("Search File Path"), { target: { value: "Worker" } });
    expect(screen.getAllByRole("checkbox")).toHaveLength(2);
    expect(within(priorities).getAllByRole("listitem")).toHaveLength(3);
    fireEvent.click(screen.getByRole("button", { name: "Reset filters" }));
    expect(screen.getAllByRole("checkbox")).toHaveLength(5);
    fireEvent.change(screen.getByLabelText("Language"), { target: { value: "Python" } });
    expect(screen.queryByRole("checkbox", { name: "Select src/Worker.java" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Risk Level"), { target: { value: "Low" } });
    expect(screen.getByRole("checkbox", { name: "Select tests/test_main.py" })).toBeInTheDocument();
  });

  it("toggles sorting and expands each file's evidence without losing selection", () => {
    renderResults();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select src/main.py" }));
    fireEvent.click(screen.getAllByRole("button", { name: "View insights" })[0]);
    expect(screen.getByText("Check branching logic.")).toBeInTheDocument();
    expect(screen.getByText(/SHAP was not recorded/)).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Sort risk score low to high" })[0]);
    const table = screen.getAllByRole("table")[0];
    expect(within(table).getAllByRole("row")[1]).toHaveTextContent("Worker.java");
    expect(screen.getByRole("checkbox", { name: "Select src/main.py" })).toBeChecked();
  });

  it("exports only selected rows and keeps selection after a CSV failure", async () => {
    vi.mocked(exportPredictionReport).mockRejectedValue(new Error("offline fixture"));
    renderResults();
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: "Select src/main.py" }));
    fireEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("CSV export failed");
    expect(exportPredictionReport).toHaveBeenCalledWith(expect.objectContaining({ total_files_scanned: 4, results: [rows[0]], top_five: rows }));
    expect(screen.getByRole("checkbox", { name: "Select src/main.py" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeEnabled();
  });

  it("reports a blocked PDF window and preserves the selected rows", async () => {
    const createUrl = vi.fn().mockReturnValue("blob:fixture");
    const revokeUrl = vi.fn();
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: createUrl });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, value: revokeUrl });
    const open = vi.spyOn(window, "open").mockReturnValue(null);
    renderResults();
    fireEvent.click(screen.getByRole("button", { name: "Select Shown" }));
    fireEvent.click(screen.getByRole("button", { name: "Export PDF" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Allow the PDF report window"));
    expect(revokeUrl).toHaveBeenCalledWith("blob:fixture");
    expect(screen.getByRole("checkbox", { name: "Select src/main.py" })).toBeChecked();
    open.mockRestore();
  });
});
