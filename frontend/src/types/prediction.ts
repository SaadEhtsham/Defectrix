export interface PredictionRequest {
  repo_url: string;
  commit_sha: string;
  prediction_threshold?: number | null;
  use_personal_access_token?: boolean;
  github_token?: string | null;
}

export interface ScanCoverage {
  eligible_files: number;
  scanned_files: number;
  omitted_due_to_limit: number;
  unreadable_files: number;
  unsafe_paths: number;
  oversized_files: number;
  unavailable_static_files: number;
  max_files: number | null;
  complete: boolean;
}

export interface FeatureExtraction {
  schema_version: string;
  model_schema_version: string;
  static_status: string;
  static_error?: string;
  complexity_method: string;
  static_metrics: Record<string, number | null>;
  process_metrics: Record<string, number | null>;
  history_coverage: {
    status?: string;
    reasons?: string[];
    recent_window_complete?: boolean;
    is_shallow?: boolean | null;
    observed_file_changes?: number | null;
  };
}

export interface PredictionResult {
  risk_rank?: number;
  is_top_five?: boolean;
  model_id?: string;
  prediction_threshold?: number;
  shap_explanation?: ShapExplanation;
  feature_extraction?: FeatureExtraction | Record<string, never>;
  file_path: string;
  language: string;
  prediction_label: string;
  defect_risk_probability: number;
  risk_level: string;
  recommendation: string;
  file_change_count?: number | null;
  file_bug_fix_count?: number | null;
  recent_file_change_count?: number | null;
  days_since_last_change?: number | null;
  last_change_churn?: number | null;
  author_file_change_count?: number | null;
  top_contributing_metrics: string;
  readable_explanation?: string;
  confidence_warning?: string;
  is_potential_test_file?: boolean | number | string;
  test_file_reason?: string;
}

export interface PredictionResponse {
  history_id?: string;
  model_metadata?: {
    model_id: string;
    model_name: string;
    feature_schema: string;
    run_id: string;
    model_sha256: string;
    score_kind: string;
    target: string;
    default_threshold: number;
    limitations: string[];
  };
  prediction_coverage?: {
    measured_files?: number;
    predicted_files?: number;
    excluded_files?: Array<{ file_path: string; reason: string }>;
    complete?: boolean;
  };
  ranking?: { method: string; scope: string; top_five_files: string[] };
  top_five?: PredictionResult[];
  scan_coverage?: ScanCoverage | Record<string, never>;
  repo_url: string;
  commit_sha: string;
  prediction_threshold?: number | null;
  clone_mode?: string;
  total_files_scanned: number;
  results: PredictionResult[];
}

export type ShapExplanation =
  | { status: "unavailable"; reason: string }
  | {
      status: "ok";
      model_id: string;
      method: string;
      units: "log_odds" | "probability";
      feature_space: string;
      base_value: number;
      explained_output: number;
      reconstructed_output: number;
      predicted_score: number;
      reconstructed_score: number;
      additivity_error: number;
      additivity_verified: boolean;
      background_rows: number;
      reference_partition: string;
      background_sha256: string;
      shap_version: string;
      top_features: string[];
      contributions: Array<{
        feature: string;
        raw_value: number | null;
        transformed_value: number;
        imputed: boolean;
        shap_value: number;
      }>;
    };

export type QualityReviewMode = "mock" | "groq" | "local";

export interface QualityReviewStatus {
  default_mode: "mock";
  groq_ready: boolean;
  groq_model: string | null;
  max_llm_requests: number;
  live_enabled: boolean;
  free_account_required: boolean;
}

