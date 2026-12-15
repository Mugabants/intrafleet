from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    secret_key: str = "dev-only-insecure-key"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    database_url: str = "sqlite+pysqlite:///./dev.db"
    redis_url: str = "redis://localhost:6379/0"
    cors_origins: str = "http://localhost:3000"

    # When true, /fleet/live returns SIMULATED positions (flagged is_demo) instead of calling Traccar.
    demo_mode: bool = False

    traccar_base_url: str = "http://localhost:8082/api"
    traccar_token: str = ""
    traccar_email: str = ""
    traccar_password: str = ""

    login_max_attempts: int = 5
    login_window_seconds: int = 300

    def assert_production_safe(self) -> None:
        if self.environment == "production" and self.secret_key.startswith("dev-only"):
            raise RuntimeError("SECRET_KEY must be set in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
