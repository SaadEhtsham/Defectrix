import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import FeatureCoverage from "./FeatureCoverage";
import type { PredictionResponse } from "../types/prediction";

const prediction: PredictionResponse = {
  repo_url: "https://github.com/local/fixture",
  commit_sha: "fixture",
  total_files_scanned: 1,
  scan_coverage: {
    eligible_files: 3, scanned_files: 1, omitted_due_to_limit: 2,
    unreadable_files: 0, unsafe_paths: 0, oversized_files: 0,
    unavailable_static_files: 0, max_files: 1, complete: false,
  },
  results: [{
    file_path: "a.py", language: "Python", prediction_label: "Non-defective",
    defect_risk_probability: 0.2, risk_level: "Low", recommendation: "Review",
    top_contributing_metrics: "fixture",
    feature_extraction: {
      schema_version: "source-v2", model_schema_version: "legacy-v1",
      static_status: "ok", complexity_method: "python-ast-v2",
      static_metrics: { loc: 3 }, process_metrics: { file_change_count: null },
      history_coverage: { status: "unavailable", reasons: ["history_lookup_failed"] },
    },
  }],
};

describe("FeatureCoverage", () => {
  it("shows scan omissions and preserves unknown history meaning", () => {
    render(<FeatureCoverage prediction={prediction} />);
    expect(screen.getByText(/1 of 3 eligible source files/)).toBeInTheDocument();
    expect(screen.getByText(/2 omitted by the file limit/)).toBeInTheDocument();
    expect(screen.getByText(/Unknown history is not zero changes/)).toBeInTheDocument();
  });

  it("explains that the inherited model uses its original metric definitions", () => {
    render(<FeatureCoverage prediction={prediction} />);
    expect(screen.getByText(/Predictions and SHAP still use the inherited metric definitions/)).toBeInTheDocument();
  });

  it("does not claim complete coverage for old history without metadata", () => {
    render(<FeatureCoverage prediction={{ ...prediction, scan_coverage: undefined, results: [] }} />);
    expect(screen.getByText(/not recorded for this older run/)).toBeInTheDocument();
  });
});