export interface QualityReviewReport {
  repo_url?: string;
  commit_sha?: string;
  review_id: string;
  history_id: string;
  created_at: string;
  requested_mode: QualityReviewMode;
  mode: QualityReviewMode | "local_fallback";
  fallback_reason: string | null;
  summary: string;
  scope: string;
  evidence_source: string;
  model_metadata: NonNullable<PredictionResponse["model_metadata"]>;
  scan_coverage: PredictionResponse["scan_coverage"];
  prediction_coverage: PredictionResponse["prediction_coverage"];
  top_files: Array<{
    file_id: string;
    file_path: string;
    risk_rank: number;
    risk_score: number;
    observations: string[];
    shap_explanation: ShapExplanation;
    focus_features: string[];
    review_recommendations: string[];
    testing_recommendations: string[];
  }>;
  tool_trace: string[];
  llm: { provider: string; model: string | null; live_requests_attempted: number; mock_turns: number };
  limitations: string[];
  report_text: string;
}

export interface PredictionJobStatus {
  job_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  stage: string;
  progress_percent: number;
  message: string;
  repo_url: string;
  commit_sha: string;
  prediction_threshold?: number | null;
  clone_mode?: string;
  created_at: string;
  updated_at: string;
  result: PredictionResponse | null;
  error: string | null;
  history_id?: string | null;
}

export interface PredictionHistorySummary {
  id: string;
  repo_url: string;
  commit_sha: string;
  prediction_threshold?: number | null;
  scanned_at: string;
  total_files_scanned: number;
  high_risk_count: number;
  medium_risk_count: number;
  low_risk_count: number;
  defective_count: number;
  average_risk_probability: number;
}

export interface PredictionHistoryListResponse {
  history: PredictionHistorySummary[];
}

export interface PredictionHistoryDetail extends PredictionResponse {
  history_id: string;
  scanned_at: string;
}

export interface ModelComparisonItem {
  model: string;
  best_params?: string;
  threshold?: number;
  validation_f1?: number;
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number;
  pr_auc: number;
}

export interface FeatureImportanceItem {
  feature: string;
  importance: number;
}

export interface DatasetSummary {
  total_rows: number;
  defective_rows: number;
  non_defective_rows: number;
  repositories: number;
  languages: string[];
}

export interface Phase4Metrics {
  threshold: number;
  precision: number;
  recall: number;
  f1: number;
  average_precision: number | null;
  roc_auc: number | null;
}

export type Phase4EvaluationResponse =
  | { available: false; error?: string; application_model_replaced: false }
  | {
      available: true;
      selected_model: string;
      selected_model_name: string;
      split_summary: Record<"train" | "validation" | "test", { rows: number; positive: number }>;
      models: Record<string, { name?: string; test: Phase4Metrics }>;
      test_baselines: { constant_training_prevalence: Phase4Metrics };
      limitations: string[];
    };

export interface ModelTransparencyResponse {
  model_name: string;
  selected_features: string[];
  model_comparison: ModelComparisonItem[];
  feature_importance: FeatureImportanceItem[];
  dataset_summary: DatasetSummary;
  training_metadata?: {
    best_model_name?: string;
    best_f1?: number;
    prediction_threshold?: number;
    random_state?: number;
    optimization?: string;
    feature_groups?: {
      static_code_metrics?: string[];
      process_metrics?: string[];
    };
  };
  confusion_matrix?: Array<Record<string, number | string>>;
  classification_report?: string;
  limitations: string[];
}

export interface CommitItem {
  sha: string;
  short_sha: string;
  message: string;
  author: string;
  date: string;
}

export interface CommitListResponse {
  repo_url: string;
  git_ref: string;
  skip: number;
  max_commits: number;
  total_commits: number;
  commits: CommitItem[];
}

export interface GitRefItem {
  name: string;
  type: "branch" | "tag";
  is_default?: boolean;
}

export interface BranchListResponse {
  repo_url: string;
  total_branches: number;
  branches: GitRefItem[];
}

export interface TagListResponse {
  repo_url: string;
  total_tags: number;
  tags: GitRefItem[];
}

export interface FeedbackEntry {
  id: string;
  name: string;
  role: string;
  rating: number;
  message: string;
  submitted_at: string;
}

export interface FeedbackRequest {
  name?: string;
  role?: string;
  rating: number;
  message: string;
}

export interface FeedbackListResponse {
  feedback: FeedbackEntry[];
}

export interface FeedbackCreateResponse {
  feedback: FeedbackEntry;
}
