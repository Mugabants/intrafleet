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

    # Speed alerts: the background check (off in tests) and the Gmail account that sends alert and invitation emails.
    # SMTP_PASSWORD is a Gmail app password; leave it empty and alerts still show in the app,
    # and invitation links are only shown to copy.
    alerts_enabled: bool = True
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""  # sender address; defaults to smtp_user
    app_url: str = "http://localhost:3000"  # for links in emails

    # Wrong passwords allowed: for one account from one address, from one address for all accounts together,
    # and for one account from all addresses together.
    login_max_attempts: int = 5
    login_max_per_address: int = 30
    login_window_seconds: int = 300
    login_max_per_account: int = 20
    login_account_window_seconds: int = 900

    def assert_production_safe(self) -> None:
        if self.environment == "production" and self.secret_key.startswith("dev-only"):
            raise RuntimeError("SECRET_KEY must be set in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
