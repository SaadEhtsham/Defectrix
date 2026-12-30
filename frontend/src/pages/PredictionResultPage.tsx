import { useMemo, useState } from "react";
import { useLocation, Link } from "react-router-dom";
import type { PredictionResponse, PredictionResult } from "../types/prediction";
import Icon from "../components/Icon";
import { RiskDistribution, LanguageRisk } from "../components/RiskCharts";
import PredictionTable from "../components/PredictionTable";
import MetricGuide from "../components/MetricGuide";
import { exportPredictionReport, getApiErrorMessage } from "../services/api";
import FeatureCoverage from "../components/FeatureCoverage";
import TopFiveRisk from "../components/TopFiveRisk";
import QualityReviewPanel from "../components/QualityReviewPanel";
import { rankRiskResults } from "../utils/riskRanking";

import {
  buildPdfReportHtml, filterPredictionResults, formatPercent, getResultKey,
  isPotentialTestFile, getTopLevelFolder,
} from "../utils/predictionReport";
import type { ProbabilitySortDirection, RiskFilter, PredictionFilter } from "../utils/predictionReport";
type ExportFormat = "csv" | "pdf";

function PredictionResultPage() {
  const location = useLocation();

  const predictionResponse = location.state?.predictionResponse as
    | PredictionResponse
    | undefined;

  const [probabilitySortDirection, setProbabilitySortDirection] =
    useState<ProbabilitySortDirection>("desc");

  const [isMetricGuideOpen, setIsMetricGuideOpen] = useState(false);
  const [fileSearch, setFileSearch] = useState("");
  const [languageFilter, setLanguageFilter] = useState("All");
  const [riskFilter, setRiskFilter] = useState<RiskFilter>("All");
  const [predictionFilter, setPredictionFilter] =
    useState<PredictionFilter>("All");
  const [minProbability, setMinProbability] = useState("");
  const [maxProbability, setMaxProbability] = useState("");
  const [exportingFormat, setExportingFormat] = useState<ExportFormat | "">("");
  const [exportError, setExportError] = useState("");
  const [selectedResultKeys, setSelectedResultKeys] = useState<Set<string>>(
    () => new Set()
  );

  const availableLanguages = useMemo(() => {
    if (!predictionResponse) {
      return [];
    }

    return Array.from(
      new Set(
        predictionResponse.results
          .map((result) => result.language)
          .filter(Boolean)
      )
    ).sort();
  }, [predictionResponse]);

  const dashboardStats = useMemo(() => {
    const emptyStats = {
      totalFiles: 0,
      highRiskCount: 0,
      mediumRiskCount: 0,
      lowRiskCount: 0,
      defectiveCount: 0,
      averageProbability: 0,
      highestRiskFile: null as PredictionResult | null,
      riskiestFolder: "No folder",
      riskiestFolderAverage: 0,
      languageBreakdown: [] as Array<{
        language: string;
        count: number;
        averageProbability: number;
      }>,
      riskDistribution: [] as Array<{
        label: string;
        count: number;
        percent: number;
        className: string;
      }>,
    };

    if (!predictionResponse || predictionResponse.results.length === 0) {
      return emptyStats;
    }

    const folderStats = new Map<string, { count: number; probabilitySum: number }>();
    const languageStats = new Map<string, { count: number; probabilitySum: number }>();

    const stats = predictionResponse.results.reduce(
      (summary, result) => {
        const probability = result.defect_risk_probability;
        const folder = getTopLevelFolder(result.file_path);
        const language = result.language || "Unknown";

        if (result.risk_level === "High") {
          summary.highRiskCount += 1;
        } else if (result.risk_level === "Medium") {
          summary.mediumRiskCount += 1;
        } else {
          summary.lowRiskCount += 1;
        }

        if (result.prediction_label === "Defective") {
          summary.defectiveCount += 1;
        }

        summary.probabilitySum += probability;

        if (
          !summary.highestRiskFile ||
          probability > summary.highestRiskFile.defect_risk_probability
        ) {
          summary.highestRiskFile = result;
        }

        const folderItem = folderStats.get(folder) || {
          count: 0,
          probabilitySum: 0,
        };
        folderItem.count += 1;
        folderItem.probabilitySum += probability;
        folderStats.set(folder, folderItem);

        const languageItem = languageStats.get(language) || {
          count: 0,
          probabilitySum: 0,
        };
        languageItem.count += 1;
        languageItem.probabilitySum += probability;
        languageStats.set(language, languageItem);

        return summary;
      },
      {
        ...emptyStats,
        probabilitySum: 0,
      }
    );

    const sortedFolders = Array.from(folderStats.entries()).sort((a, b) => {
      const averageA = a[1].probabilitySum / a[1].count;
      const averageB = b[1].probabilitySum / b[1].count;

      return averageB - averageA;
    });

    const languageBreakdown = Array.from(languageStats.entries())
      .map(([language, item]) => ({
        language,
        count: item.count,
        averageProbability: item.probabilitySum / item.count,
      }))
      .sort((a, b) => b.count - a.count);

    const riskiestFolder = sortedFolders[0];

    const totalFiles = predictionResponse.results.length;
    const riskDistribution = [
      {
        label: "High",
        count: stats.highRiskCount,
        percent: totalFiles ? stats.highRiskCount / totalFiles : 0,
        className: "high",
      },
      {
        label: "Medium",
        count: stats.mediumRiskCount,
        percent: totalFiles ? stats.mediumRiskCount / totalFiles : 0,
        className: "medium",
      },
      {
        label: "Low",
        count: stats.lowRiskCount,
        percent: totalFiles ? stats.lowRiskCount / totalFiles : 0,
        className: "low",
      },
    ];

    return {
      totalFiles: predictionResponse.results.length,
      highRiskCount: stats.highRiskCount,
      mediumRiskCount: stats.mediumRiskCount,
      lowRiskCount: stats.lowRiskCount,
      defectiveCount: stats.defectiveCount,
      averageProbability: stats.probabilitySum / predictionResponse.results.length,
      highestRiskFile: stats.highestRiskFile,
      riskiestFolder: riskiestFolder ? riskiestFolder[0] : "No folder",
      riskiestFolderAverage: riskiestFolder
        ? riskiestFolder[1].probabilitySum / riskiestFolder[1].count
        : 0,
      languageBreakdown,
      riskDistribution,
    };
  }, [predictionResponse]);

  const filteredResults = useMemo(() => {
    if (!predictionResponse) {
      return [];
    }

    return filterPredictionResults(predictionResponse.results, {
      fileSearch,
      languageFilter,
      riskFilter,
      predictionFilter,
      minProbability,
      maxProbability,
    });
  }, [
    predictionResponse,
    fileSearch,
    languageFilter,
    riskFilter,
    predictionFilter,
    minProbability,
    maxProbability,
  ]);

  const sortedResults = useMemo(() => {
    const ordered = rankRiskResults(filteredResults);
    return probabilitySortDirection === "desc" ? ordered : ordered.reverse();
  }, [filteredResults, probabilitySortDirection]);

  const selectedResults = useMemo(() => {
    if (!predictionResponse) {
      return [];
    }

    return predictionResponse.results.filter((result) =>
      selectedResultKeys.has(getResultKey(result))
    );
  }, [predictionResponse, selectedResultKeys]);

  const allShownSelected =
    sortedResults.length > 0 &&
    sortedResults.every((result) => selectedResultKeys.has(getResultKey(result)));
  const normalCodeResults = useMemo(
    () => sortedResults.filter((result) => !isPotentialTestFile(result)),
    [sortedResults]
  );
  const potentialTestResults = useMemo(
    () => sortedResults.filter(isPotentialTestFile),
    [sortedResults]
  );
  const allNormalCodeSelected =
    normalCodeResults.length > 0 &&
    normalCodeResults.every((result) =>
      selectedResultKeys.has(getResultKey(result))
    );
  const allPotentialTestSelected =
    potentialTestResults.length > 0 &&
    potentialTestResults.every((result) =>
      selectedResultKeys.has(getResultKey(result))
    );

  const hasActiveFilters =
    fileSearch.trim() !== "" ||
    languageFilter !== "All" ||
    riskFilter !== "All" ||
    predictionFilter !== "All" ||
    minProbability.trim() !== "" ||
    maxProbability.trim() !== "";

  const resetFilters = () => {
    setFileSearch("");
    setLanguageFilter("All");
    setRiskFilter("All");
    setPredictionFilter("All");
    setMinProbability("");
    setMaxProbability("");
  };

  const handleToggleResultSelection = (resultKey: string) => {
    setSelectedResultKeys((currentKeys) => {
      const nextKeys = new Set(currentKeys);

      if (nextKeys.has(resultKey)) {
        nextKeys.delete(resultKey);
      } else {
        nextKeys.add(resultKey);
      }

      return nextKeys;
    });
  };

  const handleToggleAllShown = () => {
    handleToggleResultGroup(sortedResults, allShownSelected);
  };

  const handleToggleResultGroup = (
    targetResults: PredictionResult[],
    areAllSelected: boolean
  ) => {
    setSelectedResultKeys((currentKeys) => {
      const nextKeys = new Set(currentKeys);

      if (areAllSelected) {
        targetResults.forEach((result) => nextKeys.delete(getResultKey(result)));
      } else {
        targetResults.forEach((result) => nextKeys.add(getResultKey(result)));
      }

      return nextKeys;
    });
  };

  const handleClearSelection = () => {
    setSelectedResultKeys(new Set());
  };

  const openPdfPrintReport = (
    exportPayload: PredictionResponse,
    exportResults: PredictionResult[]
  ) => {
    const reportHtml = buildPdfReportHtml(exportPayload, exportResults);
    const reportBlob = new Blob([reportHtml], {
      type: "text/html;charset=utf-8",
    });
    const reportUrl = URL.createObjectURL(reportBlob);
    const reportWindow = window.open(reportUrl, "_blank");

    if (!reportWindow) {
      URL.revokeObjectURL(reportUrl);
      return false;
    }

    window.setTimeout(() => URL.revokeObjectURL(reportUrl), 30000);
    return true;
  };

  const handleExportReport = async (format: ExportFormat) => {
    if (!predictionResponse) {
      return;
    }

    const exportResults = selectedResults;

    if (exportResults.length === 0) {
      return;
    }

    const exportPayload: PredictionResponse = {
      ...predictionResponse,
      // Coverage describes the full scan even when exporting selected rows.
      total_files_scanned: predictionResponse.total_files_scanned,
      results: exportResults,
    };

    setExportError("");
    if (format === "pdf") {
      setExportingFormat(format);
      try {
        if (!openPdfPrintReport(exportPayload, exportResults)) {
          setExportError("Allow the PDF report window to open, then try again.");
        }
      } catch {
        setExportError("The PDF report could not be opened. Please try again.");
      } finally {
        setExportingFormat("");
      }
      return;
    }

    setExportingFormat(format);

    try {
      const reportBlob = await exportPredictionReport(exportPayload);
      const downloadUrl = URL.createObjectURL(reportBlob);
      const link = document.createElement("a");

      link.href = downloadUrl;
      link.download = `defect_prediction_report_${predictionResponse.commit_sha.slice(
        0,
        8
      )}.${format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(downloadUrl);
    } catch (error) {
      setExportError(getApiErrorMessage(error, "The CSV export failed. Your selection is preserved; please try again."));
    } finally {
      setExportingFormat("");
    }
  };

  if (!predictionResponse) {
    return (
      <div className="page">
        <div className="form-card">
          <h1>No Prediction Result</h1>
          <p>Please run a prediction first.</p>
          <Link to="/repository-input" className="primary-button">
            Go to Repository Input
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <header className="page-heading result-page-heading">
        <div><h1>Scan results</h1></div>
        <Link to="/repository-input" className="secondary-button"><Icon name="scan" size={16} />New scan</Link>
      </header>
      <section className="repository-banner">
        <div className="repository-identity"><span className="repository-avatar"><Icon name="code" size={23} /></span><div><h2>{predictionResponse.repo_url.replace(/^https?:\/\/github.com\//, "").replace(/\.git$/, "")}</h2><div className="repository-meta"><span title={predictionResponse.commit_sha}><Icon name="branch" size={14} />{predictionResponse.commit_sha.slice(0, 8)}</span><span><Icon name="file" size={14} />{predictionResponse.total_files_scanned} scanned files</span><span>Threshold {predictionResponse.prediction_threshold != null ? formatPercent(predictionResponse.prediction_threshold) : "Model default"}</span></div></div></div>
        <span className="pill green"><Icon name="check" size={14} />Scan completed</span>
      </section>
      <div className="model-context"><span><Icon name="cpu" size={15} />{predictionResponse.model_metadata?.model_name || "Recorded prediction model"}<i />Uncalibrated risk scores</span><button className="text-button" onClick={() => setIsMetricGuideOpen(true)}><Icon name="book" size={15} />Metric guide</button></div>
      <section className="dashboard-summary-grid" aria-label="Risk dashboard">
        <div className="dashboard-stat"><span><Icon name="file" size={16} />Total scanned</span><strong>{predictionResponse.total_files_scanned}</strong><small>{dashboardStats.totalFiles} files scored</small></div>
        <div className="dashboard-stat high-risk-stat"><span><i />High risk</span><strong>{dashboardStats.highRiskCount}</strong><small>{formatPercent(dashboardStats.riskDistribution[0]?.percent || 0)} of scored files</small></div>
        <div className="dashboard-stat medium-risk-stat"><span><i />Medium risk</span><strong>{dashboardStats.mediumRiskCount}</strong><small>{formatPercent(dashboardStats.riskDistribution[1]?.percent || 0)} of scored files</small></div>
        <div className="dashboard-stat low-risk-stat"><span><i />Low risk</span><strong>{dashboardStats.lowRiskCount}</strong><small>{formatPercent(dashboardStats.riskDistribution[2]?.percent || 0)} of scored files</small></div>
        <div className="dashboard-stat"><span><Icon name="chart" size={16} />Average risk</span><strong>{formatPercent(dashboardStats.averageProbability)}</strong><small>Mean model score</small></div>
      </section>
      <div className="analytics-grid">
        <RiskDistribution distribution={dashboardStats.riskDistribution} average={dashboardStats.averageProbability} total={dashboardStats.totalFiles} />
        <TopFiveRisk prediction={predictionResponse} />
        <LanguageRisk languages={dashboardStats.languageBreakdown} />
        <section className="analytics-card coverage-card"><div className="card-heading"><div><h2>Scan details</h2></div><Icon name="shield" size={18} /></div>
          <div className="folder-summary"><Icon name="code" size={19} /><div><small>Highest-scored folder</small><strong>{dashboardStats.totalFiles ? dashboardStats.riskiestFolder : "No scored files"}</strong></div><b>{formatPercent(dashboardStats.riskiestFolderAverage)}</b></div>
          <FeatureCoverage prediction={predictionResponse} />
          <details className="technical-details"><summary>Model & score interpretation</summary><p>Scores are review hints, not the probability of a confirmed bug. Risk bands (high ≥70%, medium ≥40%) are separate from the selected review threshold. The legacy labels “Defective” and “Non-defective” mean above and below that threshold.</p>{predictionResponse.model_metadata && <><p>Target: {predictionResponse.model_metadata.target}</p><p>Run: {predictionResponse.model_metadata.run_id}</p><ul>{predictionResponse.model_metadata.limitations.map((item) => <li key={item}>{item}</li>)}</ul></>}</details>
        </section>
      </div>
      <QualityReviewPanel key={predictionResponse.history_id || "unsaved"} historyId={predictionResponse.history_id} />

      <div className="result-filters">
        <div className="result-section-heading">
          <div>
            <h2>File explorer</h2>

          </div>
        </div>

        <div className="filter-summary">
          <strong>{sortedResults.length}</strong> of{" "}
          <strong>{predictionResponse.results.length}</strong> files shown
          <span className="selection-summary">
            <strong>{selectedResults.length}</strong> selected
          </span>
        </div>

        <div className="filter-grid">
          <label className="filter-field filter-field-wide">
            <span>Search File Path</span>
            <input
              type="search"
              value={fileSearch}
              onChange={(event) => setFileSearch(event.target.value)}
              placeholder="Search by folder or file name"
            />
          </label>

          <label className="filter-field">
            <span>Language</span>
            <select
              value={languageFilter}
              onChange={(event) => setLanguageFilter(event.target.value)}
            >
              <option value="All">All languages</option>
              {availableLanguages.map((language) => (
                <option key={language} value={language}>
                  {language}
                </option>
              ))}
            </select>
          </label>

          <label className="filter-field">
            <span>Risk Level</span>
            <select
              value={riskFilter}
              onChange={(event) =>
                setRiskFilter(event.target.value as RiskFilter)
              }
            >
              <option value="All">All risks</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </label>

          <label className="filter-field">
            <span>Review threshold</span>
            <select
              value={predictionFilter}
              onChange={(event) =>
                setPredictionFilter(event.target.value as PredictionFilter)
              }
            >
              <option value="All">All predictions</option>
              <option value="Defective">Above threshold</option>
              <option value="Non-defective">Below threshold</option>
            </select>
          </label>

          <label className="filter-field">
            <span>Min score %</span>
            <input
              type="number"
              value={minProbability}
              min="0"
              max="100"
              onChange={(event) => setMinProbability(event.target.value)}
              placeholder="0"
            />
          </label>

          <label className="filter-field">
            <span>Max score %</span>
            <input
              type="number"
              value={maxProbability}
              min="0"
              max="100"
              onChange={(event) => setMaxProbability(event.target.value)}
              placeholder="100"
            />
          </label>
        </div>

        <button
          className="filter-reset-button"
          onClick={resetFilters}
          disabled={!hasActiveFilters}
        >
          <Icon name="refresh" size={14} />Reset filters
        </button>

        <div className="export-selection-panel">
          <div>
            <strong>{selectedResults.length} selected</strong>
          </div>

          <div className="export-selection-actions">
            <button
              className="secondary-export-button"
              onClick={handleToggleAllShown}
              disabled={sortedResults.length === 0}
            >
              {allShownSelected ? "Unselect Shown" : "Select Shown"}
            </button>
            <button
              className="secondary-export-button"
              onClick={handleClearSelection}
              disabled={selectedResults.length === 0}
            >
              Clear
            </button>
            <button
              className="export-report-button"
              onClick={() => handleExportReport("csv")}
              disabled={selectedResults.length === 0 || exportingFormat !== ""}
            >
              <Icon name="download" size={15} />{exportingFormat === "csv" ? "Exporting CSV..." : "Export CSV"}
            </button>
            <button
              className="export-report-button"
              onClick={() => handleExportReport("pdf")}
              disabled={selectedResults.length === 0 || exportingFormat !== ""}
            >
              <Icon name="download" size={15} />{exportingFormat === "pdf" ? "Exporting PDF..." : "Export PDF"}
            </button>
          </div>
        </div>
        {exportError && <p className="error-box" role="alert">{exportError}</p>}
      </div>

      <section className="result-group-section">
        <div className="result-group-heading">
          <div>
            <h2>Source files</h2>

          </div>
          <span>{normalCodeResults.length} files</span>
        </div>
        {normalCodeResults.length > 0 ? (
          <PredictionTable
            results={normalCodeResults}
            probabilitySortDirection={probabilitySortDirection}
            selectedResultKeys={selectedResultKeys}
            getResultKey={getResultKey}
            onToggleResultSelection={handleToggleResultSelection}
            onToggleAllShown={() =>
              handleToggleResultGroup(normalCodeResults, allNormalCodeSelected)
            }
            allShownSelected={allNormalCodeSelected}
            onToggleProbabilitySort={() =>
              setProbabilitySortDirection((current) =>
                current === "desc" ? "asc" : "desc"
              )
            }
          />
        ) : (
          <div className="empty-result-group">
            No normal code files match the current filters.
          </div>
        )}
      </section>

      {potentialTestResults.length > 0 && (
        <section className="result-group-section potential-test-section">
          <div className="result-group-heading">
            <div>
              <h2>Potential test files</h2>

            </div>
            <span>{potentialTestResults.length} files</span>
          </div>
          <PredictionTable
            results={potentialTestResults}
            probabilitySortDirection={probabilitySortDirection}
            selectedResultKeys={selectedResultKeys}
            getResultKey={getResultKey}
            onToggleResultSelection={handleToggleResultSelection}
            onToggleAllShown={() =>
              handleToggleResultGroup(
                potentialTestResults,
                allPotentialTestSelected
              )
            }
            allShownSelected={allPotentialTestSelected}
            onToggleProbabilitySort={() =>
              setProbabilitySortDirection((current) =>
                current === "desc" ? "asc" : "desc"
              )
            }
          />
        </section>
      )}

      <MetricGuide
        isOpen={isMetricGuideOpen}
        onClose={() => setIsMetricGuideOpen(false)}
      />
    </div>
  );
}

export default PredictionResultPage;
