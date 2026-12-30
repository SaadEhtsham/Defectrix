from pydantic import BaseModel, Field
from pydantic import validator
from typing import List, Optional
from typing import Literal
import math
from urllib.parse import urlparse


def normalize_github_repo_url(repo_url: str) -> str:
    cleaned_url = repo_url.strip()
    parsed_url = urlparse(cleaned_url)

    if parsed_url.scheme not in {"http", "https"}:
        raise ValueError("Repository URL must start with http:// or https://.")

    if parsed_url.netloc.lower() != "github.com":
        raise ValueError("Only github.com repository URLs are supported.")

    path_parts = [part for part in parsed_url.path.strip("/").split("/") if part]

    if len(path_parts) != 2:
        raise ValueError("Repository URL must use the format https://github.com/owner/repository.")

    owner, repo = path_parts

    if not owner or not repo:
        raise ValueError("Repository URL must include both owner and repository name.")

    repo = repo.removesuffix(".git")

    if not repo:
        raise ValueError("Repository name cannot be empty.")

    return f"https://github.com/{owner}/{repo}.git"


class GitHubRepoRequest(BaseModel):
    repo_url: str
    use_personal_access_token: bool = False
    github_token: Optional[str] = None

    @validator("repo_url")
    def validate_repo_url(cls, value: str) -> str:
        return normalize_github_repo_url(value)

    @validator("github_token")
    def normalize_github_token(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value

        cleaned_value = value.strip()
        return cleaned_value or None


class PredictionRequest(GitHubRepoRequest):
    commit_sha: str
    prediction_threshold: Optional[float] = None

    @validator("prediction_threshold")
    def validate_prediction_threshold(cls, value: Optional[float]) -> Optional[float]:
        if value is None:
            return value

        if not math.isfinite(value) or value < 0.01 or value > 0.99:
            raise ValueError("Prediction threshold must be finite and between 0.01 and 0.99.")

        return value


class QualityReviewRequest(BaseModel):
    history_id: str = Field(min_length=1, max_length=64)
    mode: Literal["mock", "groq", "local"] = "mock"


class CommitListRequest(GitHubRepoRequest):
    git_ref: str
    max_commits: int = 20
    skip: int = 0


class GitRefListRequest(GitHubRepoRequest):
    pass



class FeedbackRequest(BaseModel):
    name: Optional[str] = ""
    role: Optional[str] = ""
    rating: int
    message: str

    @validator("rating")
    def validate_rating(cls, value: int) -> int:
        if value < 1 or value > 5:
            raise ValueError("Rating must be between 1 and 5.")

        return value

    @validator("message")
    def validate_message(cls, value: str) -> str:
        cleaned_value = value.strip()

        if not cleaned_value:
            raise ValueError("Feedback message is required.")

        if len(cleaned_value) > 1200:
            raise ValueError("Feedback message must be 1200 characters or fewer.")

        return cleaned_value

class PredictionResultForExport(BaseModel):
    risk_rank: Optional[int] = None
    is_top_five: Optional[bool] = None
    shap_explanation: Optional[dict] = None
    model_id: Optional[str] = None
    prediction_threshold: Optional[float] = None
    feature_extraction: Optional[dict] = None
    file_path: str
    language: Optional[str] = ""
    prediction_label: str
    defect_risk_probability: float = Field(ge=0, le=1, allow_inf_nan=False)
    risk_level: str
    recommendation: str
    file_change_count: Optional[int] = 0
    file_bug_fix_count: Optional[int] = 0
    recent_file_change_count: Optional[int] = 0
    days_since_last_change: Optional[int] = 0
    last_change_churn: Optional[int] = 0
    author_file_change_count: Optional[int] = 0
    top_contributing_metrics: str
    readable_explanation: Optional[str] = ""
    confidence_warning: Optional[str] = ""
    is_potential_test_file: Optional[bool] = False
    test_file_reason: Optional[str] = ""


class ExportReportRequest(GitHubRepoRequest):
    model_metadata: Optional[dict] = None
    prediction_coverage: Optional[dict] = None
    ranking: Optional[dict] = None
    scan_coverage: Optional[dict] = None
    commit_sha: str
    prediction_threshold: Optional[float] = None
    total_files_scanned: int
    results: List[PredictionResultForExport]
