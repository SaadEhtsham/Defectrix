import type { PredictionResponse, PredictionResult } from "../types/prediction";
import { rankRiskResults } from "./riskRanking";

export type ProbabilitySortDirection = "desc" | "asc";
export type RiskFilter = "All" | "High" | "Medium" | "Low";
export type PredictionFilter = "All" | "Defective" | "Non-defective";

export interface PredictionResultFilters {
  fileSearch: string;
  languageFilter: string;
  riskFilter: RiskFilter;
  predictionFilter: PredictionFilter;
  minProbability: string;
  maxProbability: string;
}

export const formatPercent = (value: number) => `${(value * 100).toFixed(1)}%`;

export const getResultKey = (result: PredictionResult) =>
  [
    result.file_path,
    result.language,
    result.prediction_label,
    result.defect_risk_probability,
  ].join("|");

export const isPotentialTestFile = (result: PredictionResult) =>
  result.is_potential_test_file === true ||
  result.is_potential_test_file === 1 ||
  result.is_potential_test_file === "true" ||
  result.is_potential_test_file === "1";

const escapeHtml = (value: unknown) =>
  String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");

const formatSvgNumber = (value: number) => Number(value.toFixed(3));

export const getTopLevelFolder = (filePath: string) => {
  const normalizedPath = filePath.replaceAll("\\", "/");
  const pathParts = normalizedPath.split("/").filter(Boolean);

  if (pathParts.length <= 1) {
    return "Repository root";
  }

  return pathParts[0];
};

const buildReportStats = (results: PredictionResult[]) => {
  const languageStats = new Map<string, { count: number; probabilitySum: number }>();

  const summary = results.reduce(
    (stats, result) => {
      const probability = result.defect_risk_probability;
      const language = result.language || "Unknown";

      if (result.risk_level === "High") {
        stats.highRiskCount += 1;
      } else if (result.risk_level === "Medium") {
        stats.mediumRiskCount += 1;
      } else {
        stats.lowRiskCount += 1;
      }

      if (result.prediction_label === "Defective") {
        stats.defectiveCount += 1;
      }

      stats.probabilitySum += probability;

      if (!stats.highestRiskFile || probability > stats.highestRiskFile.defect_risk_probability) {
        stats.highestRiskFile = result;
      }

      const languageItem = languageStats.get(language) || {
        count: 0,
        probabilitySum: 0,
      };
      languageItem.count += 1;
      languageItem.probabilitySum += probability;
      languageStats.set(language, languageItem);

      return stats;
    },
    {
      highRiskCount: 0,
      mediumRiskCount: 0,
      lowRiskCount: 0,
      defectiveCount: 0,
      probabilitySum: 0,
      highestRiskFile: null as PredictionResult | null,
    }
  );

  return {
    ...summary,
    totalFiles: results.length,
    averageProbability: results.length ? summary.probabilitySum / results.length : 0,
    languageBreakdown: Array.from(languageStats.entries())
      .map(([language, item]) => ({
        language,
        count: item.count,
        averageProbability: item.probabilitySum / item.count,
      }))
      .sort((a, b) => b.count - a.count),
  };
};

export const filterPredictionResults = (
  results: PredictionResult[],
  filters: PredictionResultFilters
) => {
  const normalizedSearch = filters.fileSearch.trim().toLowerCase();
  const parsedMinProbability =
    filters.minProbability.trim() === ""
      ? null
      : Number(filters.minProbability) / 100;
  const parsedMaxProbability =
    filters.maxProbability.trim() === ""
      ? null
      : Number(filters.maxProbability) / 100;

  return results.filter((result) => {
    const matchesSearch =
      !normalizedSearch ||
      result.file_path.toLowerCase().includes(normalizedSearch);
    const matchesLanguage =
      filters.languageFilter === "All" ||
      result.language === filters.languageFilter;
    const matchesRisk =
      filters.riskFilter === "All" ||
      result.risk_level === filters.riskFilter;
    const matchesPrediction =
      filters.predictionFilter === "All" ||
      result.prediction_label === filters.predictionFilter;
    const matchesMinProbability =
      parsedMinProbability === null ||
      result.defect_risk_probability >= parsedMinProbability;
    const matchesMaxProbability =
      parsedMaxProbability === null ||
      result.defect_risk_probability <= parsedMaxProbability;

    return (
      matchesSearch &&
      matchesLanguage &&
      matchesRisk &&
      matchesPrediction &&
      matchesMinProbability &&
      matchesMaxProbability
    );
  });
};

