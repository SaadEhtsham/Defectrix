import { Fragment, useId, useState } from "react";
import type { PredictionResult } from "../types/prediction";
import type { ProbabilitySortDirection } from "../utils/predictionReport";
import { isPotentialTestFile } from "../utils/predictionReport";
import Icon from "./Icon";
import NumericalShap from "./NumericalShap";

interface PredictionTableProps {
  results: PredictionResult[];
  probabilitySortDirection: ProbabilitySortDirection;
  onToggleProbabilitySort: () => void;
  selectedResultKeys: Set<string>;
  getResultKey: (result: PredictionResult) => string;
  onToggleResultSelection: (resultKey: string) => void;
  onToggleAllShown: () => void;
  allShownSelected: boolean;
}

export default function PredictionTable({ results, probabilitySortDirection, onToggleProbabilitySort,
  selectedResultKeys, getResultKey, onToggleResultSelection, onToggleAllShown, allShownSelected }: PredictionTableProps) {
  const [expanded, setExpanded] = useState<string | null>(null);
  const id = useId();
  if (!results.length) return <div className="empty-state">No supported files match this view.</div>;
  return <div className="table-card"><div className="table-scroll-box"><table className="prediction-table">
    <thead><tr><th className="col-select"><input type="checkbox" aria-label="Select all shown results" checked={allShownSelected} onChange={onToggleAllShown} /></th><th className="col-no">Scan Rank</th><th>File</th><th>Language</th><th aria-sort={probabilitySortDirection === "desc" ? "descending" : "ascending"}><button className="table-sort" onClick={onToggleProbabilitySort} aria-label={`Sort risk score ${probabilitySortDirection === "desc" ? "low to high" : "high to low"}`}>Risk score<Icon name="sort" size={14} /></button></th><th>Risk level</th><th>Insights</th></tr></thead>
    <tbody>{results.map((item, index) => {
      const key = getResultKey(item);
      const detailsId = `${id}-${index}`;
      const parts = item.file_path.replaceAll("\\", "/").split("/"); const name = parts.pop();
      return <Fragment key={key}><tr className={expanded === key ? "expanded-row" : ""}>
        <td className="col-select"><input type="checkbox" aria-label={`Select ${item.file_path}`} checked={selectedResultKeys.has(key)} onChange={() => onToggleResultSelection(key)} /></td>
        <td className="col-no">{item.risk_rank ?? index + 1}</td><td className="file-cell"><span className="table-file-icon"><Icon name="file" size={17} /></span><div><strong title={item.file_path}>{name}</strong>{parts.length > 0 && <small title={item.file_path}>{parts.join("/")}</small>}{isPotentialTestFile(item) && <span className="test-label" title={item.test_file_reason}>Test file</span>}</div></td>
        <td><span className="language-tag">{item.language || "Unknown"}</span></td><td className="table-score"><strong>{(item.defect_risk_probability * 100).toFixed(2)}<small>%</small></strong><div className="score-track"><i className={item.risk_level.toLowerCase()} style={{ width: `${item.defect_risk_probability * 100}%` }} /></div></td>
        <td><span className={`risk-pill ${item.risk_level.toLowerCase()}`}><i />{item.risk_level}</span></td><td><button className="insight-button" aria-expanded={expanded === key} aria-controls={detailsId} onClick={() => setExpanded(expanded === key ? null : key)}><Icon name="chart" size={15} />{expanded === key ? "Hide details" : "View insights"}<Icon name="chevron" size={13} /></button></td>
      </tr>{expanded === key && <tr className="file-details-row" id={detailsId}><td colSpan={7}><div className="file-details"><div className="file-detail-summary"><div><span className="eyebrow">FILE EVIDENCE</span><h3>{item.file_path}</h3><p>{item.recommendation}</p></div><span className="pill neutral">{item.prediction_label === "Defective" ? "Above review threshold" : "Below review threshold"}</span></div>
        {item.feature_extraction?.schema_version && <div className="file-metrics"><div><span>Lines of code</span><strong>{item.feature_extraction.static_metrics.loc ?? "Unavailable"}</strong></div><div><span>Complexity</span><strong>{item.feature_extraction.static_metrics.cyclomatic_complexity ?? "Unavailable"}</strong></div><div><span>Prior modifications</span><strong>{item.file_change_count ?? "Unavailable"}</strong></div><div><span>History coverage</span><strong>{item.feature_extraction.history_coverage.status ?? "Unavailable"}</strong></div></div>}
        <NumericalShap explanation={item.shap_explanation} />
        {item.feature_extraction?.schema_version && <details className="technical-details"><summary>All source and history measurements</summary><div className="table-scroll-box"><table aria-label={`Source and history measurements for ${item.file_path}`}><thead><tr><th>Measurement</th><th>Recorded value</th></tr></thead><tbody>{Object.entries({ ...item.feature_extraction.static_metrics, ...item.feature_extraction.process_metrics }).map(([name, value]) => <tr key={name}><td>{name}</td><td>{value ?? "Unavailable"}</td></tr>)}</tbody></table></div><p>Complexity method: {item.feature_extraction.complexity_method}. Unknown values are not zero.</p></details>}
        <details className="technical-details"><summary>Recorded narrative and change history</summary><p>{item.readable_explanation || item.top_contributing_metrics || "No narrative was recorded for this run."}</p><div className="table-scroll-box"><table aria-label={`Change history for ${item.file_path}`}><tbody>{[
          ["Previous modifications", item.file_change_count], ["Bug-fix-related changes", item.file_bug_fix_count],
          ["Recent changes", item.recent_file_change_count], ["Days since last change", item.days_since_last_change],
          ["Last change churn", item.last_change_churn], ["Author changes", item.author_file_change_count],
        ].map(([label, value]) => <tr key={label}><th scope="row">{label}</th><td>{value ?? "Unavailable"}</td></tr>)}</tbody></table></div></details>
        {item.confidence_warning && <p className="evidence-note"><Icon name="info" size={15} />{item.confidence_warning}</p>}
      </div></td></tr>}</Fragment>;
    })}</tbody></table></div></div>;
}
