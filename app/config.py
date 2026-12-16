"""Validated settings; provider and access keys are never included in prompts."""
from functools import lru_cache
from pathlib import Path
from tempfile import gettempdir
from dotenv import load_dotenv
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings

load_dotenv()

class Settings(BaseSettings):
    openai_api_key: SecretStr
    api_access_key: SecretStr = SecretStr("")
    primary_model: str = "openai/gpt-oss-20b"
    fallback_model: str = "openai/gpt-oss-120b"
    app_env: str = "development"
    log_level: str = "INFO"
    rate_limit: str = "20/minute"
    max_retries: int = Field(default=3, ge=1, le=3)
    max_output_tokens: int = Field(default=512, ge=1, le=2048)
    request_timeout_seconds: int = Field(default=35, ge=1, le=120)
    max_concurrent_requests: int = Field(default=2, ge=1, le=8)
    max_daily_model_requests: int = Field(default=200, ge=1, le=10000)
    quota_db_path: str = str(Path(gettempdir()) / "solvy-quota.sqlite3")
    max_request_bytes: int = Field(default=65536, ge=1024, le=131072)
    model_config = {"env_file": ".env", "extra": "ignore"}

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

@lru_cache
def get_settings() -> Settings:
    return Settings()
