import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fetchPhase4Evaluation } from "../services/api";
import Phase4Evaluation from "./Phase4Evaluation";

vi.mock("../services/api", () => ({ fetchPhase4Evaluation: vi.fn() }));

describe("Phase4Evaluation", () => {
  beforeEach(() => vi.resetAllMocks());

  it("keeps evaluation optional when the bundle is missing", async () => {
    vi.mocked(fetchPhase4Evaluation).mockResolvedValue({ available: false, application_model_replaced: false });
    render(<Phase4Evaluation />);
    expect(await screen.findByText(/No verified Phase 4 evaluation/)).toBeInTheDocument();
  });

  it("handles an API failure without blocking the rest of the page", async () => {
    vi.mocked(fetchPhase4Evaluation).mockRejectedValue(new Error("offline fixture"));
    render(<Phase4Evaluation />);
    expect(await screen.findByText(/Existing predictions remain available/)).toBeInTheDocument();
  });

  it("shows the validation choice separately from test results and retains undefined metrics", async () => {
    const metric = { threshold: 0.5, precision: 0, recall: 0, f1: 0, average_precision: null, roc_auc: null };
    vi.mocked(fetchPhase4Evaluation).mockResolvedValue({
      available: true, selected_model: "logistic_regression", selected_model_name: "Logistic Regression",
      split_summary: { train: { rows: 24, positive: 3 }, validation: { rows: 8, positive: 1 }, test: { rows: 16, positive: 2 } },
      models: { logistic_regression: { name: "Logistic Regression", test: metric } },
      test_baselines: { constant_training_prevalence: metric },
      limitations: ["Synthetic UI fixture; no performance claim."],
    });
    render(<Phase4Evaluation />);
    expect(await screen.findByText(/Logistic Regression \(validation choice\)/)).toBeInTheDocument();
    expect(screen.getByText(/Test results at validation-selected thresholds/)).toBeInTheDocument();
    expect(screen.getAllByText("Undefined")).toHaveLength(2);
    expect(screen.getByText(/Synthetic UI fixture/)).toBeInTheDocument();
  });
});
