import os

from dotenv import load_dotenv


# Explicit shell variables take precedence over the optional local .env file.
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"), override=False)


# Shared settings; the local launcher supplies the laptop resource limits.
class Settings:
    def __init__(self):
        self.backend_dir = os.path.dirname(os.path.abspath(__file__))
        self.project_dir = os.path.dirname(self.backend_dir)
        self.ml_workspace_dir = os.path.join(self.project_dir, "ml_workspace")
        self.prediction_model_mode = os.getenv("PREDICTION_MODEL_MODE", "versioned").strip()
        # No network request is made by reading optional review settings.
        self.groq_api_key = os.getenv("GROQ_API_KEY", "").strip()
        self.groq_enable_live = self._parse_bool_env("GROQ_ENABLE_LIVE", False)
        self.groq_model = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b").strip()
        if self.prediction_model_mode not in {"versioned", "legacy"}:
            raise ValueError("PREDICTION_MODEL_MODE must be versioned or legacy")

        self.allowed_origins = self._parse_csv_env(
            "ALLOWED_ORIGINS",
            ["http://127.0.0.1:5173", "http://localhost:5173", "https://sdp-for-git-hub.vercel.app"]
        )
        self.database_url = os.getenv("DATABASE_URL", "").strip()
        self.prediction_history_db_path = os.getenv("PREDICTION_HISTORY_DB_PATH", "").strip() or os.path.join(
            self.backend_dir, "data", "prediction_history.db"
        )
        self.temp_repo_dir = os.getenv("SDP_TEMP_REPO_DIR", "").strip() or None
        self.allow_local_cache_mode = self._parse_bool_env(
            "ALLOW_LOCAL_CACHE_MODE",
            True
        )
        self.allow_history_delete = self._parse_bool_env(
            "ALLOW_HISTORY_DELETE",
            True
        )
        self.max_source_files_per_run = self._parse_optional_int_env(
            "MAX_SOURCE_FILES_PER_RUN"
        )
        self.max_prediction_workers = self._parse_int_env(
            "MAX_PREDICTION_WORKERS",
            2
        )
        self.git_shallow_history_depth = self._parse_int_env(
            "GIT_SHALLOW_HISTORY_DEPTH",
            80
        )
        self.git_command_timeout_seconds = self._parse_int_env(
            "GIT_COMMAND_TIMEOUT_SECONDS",
            420
        )

    def _parse_csv_env(self, name: str, default: list[str]) -> list[str]:
        value = os.getenv(name)

        if not value:
            return default

        items = [
            item.strip().rstrip("/")
            for item in value.split(",")
            if item.strip()
        ]

        return items or default

    def _parse_bool_env(self, name: str, default: bool) -> bool:
        value = os.getenv(name)

        if value is None:
            return default

        return value.strip().lower() in {"1", "true", "yes", "on"}

    def _parse_int_env(self, name: str, default: int) -> int:
        value = os.getenv(name)

        if not value:
            return default

        return int(value)
    def _parse_optional_int_env(self, name: str) -> int | None:
        value = os.getenv(name)

        if not value:
            return None

        return int(value)


settings = Settings()




