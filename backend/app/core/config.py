from functools import lru_cache
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


PLACEHOLDERS = ("dev-only", "change-me")  # how the example values in the code and .env.example start


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    secret_key: str = "dev-only-insecure-key"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    database_url: str = "sqlite+pysqlite:///./dev.db"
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
    # wrong two-step codes for one account, from addresses it hasn't signed in from
    login_max_codes: int = 10
    login_code_window_seconds: int = 3600

    def assert_production_safe(self) -> None:
        """Refuse to start in production with a secret that is missing, short, or published with the code."""
        if self.environment != "production":
            return
        if len(self.secret_key) < 32 or self.secret_key.startswith(PLACEHOLDERS):
            raise RuntimeError("SECRET_KEY must be a random value of at least 32 characters (openssl rand -hex 32)")
        db_password = urlsplit(self.database_url).password
        if db_password is not None and (db_password == "intrafleet" or db_password.startswith(PLACEHOLDERS)):
            raise RuntimeError("POSTGRES_PASSWORD is still the example value: set a random one")


@lru_cache
def get_settings() -> Settings:
    return Settings()
