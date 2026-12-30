import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import NumericalShap from "./NumericalShap";
import TopFiveRisk from "./TopFiveRisk";
import PredictionTable from "./PredictionTable";
import type { PredictionResponse, PredictionResult, ShapExplanation } from "../types/prediction";
import { rankRiskResults } from "../utils/riskRanking";
import { buildPdfReportHtml } from "../utils/predictionReport";

const row = (path: string, score: number): PredictionResult => ({
  file_path: path, defect_risk_probability: score, language: "Python", prediction_label: "Non-defective",
  risk_level: "Low", recommendation: "Review", top_contributing_metrics: "UI fixture only",
});
const response = (rows: PredictionResult[]): PredictionResponse => ({
  repo_url: "https://github.com/local/fixture", commit_sha: "fixture", total_files_scanned: rows.length, results: rows,
});

describe("Phase 5 evidence", () => {
  it("ranks full scores and exact path ties consistently without mutating input", () => {
    const rows = [row("a.py", 0.900001), row("z.py", 0.900002), row("b.py", 0.900001)];
    expect(rankRiskResults(rows).map((r) => r.file_path)).toEqual(["z.py", "a.py", "b.py"]);
    expect(rows[0].file_path).toBe("a.py");
    expect(rankRiskResults([row("😀.py", 0.5), row("\uE000.py", 0.5)]).map((r) => r.file_path)).toEqual(["\uE000.py", "😀.py"]);
  });

  it("shows at most five files and supports fewer files and an empty scan", () => {
    const { rerender } = render(<TopFiveRisk prediction={response(Array.from({ length: 7 }, (_, i) => row(`${i}.py`, i / 10)))} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(5);
    rerender(<TopFiveRisk prediction={response([row("only.py", 0.2)])} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    rerender(<TopFiveRisk prediction={response([])} />);
    expect(screen.getByText(/No files could be scored/)).toBeInTheDocument();
  });

  it("uses server scan-wide ranking even when the table selection is smaller", () => {
    render(<TopFiveRisk prediction={{ ...response([row("selected.py", 0.1)]), top_five: [row("scan-highest.py", 0.9)], prediction_coverage: { complete: false } }} />);
    expect(screen.getByText("scan-highest.py")).toBeInTheDocument();
    expect(screen.queryByText("selected.py")).not.toBeInTheDocument();
    expect(screen.getByText(/Coverage is incomplete/)).toBeInTheDocument();
    render(<PredictionTable results={[{ ...row("selected.py", 0.1), risk_rank: 7 }]}
      probabilitySortDirection="desc" onToggleProbabilitySort={() => {}}
      selectedResultKeys={new Set()} getResultKey={(item) => item.file_path}
      onToggleResultSelection={() => {}} onToggleAllShown={() => {}} allShownSelected={false} />);
    expect(screen.getByRole("cell", { name: "7" })).toBeInTheDocument();
  });

  it("distinguishes old missing explanations and explicit failures", () => {
    const { rerender } = render(<NumericalShap />);
    expect(screen.getByText(/not recorded for this older run/)).toBeInTheDocument();
    rerender(<NumericalShap explanation={{ status: "unavailable", reason: "Additivity failed" }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Additivity failed");
  });

  it("shows numerical units, baseline, reconstruction and missing-value treatment", () => {
    const evidence: ShapExplanation = {
      status: "ok", model_id: "fixture", method: "linear", units: "log_odds", feature_space: "fitted inputs",
      base_value: 0, explained_output: 1, reconstructed_output: 1, predicted_score: 0.731,
      reconstructed_score: 0.731, additivity_error: 0, additivity_verified: true,
      background_rows: 64, reference_partition: "train", background_sha256: "fixture", shap_version: "fixture",
      top_features: ["loc"], contributions: [{ feature: "loc", raw_value: null, transformed_value: 2, imputed: true, shap_value: 1 }],
    };
    render(<NumericalShap explanation={evidence} />);
    expect(screen.getByText(/Apply sigmoid/)).toBeInTheDocument();
    expect(screen.getByText("Missing (imputed)")).toBeInTheDocument();
    expect(screen.getByText(/Baseline/)).toBeInTheDocument();
    expect(screen.getByText(/absolute error/)).toBeInTheDocument();
  });

  it("keeps the original scan top five in selected PDF reports and escapes paths", () => {
    const high = row("<script>highest.py", 0.9);
    const selected = row("selected.py", 0.1);
    const html = buildPdfReportHtml({ ...response([high, selected]), top_five: [high, selected] }, [selected]);
    expect(html).toContain("Scan-wide top five");
    expect(html).toContain("&lt;script&gt;highest.py");
    expect(html).not.toContain("<script>highest.py");
  });
});
