from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "NCRP Cyber Patrolling & Digital Intelligence"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    DATABASE_URL: str = "sqlite:///./storage/cyber_patrol.db"
    MAX_UPLOAD_SIZE_MB: int = 10
    UPLOAD_STORAGE_DIR: str = "./storage/uploads"
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173"
    LOCAL_LLM_URL: str = ""
    LOCAL_LLM_MODEL: str = ""
    LOCAL_LLM_FORMAT: str = "ollama"
    LOCAL_LLM_TIMEOUT_SECONDS: int = 8
    AUTH_SECRET_KEY: str = "dev-insecure-fallback-change-me"
    AUTH_TOKEN_TTL_HOURS: int = 24
    DEFAULT_OFFICER_PASSWORD: str = "officer123"
    DEFAULT_ADMIN_PASSWORD: str = "admin123"
    DEFAULT_VIEWER_PASSWORD: str = "viewer123"
    EVIDENCE_STORAGE_DIR: str = "./storage/evidence"
    INSPECTOR_WORKER_URL: str = ""
    INSPECTOR_TIMEOUT_SECONDS: int = 20
    INSPECTOR_MAX_REDIRECTS: int = 5
    INSPECTOR_MAX_BODY_MB: int = 5
    THREAT_INTEL_API_URL: str = ""
    THREAT_INTEL_API_KEY: str = ""
    THREAT_INTEL_SOURCE_NAME: str = "Authorised Threat Feed"
    REPORTS_STORAGE_DIR: str = "./storage/reports"
    NOTICES_STORAGE_DIR: str = "./storage/notices"
    MONITORING_ENABLED: bool = False
    NOTICE_COMMUNICATION_MODE: str = ""
    NOTICE_DEPARTMENT_NAME: str = ""
    NOTICE_OFFICIAL_EMAIL: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    def ensure_storage_dirs(self) -> None:
        Path(self.UPLOAD_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.EVIDENCE_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.REPORTS_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.NOTICES_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
        if self.DATABASE_URL.startswith("sqlite:///"):
            db_path = Path(self.DATABASE_URL.replace("sqlite:///", "", 1))
            db_path.parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
