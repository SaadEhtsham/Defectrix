import { useEffect, useState } from "react";
import { fetchPhase4Evaluation } from "../services/api";
import type { Phase4EvaluationResponse } from "../types/prediction";

const number = (value: number | null) => value === null ? "Undefined" : value.toFixed(3);

export default function Phase4Evaluation() {
  const [report, setReport] = useState<Phase4EvaluationResponse | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    fetchPhase4Evaluation().then((result) => {
      if (active) setReport(result);
    }).catch(() => {
      if (active) setFailed(true);
    });
    return () => { active = false; };
  }, []);

  return (
    <section className="how-card">
      <h2>Model comparison</h2>
      <p>Pilot evaluation on repositories held out from training.</p>
      {failed ? <p>New evaluation could not be loaded. Existing predictions remain available.</p>
        : !report ? <p>Loading evaluation…</p>
        : !report.available ? <p>{report.error || "No verified Phase 4 evaluation is available locally."}</p>
        : <>
          <p>Selected using validation only: <strong>{report.selected_model_name}</strong>.</p>
          <div className="evidence-table-scroll">
            <table className="evidence-table">
              <caption>Test results at validation-selected thresholds</caption>
              <thead><tr>
                <th>Model</th><th>Threshold</th><th>Precision</th><th>Recall</th>
                <th>F1</th><th>Average precision</th><th>ROC-AUC</th>
              </tr></thead>
              <tbody>{Object.entries(report.models).map(([id, value]) => (
                <tr key={id} className={id === report.selected_model ? "best-row" : ""}>
                  <td>{value.name || id.replaceAll("_", " ")}{id === report.selected_model ? " (validation choice)" : ""}</td>
                  <td>{number(value.test.threshold)}</td><td>{number(value.test.precision)}</td>
                  <td>{number(value.test.recall)}</td><td>{number(value.test.f1)}</td>
                  <td>{number(value.test.average_precision)}</td><td>{number(value.test.roc_auc)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
          <details className="technical-details"><summary>Dataset and evaluation notes</summary>
            <p>Training: {report.split_summary.train.rows} rows ({report.split_summary.train.positive} positive);
              validation: {report.split_summary.validation.rows} rows ({report.split_summary.validation.positive} positive);
              test: {report.split_summary.test.rows} rows ({report.split_summary.test.positive} positive).
              Repositories are separate between these partitions.</p>
            <p>Target: a reviewed correction within 90 days. Scores remain uncalibrated.</p>
            <p>Constant-score baseline test average precision: {number(report.test_baselines.constant_training_prevalence.average_precision)}.</p>
            <ul className="how-list">{report.limitations.map((text) => <li key={text}>{text}</li>)}</ul>
          </details>
        </>}
    </section>
  );
}
