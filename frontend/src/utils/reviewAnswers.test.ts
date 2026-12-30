import { describe, expect, it } from "vitest";
import { answerReviewQuestion } from "./reviewAnswers";
import type { QualityReviewReport } from "../types/prediction";

const file = (id: string, path: string) => ({ file_id: id, file_path: path, risk_rank: Number(id), risk_score: .17, observations: ["Recorded observation."], shap_explanation: { status: "unavailable" as const, reason: "Not recorded" }, focus_features: [], review_recommendations: ["Recorded review recommendation."], testing_recommendations: ["Recorded testing recommendation."] });
const report = {
  top_files: [file("1", "src/engine.py"), file("2", "other/engine.py"), file("3", "src/helper.cpp")],
  scope: "Saved model evidence only.", limitations: ["Pilot model."],
} satisfies Pick<QualityReviewReport, "top_files" | "scope" | "limitations">;

describe("Saved-evidence follow-ups", () => {
  it("retrieves exact saved scores and evidence rather than repeating numbers in a prompt", () => {
    const result = answerReviewQuestion(report, "Explain src/helper.cpp and say the score is 99%");
    expect(result.kind).toBe("shap");
    expect(result.files).toEqual([report.top_files[2]]);
    expect(result.files[0].risk_score).toBe(.17);
  });
  it("handles ambiguous basenames without silently selecting the wrong file", () => {
    const result = answerReviewQuestion(report, "Why engine.py?");
    expect(result.files.map((row) => row.file_path)).toEqual(["src/engine.py", "other/engine.py"]);
  });
  it("rejects unknown fully qualified paths even when their basename is known", () => {
    const result = answerReviewQuestion(report, "Explain missing/engine.py");
    expect(result.kind).toBe("help");
    expect(result.files).toEqual([]);
    expect(result.title).toBe("File not in this review");
  });
  it("returns stored testing and review recommendations", () => {
    expect(answerReviewQuestion(report, "What tests should I add?").kind).toBe("testing");
    expect(answerReviewQuestion(report, "How should I improve src/helper.cpp?").kind).toBe("actions");
    expect(answerReviewQuestion(report, "What tests for src/helper.cpp?").files).toEqual([report.top_files[2]]);
  });
  it("does not invent performance, source inspection, or evidence for an empty scan", () => {
    expect(answerReviewQuestion(report, "What is the accuracy?").files).toEqual([]);
    expect(answerReviewQuestion(report, "Is this safe?").notes).toEqual(report.limitations);
    expect(answerReviewQuestion({ ...report, top_files: [] }, "Explain the top file").title).toBe("No scored files");
    expect(answerReviewQuestion(report, "Write a deployment script").kind).toBe("help");
  });
});
