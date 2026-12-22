"""Environment-driven settings shared by every service. Secrets only ever arrive as env vars."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]
DEV_SECRET = "dev-only-secret-do-not-use-in-production"  # nosec B105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_ignore_empty=True, extra="ignore")

    environment: Literal["local", "test", "staging", "production"] = "local"
    log_level: str = "INFO"

    # warehouse
    warehouse: Literal["duckdb", "bigquery"] = "duckdb"
    duckdb_path: str = str(ROOT / "var" / "warehouse.duckdb")
    gcp_project: str = ""
    bq_location: str = "EU"
    bq_dataset_prefix: str = "sip_"
    query_timeout_seconds: int = 30
    query_max_rows: int = 5000
    query_max_bytes_billed: int = 2 * 1024**3

    # landing zone
    landing_bucket: str = ""
    landing_dir: str = str(ROOT / "data" / "synthetic")
    max_upload_mb: int = 20
    pipeline_job: str = ""  # projects/P/locations/L/jobs/J

    # auth
    auth_mode: Literal["dev", "google"] = "dev"
    google_client_id: str = ""
    google_client_secret: SecretStr = SecretStr("")
    allowed_domains: str = ""
    bootstrap_admin_emails: str = ""
    app_base_url: str = "http://localhost:5173"
    session_secret: SecretStr = SecretStr(DEV_SECRET)
    session_max_age_seconds: int = 8 * 3600

    # MCP
    mcp_url: str = ""  # empty = in-process MCP server
    mcp_audience: str = "sales-intelligence-mcp"
    mcp_token_secret: SecretStr = SecretStr(DEV_SECRET)
    mcp_token_ttl_seconds: int = 300
    mcp_use_iam: bool = False
    mcp_public_url: str = "http://localhost:8081"

    # AI
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-opus-5-5"
    ai_mode: Literal["auto", "claude", "offline"] = "auto"
    ai_max_turns: int = 8
    ai_requests_per_minute: int = 10

    @property
    def domains(self) -> set[str]:
        return {d.strip().lower() for d in self.allowed_domains.split(",") if d.strip()}

    @property
    def bootstrap_admins(self) -> set[str]:
        return {e.strip().lower() for e in self.bootstrap_admin_emails.split(",") if e.strip()}

    @property
    def deployed(self) -> bool:
        return self.environment in ("staging", "production")

    @property
    def use_claude(self) -> bool:
        return self.ai_mode == "claude" or (self.ai_mode == "auto" and bool(self.anthropic_api_key.get_secret_value()))

    def check_api_auth(self) -> None:
        """Extra checks for the portal API; the pipeline job needs none of these."""
        if not self.deployed:
            return
        problems = []
        if self.auth_mode != "google":
            problems.append("AUTH_MODE must be google")
        if not (self.google_client_id and self.google_client_secret.get_secret_value()):
            problems.append("GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are required")
        if not self.domains:
            problems.append("ALLOWED_DOMAINS is required")
        if not self.app_base_url.startswith("https://"):
            problems.append("APP_BASE_URL must be https")
        if len(self.session_secret.get_secret_value()) < 32 or self.session_secret.get_secret_value() == DEV_SECRET:
            problems.append("SESSION_SECRET must be a strong unique value")
        if problems:
            raise ValueError("unsafe configuration: " + "; ".join(problems))

    def check_mcp_auth(self) -> None:
        secret = self.mcp_token_secret.get_secret_value()
        if self.deployed and (len(secret) < 32 or secret == DEV_SECRET):
            raise ValueError("unsafe configuration: MCP_TOKEN_SECRET must be a strong unique value")

    @model_validator(mode="after")
    def _bigquery_needs_project(self) -> Settings:
        if self.warehouse == "bigquery" and not self.gcp_project:
            raise ValueError("GCP_PROJECT is required when WAREHOUSE=bigquery")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
