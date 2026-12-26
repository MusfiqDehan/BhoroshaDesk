from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "BhoroshaDesk"
    app_env: str = "local"
    log_format: str = "console"

    database_url: str = "postgresql+asyncpg://bhorosha_app:bhorosha_app_dev_password@postgres:5432/bhoroshadesk"
    migrator_database_url: str = "postgresql+asyncpg://postgres:postgres@postgres:5432/bhoroshadesk"
    redis_url: str = "redis://redis:6379/0"
    mock_payments_url: str = "http://mock-payments:9000"

    storage_backend: str = "local"  # local | r2
    local_storage_path: str = "/app/storage"
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = "bhoroshadesk-media"
    r2_region: str = "auto"

    jwt_secret: str = "bhoroshadesk-local-dev-secret-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    access_token_ttl_min: int = 30
    refresh_token_ttl_days: int = 7

    root_domain: str = "localhost"
    public_base_url: str = "http://localhost:8005"
    frontend_base_url: str = "http://localhost:3005"
    cors_origins: str = "http://localhost:3005,http://127.0.0.1:3005"
    seed_dir: str = "/app/seed"

    # AI providers
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_vision_model: str = "gemini-decision-2"
    gemini_stt_model: str = "gemini-transcribe-1"
    gemini_timeout_sec: float = 8.0

    deepseek_api_key: str = ""
    river_api_key: str = ""
    deepseek_base_url: str = "https://api.river.ai/v1"
    deepseek_model: str = "deepseek-ai/DeepSeek-V4.1-Flash-1214"
    deepseek_timeout_sec: float = 8.0

    # Safety & refund controls
    auto_refund_limit_bdt: int = 2000
    max_avg_cost_usd: float = 0.005
    latency_alert_threshold_ms: int = 2500
    refund_request_timeout_sec: float = 18.0
    refund_lease_sec: int = 30
    refund_max_attempts: int = 8
    worker_poll_interval_sec: float = 1.0

    @property
    def effective_deepseek_api_key(self) -> str:
        return (self.deepseek_api_key or self.river_api_key).strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def r2_endpoint_url(self) -> str:
        return f"https://{self.r2_account_id}.r2.cloudflarestorage.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
