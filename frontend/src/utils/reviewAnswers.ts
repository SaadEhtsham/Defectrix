import type { QualityReviewReport } from "../types/prediction";

export type ReviewFile = QualityReviewReport["top_files"][number];
export interface ReviewAnswer {
  kind: "priorities" | "shap" | "testing" | "actions" | "limitations" | "help";
  title: string;
  text: string;
  files: ReviewFile[];
  notes?: string[];
}

// Follow-ups only retrieve saved evidence. They do not invoke an LLM or inspect code.
export function answerReviewQuestion(report: Pick<QualityReviewReport, "top_files" | "scope" | "limitations">, question: string): ReviewAnswer {
  const query = question.toLowerCase().replaceAll("\\", "/");
  const files = report.top_files.filter((file) => {
    const path = file.file_path.toLowerCase().replaceAll("\\", "/");
    const name = path.split("/").pop() || path;
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    return query.includes(path) || new RegExp(`(?:^|[^a-z0-9_.-])${escaped}(?:$|[^a-z0-9_.-])`).test(query);
  });
  const namedPaths = query.match(/(?:[a-z0-9_.-]+\/)*[a-z0-9_.-]+\.(?:py|java|cpp|cc|cxx|hpp|h)\b/g) || [];
  const unknown = namedPaths.filter((name) => !report.top_files.some((file) => {
    const path = file.file_path.toLowerCase().replaceAll("\\", "/");
    return name.includes("/") ? path === name : path.split("/").pop() === name;
  }));
  const base = { files: [] as ReviewFile[], kind: "help" as const };
  if (unknown.length) return { ...base, title: "File not in this review", text: `${unknown.join(", ")} is not in the saved priority-file evidence. Open its insights in the file explorer; I cannot infer its score or explanation.` };
  if (/\b(accuracy|precision|recall|performance|f1|auc)\b/.test(query)) return { ...base, title: "Model evaluation", text: "This review has no model performance metrics. Open How It Works → Model Evaluation for the recorded evaluation." };
  if (/\b(limit|limitations|reliable|calibrated|calibration|certain|safe|guarantee|prove)\b/.test(query)) return { kind: "limitations", title: "What this review can tell you", text: report.scope, files: [], notes: report.limitations };
  if (!report.top_files.length) return { ...base, title: "No scored files", text: "No files were scored in this saved review. There is no file-specific prediction or SHAP explanation to retrieve." };
  const selected = files.length ? files : report.top_files;
  if (/\b(why|explain|shap|metric|metrics|contribution|contributions|influence|influenced)\b/.test(query)) return { kind: "shap", title: "Score explanation", text: "Recorded SHAP contributions for the selected file. Positive values raise the model output; negative values lower it.", files: files.length ? files : selected.slice(0, 1) };
  if (/\b(test|tests|testing|coverage|unit|boundary|regression)\b/.test(query)) return { kind: "testing", title: "Suggested tests", text: "These are recommendations from the saved review. No tests have been run by the assistant.", files: selected };
  if (/\b(review|action|actions|recommend|recommendations|fix|improve|change|changes)\b/.test(query) && !/\b(first|priorit|priority|highest|rank)\w*/.test(query)) return { kind: "actions", title: "Review recommendations", text: "Suggested checks from this review; source code has not been inspected by the assistant.", files: selected };
  if (files.length || /\b(file|files|priority|priorities|first|highest|risk|rank|ranking|scores)\b/.test(query)) return { kind: "priorities", title: "Review priorities", text: "Ranked by saved model score. Scores are uncalibrated review hints, not confirmed defects.", files: selected };
  return { ...base, title: "Ask about this scan", text: "I can retrieve priority files, SHAP explanations, review recommendations, suggested tests, and model limitations from this saved review. Try “Explain the highest-risk file” or include a priority file name." };
}
