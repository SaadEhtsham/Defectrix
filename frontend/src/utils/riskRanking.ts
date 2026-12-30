import type { PredictionResult } from "../types/prediction";

// Code-point order matches Python's exact tie policy, including non-ASCII paths.
const pathOrder = (a: string, b: string) => {
  const left = Array.from(a, (char) => char.codePointAt(0)!);
  const right = Array.from(b, (char) => char.codePointAt(0)!);
  for (let i = 0; i < Math.min(left.length, right.length); i += 1) {
    if (left[i] !== right[i]) return left[i] - right[i];
  }
  return left.length - right.length;
};

export const rankRiskResults = (rows: PredictionResult[]) => [...rows].sort((a, b) => {
  if (a.risk_rank !== undefined && b.risk_rank !== undefined) return a.risk_rank - b.risk_rank;
  return b.defect_risk_probability - a.defect_risk_probability || pathOrder(a.file_path, b.file_path);
});
