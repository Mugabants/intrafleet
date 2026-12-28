"""The app must not start in production with secrets that came with the code."""
import pytest

from app.core.config import Settings

KEY = "0f" * 32
DB = "postgresql+psycopg://intrafleet:{}@db:5432/intrafleet"


def settings(**kw):
    return Settings(_env_file=None, **{"environment": "production", "secret_key": KEY,
                                       "database_url": DB.format("9c1f5e7a2b"), "demo_mode": False, **kw})


def test_real_secrets_start():
    settings().assert_production_safe()


@pytest.mark.parametrize("bad", [
    {"secret_key": "dev-only-insecure-key"},
    {"secret_key": "change-me-generate-with-openssl-rand-hex-32"},
    {"secret_key": "short-but-random-9f3a"},
    {"secret_key": ""},
    {"database_url": DB.format("intrafleet")},
    {"database_url": DB.format("change-me")},
], ids=lambda b: next(iter(b)) + "=" + str(next(iter(b.values())))[:28])
def test_unsafe_secrets_refuse_to_start(bad):
    with pytest.raises(RuntimeError) as e:
        settings(**bad).assert_production_safe()
    for value in bad.values():
        assert not value or value not in str(e.value), "the message must not show the secret"


def test_development_is_not_affected():
    settings(environment="development", secret_key="dev-only-insecure-key").assert_production_safe()
