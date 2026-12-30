import type { PredictionResponse } from "../types/prediction";

export default function FeatureCoverage({ prediction }: { prediction: PredictionResponse }) {
  const coverage = prediction.scan_coverage;
  const measured = prediction.results.filter((row) => row.feature_extraction?.schema_version);
  const limited = measured.filter((row) => row.feature_extraction?.history_coverage?.status !== "complete").length;
  return (
    <section className="coverage-summary" aria-label="Source and history coverage">
      {(coverage?.complete === false || prediction.prediction_coverage?.complete === false) && <p className="coverage-warning">Partial coverage: these priorities apply to scored files only.</p>}
      <details className="technical-details"><summary>Source and history coverage</summary>
      {coverage?.eligible_files !== undefined ? (
        <p>
          {coverage.scanned_files} of {coverage.eligible_files} eligible source files scanned.
          {" "}{coverage.omitted_due_to_limit} omitted by the file limit.
          {" "}{coverage.unreadable_files + coverage.oversized_files} unreadable or oversized.
          {" "}{coverage.unavailable_static_files} with unavailable source measurements.
          {" "}{coverage.unsafe_paths} unsafe paths excluded.
          {!coverage.complete && " Results cover the measured files only."}
        </p>
      ) : <p>Scan coverage was not recorded for this older run.</p>}
      {measured.length > 0 && <>
        <p>{limited} of {measured.length} files have truncated or unavailable history. Unknown history is not zero changes.</p>
        {prediction.model_metadata?.feature_schema === "source-v2"
          ? <p>Predictions and SHAP use corrected measurements and the saved training preprocessing. Files with unavailable source metrics or incomplete history are not scored.</p>
          : <p>Corrected source measurements are shown separately. Predictions and SHAP still use the inherited metric definitions for this older or legacy run.</p>}
      </>}
      {!!prediction.prediction_coverage?.excluded_files?.length && <details>
        <summary>{prediction.prediction_coverage.excluded_files.length} files not scored</summary>
        <ul>{prediction.prediction_coverage.excluded_files.map((file) => <li key={file.file_path}><code>{file.file_path}</code>: {file.reason}</li>)}</ul>
      </details>}
      </details>
    </section>
  );
}