export const buildPdfReportHtml = (
  predictionResponse: PredictionResponse,
  results: PredictionResult[]
) => {
  const stats = buildReportStats(results);
  const highPercent = stats.totalFiles ? (stats.highRiskCount / stats.totalFiles) * 100 : 0;
  const mediumPercent = stats.totalFiles ? (stats.mediumRiskCount / stats.totalFiles) * 100 : 0;
  const lowPercent = stats.totalFiles ? (stats.lowRiskCount / stats.totalFiles) * 100 : 0;
  const donutCircumference = 339.292;
  const highArc = (highPercent / 100) * donutCircumference;
  const mediumArc = (mediumPercent / 100) * donutCircumference;
  const lowArc = (lowPercent / 100) * donutCircumference;
  const donutSvg = `
    <svg class="donut-svg" viewBox="0 0 150 150" aria-label="Risk distribution">
      <circle class="donut-track" cx="75" cy="75" r="54"></circle>
      <circle class="donut-segment low" cx="75" cy="75" r="54"
        stroke-dasharray="${lowArc} ${donutCircumference - lowArc}"
        stroke-dashoffset="-${highArc + mediumArc}"></circle>
      <circle class="donut-segment medium" cx="75" cy="75" r="54"
        stroke-dasharray="${mediumArc} ${donutCircumference - mediumArc}"
        stroke-dashoffset="-${highArc}"></circle>
      <circle class="donut-segment high" cx="75" cy="75" r="54"
        stroke-dasharray="${highArc} ${donutCircumference - highArc}"
        stroke-dashoffset="0"></circle>
      <text x="75" y="71" text-anchor="middle" class="donut-value">${formatPercent(stats.averageProbability)}</text>
      <text x="75" y="91" text-anchor="middle" class="donut-label">Avg risk</text>
    </svg>
  `;
  const threshold =
    predictionResponse.prediction_threshold !== null &&
    predictionResponse.prediction_threshold !== undefined
      ? formatPercent(predictionResponse.prediction_threshold)
      : "Model default";

  const languageCards = stats.languageBreakdown
    .map((item) => {
      const countHeight = Math.max(
        12,
        (item.count / Math.max(stats.totalFiles, 1)) * 82
      );
      const riskHeight = Math.max(12, item.averageProbability * 82);

      return `
        <div class="language-card">
          <strong>${escapeHtml(item.language)}</strong>
          <span>${item.count} files</span>
          <svg class="mini-bars" viewBox="0 0 78 92" aria-label="Language risk">
            <line x1="8" y1="88" x2="70" y2="88"></line>
            <rect class="count-bar" x="22" y="${88 - countHeight}" width="16" height="${countHeight}" rx="5"></rect>
            <rect class="risk-bar" x="42" y="${88 - riskHeight}" width="16" height="${riskHeight}" rx="5"></rect>
          </svg>
          <small>${formatPercent(item.averageProbability)} avg risk</small>
        </div>
      `;
    })
    .join("");
  const maxLanguageCount = Math.max(
    ...stats.languageBreakdown.map((item) => item.count),
    1
  );
  const languageChartWidth = 760;
  const languageChartHeight = 260;
  const languagePlotTop = 24;
  const languagePlotBottom = 204;
  const languagePlotHeight = languagePlotBottom - languagePlotTop;
  const languageItems = stats.languageBreakdown.slice(0, 8);
  const languageSlotWidth = languageItems.length
    ? languageChartWidth / languageItems.length
    : languageChartWidth;
  const languageChartBars = languageItems
    .map((item, index) => {
      const countHeight = Math.max(
        8,
        (item.count / maxLanguageCount) * languagePlotHeight
      );
      const riskHeight = Math.max(8, item.averageProbability * languagePlotHeight);
      const groupX = index * languageSlotWidth + languageSlotWidth / 2 - 26;
      const label = escapeHtml(item.language);

      return `
        <g>
          <rect x="${formatSvgNumber(groupX)}" y="${formatSvgNumber(
            languagePlotBottom - countHeight
          )}" width="20" height="${formatSvgNumber(countHeight)}" rx="5" fill="#2563eb"></rect>
          <rect x="${formatSvgNumber(groupX + 28)}" y="${formatSvgNumber(
            languagePlotBottom - riskHeight
          )}" width="20" height="${formatSvgNumber(riskHeight)}" rx="5" fill="#dc2626"></rect>
          <text x="${formatSvgNumber(
            index * languageSlotWidth + languageSlotWidth / 2
          )}" y="230" text-anchor="middle" class="chart-label">${label}</text>
          <text x="${formatSvgNumber(
            index * languageSlotWidth + languageSlotWidth / 2
          )}" y="248" text-anchor="middle" class="chart-sub-label">${item.count} files | ${formatPercent(
        item.averageProbability
      )}</text>
        </g>
      `;
    })
    .join("");
  const languageChartSvg = `
    <svg class="report-chart language-report-chart" viewBox="0 0 ${languageChartWidth} ${languageChartHeight}" role="img" aria-label="Language risk overview">
      <line x1="24" y1="${languagePlotBottom}" x2="${languageChartWidth - 24}" y2="${languagePlotBottom}" stroke="#cbd5e1" stroke-width="1"></line>
      ${languageChartBars}
    </svg>
  `;
  const topRiskResults = predictionResponse.top_five ?? rankRiskResults(predictionResponse.results).slice(0, 5);
  const topRiskRows = topRiskResults
    .map((result) => {
      const probability = formatSvgNumber(
        Math.max(0.03, result.defect_risk_probability) * 100
      );
      const riskClass = escapeHtml(result.risk_level.toLowerCase());

      return `
        <div class="top-risk-row">
          <div>
            <strong>${escapeHtml(result.file_path)}</strong>
            <span>${escapeHtml(result.language || "Unknown")} | ${escapeHtml(result.prediction_label)}</span>
          </div>
          <div class="top-risk-track">
            <span class="${riskClass}" style="width: ${probability}%"></span>
          </div>
          <b>${formatPercent(result.defect_risk_probability)}</b>
        </div>
      `;
    })
    .join("");

  const resultRows = results
    .map(
      (result, index) => `
        <tr>
          <td>${result.risk_rank ?? index + 1}</td>
          <td class="file-path">${escapeHtml(result.file_path)}</td>
          <td>${isPotentialTestFile(result) ? "Potential test file" : "Normal code"}</td>
          <td>${escapeHtml(result.language || "Unknown")}</td>
          <td>${escapeHtml(result.prediction_label)}</td>
          <td>${formatPercent(result.defect_risk_probability)}</td>
          <td><span class="risk-badge ${escapeHtml(result.risk_level.toLowerCase())}">${escapeHtml(result.risk_level)}</span></td>
          <td>${escapeHtml(result.recommendation)}</td>
        </tr>
        <tr class="explanation-row">
          <td></td>
          <td colspan="7">
            ${escapeHtml(result.readable_explanation || result.top_contributing_metrics || "No explanation available.")}
            ${result.shap_explanation?.status === "ok" ? `<p>Numerical SHAP (${escapeHtml(result.shap_explanation.units)}): baseline ${escapeHtml(result.shap_explanation.base_value)} + all contributions = ${escapeHtml(result.shap_explanation.reconstructed_output)}. Reconstructed score ${escapeHtml(result.shap_explanation.reconstructed_score)}; additivity verified: ${escapeHtml(result.shap_explanation.additivity_verified)}. All contributions are retained in CSV evidence.</p>` : ""}

            ${
              isPotentialTestFile(result)
                ? `<div class="pdf-test-note"><strong>Potential test file</strong>${escapeHtml(result.test_file_reason || "Matched a common test-file naming pattern.")}</div>`
                : ""
            }
            ${
              result.confidence_warning
                ? `<div class="pdf-confidence-warning"><strong>Confidence note</strong>${escapeHtml(result.confidence_warning)}</div>`
                : ""
            }
          </td>
        </tr>
      `
    )
    .join("");

  return `<!doctype html>
  <html>
    <head>
      <title>SDP for GitHub Prediction Report</title>
      <style>
        * { box-sizing: border-box; }
        html, body, * {
          print-color-adjust: exact;
          -webkit-print-color-adjust: exact;
        }
        body {
          margin: 0;
          padding: 28px;
          background: #f5f7fb;
          color: #111827;
          font-family: Arial, Helvetica, sans-serif;
        }
        .report-shell { max-width: 1120px; margin: 0 auto; }
        .hero, .panel, .stat-card {
          background: #ffffff;
          border: 1px solid #e5e7eb;
          border-radius: 14px;
          box-shadow: 0 8px 22px rgba(15, 23, 42, 0.08);
        }
        .hero { padding: 24px; margin-bottom: 18px; }
        h1 { margin: 0 0 10px; font-size: 28px; }
        h2 { margin: 0 0 12px; font-size: 18px; }
        p { margin: 6px 0; color: #4b5563; line-height: 1.45; }
        .meta-grid, .stat-grid, .detail-grid, .language-grid {
          display: grid;
          gap: 12px;
        }
        .meta-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); margin-top: 16px; }
        .meta-item { background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 10px; padding: 11px; overflow-wrap: anywhere; }
        .meta-item span, .stat-card span { color: #64748b; display: block; font-size: 12px; font-weight: 700; text-transform: uppercase; }
        .meta-item strong { display: block; margin-top: 5px; }
        .stat-grid { grid-template-columns: repeat(5, minmax(0, 1fr)); margin-bottom: 14px; }
        .stat-card { min-height: 96px; padding: 15px; border-top: 4px solid #2563eb; }
        .stat-card.high { border-top-color: #dc2626; }
        .stat-card.medium { border-top-color: #d97706; }
        .stat-card.low { border-top-color: #16a34a; }
        .stat-card.defective { border-top-color: #7c3aed; }
        .stat-card strong { display: block; font-size: 26px; margin: 8px 0 4px; }
        .stat-card small { color: #64748b; font-weight: 700; }
        .detail-grid { grid-template-columns: 1.2fr 1fr; margin-bottom: 14px; }
        .panel { padding: 18px; }
        .risk-layout { align-items: center; display: grid; grid-template-columns: 150px 1fr; gap: 20px; }
        .donut {
          height: 150px;
          width: 150px;
        }
        .donut-svg { height: 150px; width: 150px; }
        .donut-track {
          fill: #ffffff;
          stroke: #e5e7eb;
          stroke-width: 22;
        }
        .donut-segment {
          fill: none;
          stroke-linecap: butt;
          stroke-width: 22;
          transform: rotate(-90deg);
          transform-origin: 75px 75px;
        }
        .donut-segment.high { stroke: #dc2626; }
        .donut-segment.medium { stroke: #d97706; }
        .donut-segment.low { stroke: #16a34a; }
        .donut-value { fill: #111827; font-size: 18px; font-weight: 800; }
        .donut-label { fill: #64748b; font-size: 10px; font-weight: 700; }
        .risk-list { display: grid; gap: 8px; }
        .risk-list div { align-items: center; background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 10px; display: grid; grid-template-columns: 1fr auto auto; gap: 10px; padding: 9px; }
        .highest-file { color: #111827; font-family: Consolas, monospace; overflow-wrap: anywhere; }
        .visual-grid { display: grid; gap: 14px; grid-template-columns: 1.2fr 1fr; margin-bottom: 14px; }
        .report-chart { display: block; height: auto; max-width: 100%; width: 100%; }
        .chart-label { fill: #111827; font-size: 12px; font-weight: 800; }
        .chart-sub-label { fill: #64748b; font-size: 10px; font-weight: 700; }
        .chart-legend { align-items: center; display: flex; flex-wrap: wrap; gap: 14px; margin-top: 10px; }
        .chart-legend span { align-items: center; color: #475569; display: inline-flex; font-size: 12px; font-weight: 800; gap: 7px; }
        .legend-box { border-radius: 4px; display: inline-block; height: 11px; width: 18px; }
        .legend-box.count { background: #2563eb; }
        .legend-box.risk { background: #dc2626; }
        .top-risk-list { display: grid; gap: 10px; }
        .top-risk-row { align-items: center; display: grid; gap: 10px; grid-template-columns: minmax(0, 1.4fr) minmax(140px, 0.9fr) auto; }
        .top-risk-row strong, .top-risk-row span { display: block; overflow-wrap: anywhere; }
        .top-risk-row strong { font-family: Consolas, monospace; font-size: 12px; }
        .top-risk-row span { color: #64748b; font-size: 11px; margin-top: 3px; }
        .top-risk-row b { font-size: 12px; }
        .top-risk-track { background: #e5e7eb; border-radius: 999px; height: 12px; overflow: hidden; }
        .top-risk-track span { display: block; height: 100%; }
        .top-risk-track .high { background: #dc2626; }
        .top-risk-track .medium { background: #d97706; }
        .top-risk-track .low { background: #16a34a; }
        .language-grid { grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); margin-bottom: 14px; }
        .language-card { background: #ffffff; border: 1px solid #e5e7eb; border-radius: 12px; padding: 12px; }
        .language-card strong, .language-card span, .language-card small { display: block; }
        .language-card span, .language-card small { color: #64748b; margin-top: 5px; }
        .mini-bars { height: 92px; margin: 8px 0; width: 78px; }
        .mini-bars line { stroke: #cbd5e1; stroke-width: 1; }
        .mini-bars .count-bar { fill: #2563eb; }
        .mini-bars .risk-bar { fill: #dc2626; }
        table { border-collapse: collapse; width: 100%; background: #ffffff; }
        th, td { border: 1px solid #e5e7eb; font-size: 12px; padding: 9px; text-align: left; vertical-align: top; }
        th { background: #f3f4f6; font-weight: 800; }
        .file-path { font-family: Consolas, monospace; overflow-wrap: anywhere; }
        .risk-badge { border-radius: 999px; display: inline-block; font-weight: 800; padding: 4px 8px; }
        .risk-badge.high { background: #fee2e2; color: #991b1b; }
        .risk-badge.medium { background: #fef3c7; color: #92400e; }
        .risk-badge.low { background: #dcfce7; color: #166534; }
        .explanation-row td { background: #f8fafc; color: #475569; line-height: 1.45; }
        .pdf-confidence-warning { background: #fffbeb; border: 1px solid #fde68a; border-left: 4px solid #d97706; border-radius: 8px; color: #78350f; margin-top: 8px; padding: 8px; }
        .pdf-confidence-warning strong { display: block; font-size: 11px; margin-bottom: 3px; text-transform: uppercase; }
        .pdf-test-note { background: #fefce8; border: 1px solid #fde68a; border-left: 4px solid #ca8a04; border-radius: 8px; color: #713f12; margin-top: 8px; padding: 8px; }
        .pdf-test-note strong { display: block; font-size: 11px; margin-bottom: 3px; text-transform: uppercase; }
        @media print {
          body { background: #ffffff; padding: 0; }
          .hero, .panel, .stat-card { box-shadow: none; }
          .panel, .hero, .stat-card, tr { break-inside: avoid; }
        }
      </style>
    </head>
    <body>
      <main class="report-shell">
        <section class="hero">
          <h1>SDP for GitHub - Prediction Report</h1>
          <p>This report summarizes selected prediction results. Scores are uncalibrated review hints, not confidence or confirmed defect probabilities. Defective/Non-defective are threshold labels. Risk bands are fixed display heuristics.</p>
          <p>Model: ${escapeHtml(predictionResponse.model_metadata?.model_name || "Inherited or older recorded model")} | ${escapeHtml(predictionResponse.model_metadata?.run_id || "Older run")}</p>
          <div class="meta-grid">
            <div class="meta-item"><span>Repository</span><strong>${escapeHtml(predictionResponse.repo_url)}</strong></div>
            <div class="meta-item"><span>Commit</span><strong>${escapeHtml(predictionResponse.commit_sha)}</strong></div>
            <div class="meta-item"><span>Threshold</span><strong>${threshold}</strong></div>
            <div class="meta-item"><span>Exported Files</span><strong>${stats.totalFiles}</strong></div>
          </div>
        </section>

        <section class="stat-grid">
          <div class="stat-card high"><span>High Risk</span><strong>${stats.highRiskCount}</strong><small>${formatPercent(highPercent / 100)}</small></div>
          <div class="stat-card medium"><span>Medium Risk</span><strong>${stats.mediumRiskCount}</strong><small>${formatPercent(mediumPercent / 100)}</small></div>
          <div class="stat-card low"><span>Low Risk</span><strong>${stats.lowRiskCount}</strong><small>${formatPercent(lowPercent / 100)}</small></div>
          <div class="stat-card defective"><span>Defective</span><strong>${stats.defectiveCount}</strong><small>${formatPercent(stats.totalFiles ? stats.defectiveCount / stats.totalFiles : 0)}</small></div>
          <div class="stat-card"><span>Average Risk</span><strong>${formatPercent(stats.averageProbability)}</strong><small>Mean score</small></div>
        </section>

        <section class="detail-grid">
          <div class="panel">
            <h2>Risk Distribution</h2>
            <div class="risk-layout">
              <div class="donut">${donutSvg}</div>
              <div class="risk-list">
                <div><span>High</span><strong>${stats.highRiskCount}</strong><small>${formatPercent(highPercent / 100)}</small></div>
                <div><span>Medium</span><strong>${stats.mediumRiskCount}</strong><small>${formatPercent(mediumPercent / 100)}</small></div>
                <div><span>Low</span><strong>${stats.lowRiskCount}</strong><small>${formatPercent(lowPercent / 100)}</small></div>
              </div>
            </div>
          </div>
          <div class="panel">
            <h2>Highest Risk File</h2>
            <p class="highest-file">${escapeHtml(stats.highestRiskFile?.file_path || "No file available")}</p>
            <p>${escapeHtml(stats.highestRiskFile?.language || "Unknown")} | ${escapeHtml(stats.highestRiskFile?.risk_level || "No risk")} | ${formatPercent(stats.highestRiskFile?.defect_risk_probability || 0)}</p>
          </div>
        </section>

        <section class="visual-grid">
          <div class="panel">
            <h2>Language Risk Overview</h2>
            ${languageChartSvg}
            <div class="chart-legend">
              <span><i class="legend-box count"></i>File volume</span>
              <span><i class="legend-box risk"></i>Average risk</span>
            </div>
          </div>
          <div class="panel">
            <h2>Scan-wide top five</h2><p>Ranked predicted files in the original scan, including any outside this export selection. Omitted and unscored files are not ranked. Scores are uncalibrated.</p>
            <div class="top-risk-list">${topRiskRows}</div>
          </div>
        </section>

        <section class="language-grid">
          ${languageCards}
        </section>

        <section class="panel">
          <h2>Selected Results</h2>
          <table>
            <thead>
              <tr>
                <th>No.</th>
                <th>File</th>
                <th>Code Type</th>
                <th>Language</th>
                <th>Prediction</th>
                <th>Probability</th>
                <th>Risk</th>
                <th>Recommendation</th>
              </tr>
            </thead>
            <tbody>${resultRows}</tbody>
          </table>
        </section>
      </main>
      <script>
        window.addEventListener("load", () => {
          setTimeout(() => window.print(), 250);
        });
      </script>
    </body>
  </html>`;
};

