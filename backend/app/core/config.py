from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Security Log Analyzer"
    app_version: str = "0.7.0"
    environment: str = "development"
    debug: bool = False

    database_url: str = "postgresql+asyncpg://sla:sla_dev_password@localhost:5432/sla"

    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    log_level: str = "INFO"

    worker_poll_interval_seconds: int = 5

    # Authentication rate limits
    auth_register_max_requests: int = 5
    auth_register_window_seconds: int = 3600

    auth_login_max_requests: int = 10
    auth_login_window_seconds: int = 300

    # Set to True only when the app sits behind a trusted reverse proxy
    # that strips inbound X-Forwarded-For. Enables client IP extraction
    # from that header for rate limiting and audit.
    trust_proxy_headers: bool = False

settings = Settings()