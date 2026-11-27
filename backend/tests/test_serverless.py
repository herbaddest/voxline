from core.config import Settings, settings
from routes import internal


def test_cron_endpoint_off_without_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "CRON_SECRET", "")
    assert client.get("/api/internal/cron").status_code == 404


def test_cron_endpoint_requires_key_and_runs(client, monkeypatch):
    monkeypatch.setattr(settings, "CRON_SECRET", "s3cret-key")
    monkeypatch.setattr(internal, "run_setup", lambda migrate=True: {"migrated_to": None})
    assert client.get("/api/internal/cron").status_code == 401
    assert client.get("/api/internal/cron?key=wrong").status_code == 401
    r = client.get("/api/internal/cron?key=s3cret-key")
    assert r.status_code == 200 and "housekeeping" in r.json(), r.text
    r = client.get("/api/internal/cron", headers={"Authorization": "Bearer s3cret-key"})
    assert r.status_code == 200


def test_vercel_defaults(monkeypatch):
    for k in ("ENVIRONMENT", "COOKIE_SECURE", "FRONTEND_URL", "CORS_ORIGINS", "SERVERLESS", "HOUSEKEEPING_INTERVAL_SECONDS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "voxline.vercel.app")
    s = Settings(_env_file=None)
    assert (s.SERVERLESS, s.HOUSEKEEPING_INTERVAL_SECONDS, s.ENVIRONMENT, s.COOKIE_SECURE) == (True, 0, "production", True)
    assert s.FRONTEND_URL == s.CORS_ORIGINS == "https://voxline.vercel.app"
    s = Settings(_env_file=None, FRONTEND_URL="https://custom.example")
    assert s.FRONTEND_URL == "https://custom.example"


def test_no_vercel_no_changes(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("HOUSEKEEPING_INTERVAL_SECONDS", raising=False)
    s = Settings(_env_file=None)
    assert (s.SERVERLESS, s.HOUSEKEEPING_INTERVAL_SECONDS) == (False, 60)
