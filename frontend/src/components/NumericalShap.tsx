import type { ShapExplanation } from "../types/prediction";

const value = (number: number) => number.toPrecision(7);

export default function NumericalShap({ explanation }: { explanation?: ShapExplanation }) {
  if (!explanation) return <small>Numerical SHAP was not recorded for this older run.</small>;
  if (explanation.status !== "ok") return <p role="status">SHAP unavailable: {explanation.reason}</p>;
  const unit = explanation.units === "log_odds" ? "log-odds" : "probability units";
  const factors = [...explanation.contributions].sort((a, b) => Math.abs(b.shap_value) - Math.abs(a.shap_value));
  const visibleFactors = factors.slice(0, 5);
  const scale = Math.max(...visibleFactors.map((item) => Math.abs(item.shap_value)), Number.EPSILON);
  return <div className="shap-evidence">
    <div className="shap-heading"><h4>What influenced this score?</h4><span>SHAP · {unit}</span></div>
    <p className="shap-caption">Contributions relative to the model baseline.</p>
    <div className="shap-chart" aria-label="Top SHAP contributions">{visibleFactors.map((item) => <div className="shap-factor" key={item.feature}>
      <span title={item.feature}>{item.feature.replaceAll("_", " ")}</span>
      <div className="shap-axis"><i className={item.shap_value >= 0 ? "shap-positive" : "shap-negative"} style={{ width: `${Math.abs(item.shap_value) / scale * 50}%`, left: item.shap_value >= 0 ? "50%" : `${50 - Math.abs(item.shap_value) / scale * 50}%` }} /></div>
      <strong>{item.shap_value > 0 ? "+" : ""}{item.shap_value.toPrecision(3)}</strong>
    </div>)}</div>
    <div className="shap-legend"><span><i className="negative-dot" />Lowers model output</span><span><i className="positive-dot" />Raises model output</span></div>
    <details className="technical-details">
    <summary>Numerical SHAP evidence ({unit})</summary>
    <p>Fixed reference: {explanation.background_rows} training files. These contributions explain the fitted model, not a proven cause of defects.</p>
    <p>Baseline {value(explanation.base_value)} + all contributions = {value(explanation.reconstructed_output)} {unit}.</p>
    {explanation.units === "log_odds" && <p>Apply sigmoid to that total to obtain the model risk score.</p>}
    <p>Reconstructed score: {value(explanation.reconstructed_score)}. Model score: {value(explanation.predicted_score)}.</p>
    <p>Additivity {explanation.additivity_verified ? "verified" : "failed"}; absolute error {explanation.additivity_error.toExponential(2)}.</p>
    <p>Contributions use {explanation.feature_space}. Missing raw values are imputed using the saved training preprocessing.</p>
    <div className="table-scroll-box"><table aria-label="SHAP contributions"><thead><tr>
      <th>Feature</th><th>Raw value</th><th>Fitted input</th><th>Contribution ({unit})</th>
    </tr></thead><tbody>{factors.map((item) => <tr key={item.feature}>
      <td>{item.feature}</td><td>{item.imputed ? "Missing (imputed)" : item.raw_value}</td>
      <td>{value(item.transformed_value)}</td><td>{item.shap_value > 0 ? "+" : ""}{value(item.shap_value)}</td>
    </tr>)}</tbody></table></div>
  </details></div>;
}
