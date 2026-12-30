import type { PredictionResponse } from "../types/prediction";
import { rankRiskResults } from "../utils/riskRanking";
import Icon from "./Icon";

export default function TopFiveRisk({ prediction }: { prediction: PredictionResponse }) {
  const top = prediction.top_five ?? rankRiskResults(prediction.results).slice(0, 5);
  return <section className="analytics-card priority-card" aria-label="Five highest-risk files">
    <div className="card-heading"><div><h2>Highest-risk files</h2></div><span className="pill blue">Top {top.length}</span></div>
    {top.length ? <ol className="priority-list">{top.map((row, index) => {
      const parts = row.file_path.replaceAll("\\", "/").split("/");
      const name = parts.pop();
      return <li key={row.file_path}><span className={`rank-marker ${index === 0 ? "first" : ""}`}>{row.risk_rank ?? index + 1}</span><div className="priority-file"><strong title={row.file_path}>{name}</strong>{parts.length > 0 && <small title={row.file_path}>{parts.join("/")}</small>}</div><span className={`risk-pill ${(row.risk_level || "Low").toLowerCase()}`}>{row.risk_level || "Unspecified"}</span><div className="priority-score"><b>{(row.defect_risk_probability * 100).toFixed(1)}<small>%</small></b><div className="score-track"><i className={(row.risk_level || "Low").toLowerCase()} style={{ width: `${row.defect_risk_probability * 100}%` }} /></div></div></li>;
    })}</ol> : <div className="empty-state"><Icon name="file" size={25} /><p>No files could be scored. There is no top-five ranking for this scan.</p></div>}
    <div className="card-footnote"><Icon name="shield" size={14} /><span>Ranking uses the full scan.</span></div>
    {(prediction.scan_coverage?.complete === false || prediction.prediction_coverage?.complete === false) && <p className="coverage-warning">Coverage is incomplete; omitted or unscored files may have higher risk.</p>}
  </section>;
}
