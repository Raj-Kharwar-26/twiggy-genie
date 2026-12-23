from functools import lru_cache

from pydantic import AliasChoices, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    llm_provider: str = "auto"
    llm_model: str = "gemini-3.1-flash-lite"
    llm_api_key: SecretStr | None = Field(None, validation_alias=AliasChoices(
        "llm_api_key", "gemini_api_key"))

    @model_validator(mode="after")
    def select_provider(self):
        if self.llm_provider == "auto":
            self.llm_provider = "gemini" if self.llm_api_key else "local"
        if self.llm_provider not in {"local", "gemini"}:
            raise ValueError("Unsupported LLM provider")
        # Render Postgres provides a standard postgres:// URL, while SQLAlchemy
        # uses psycopg 3 explicitly in this project.
        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + self.database_url.removeprefix("postgres://")
        elif self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url.removeprefix("postgresql://")
        return self
    database_url: str = "postgresql+psycopg://twiggy:twiggy_local_only@127.0.0.1:5433/twiggy_genie"
    enable_eval_endpoint: bool = False
    run_order_worker_in_api: bool = False
    access_token_ttl_hours: int = Field(default=24, ge=1, le=720)
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

