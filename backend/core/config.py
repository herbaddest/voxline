import os
from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "Voxline"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = "postgresql+psycopg://voxline:voxline@localhost:5432/voxline"
    # Connection pool per process. Keep it small on hosted poolers (Supabase free allows few clients).
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    # Serverless hosts (Vercel): no connection pool and no prepared statements (works with Supabase's
    # transaction pooler), and no background housekeeping loop. Switched on automatically on Vercel.
    SERVERLESS: bool = False
    # Secret for GET /api/internal/cron (first-start setup, migrations and housekeeping from an external scheduler)
    CRON_SECRET: str = ""

    SECRET_KEY: str = "dev-insecure-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7
    COOKIE_NAME: str = "voxline_session"
    COOKIE_SECURE: bool = False
    COOKIE_DOMAIN: str | None = None

    FRONTEND_URL: str = "http://localhost:3000"
    CORS_ORIGINS: str = "http://localhost:3000"
    PUBLIC_API_URL: str = ""  # public base URL that reaches /api (defaults to FRONTEND_URL, which proxies /api)

    CURRENCY: str = "KES"  # settlement currency: what customers pay by M-Pesa (through Palpluss)
    # Starting USD→KES rate, used only until an admin saves one in Admin → Pricing (stored in the DB).
    USD_KES_RATE: str = "129.90"

    # "Sign in with Google" (OAuth client from Google Cloud Console → APIs & Services → Credentials).
    # Authorised redirect URI: <site address>/api/auth/google/callback. The button is hidden until both are set.
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""

    @property
    def google_enabled(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID.strip() and self.GOOGLE_CLIENT_SECRET.strip())

    # M-Pesa payments through Palpluss (https://docs.palpluss.com). Server-side only — never sent to the browser.
    # API key from console.palpluss.com → API Keys (pp_live_… or pp_test_… for simulated money).
    PALPLUSS_API_KEY: str = ""
    PALPLUSS_BASE_URL: str = "https://api.palpluss.com/v1"
    # Payment channel (Paybill/Till) UUID from console → Payment Channels. Empty = the account's default channel.
    # A live key needs a channel; test keys don't.
    PALPLUSS_CHANNEL_ID: str = ""
    # whsec_… signing secret from console → Webhooks → Add domain (the host of the callback URL below).
    # When set, callbacks without a valid signature are rejected. Every callback is re-checked with the API anyway.
    PALPLUSS_WEBHOOK_SECRET: str = ""
    # Public HTTPS URL Palpluss POSTs results to. Default: <PUBLIC_API_URL or FRONTEND_URL>/api/payments/palpluss/webhook
    PALPLUSS_CALLBACK_URL: str = ""
    # Simulated (test-key) payments never add credits in production unless this is true (for a supervised trial).
    PALPLUSS_ALLOW_TEST_MODE: bool = False
    # Largest single M-Pesa STK charge in whole KES (Safaricom's per-transaction limit is 150,000).
    PALPLUSS_MAX_STK_KES: int = 150_000
    MIN_DEPOSIT: int = 100
    MAX_DEPOSIT: int = 500_000

    ORDER_RESERVATION_MINUTES: int = 30
    # Numbers: how long an activation holds a number for one code before it is refunded.
    ACTIVATION_WINDOW_MINUTES: int = 20
    # Background housekeeping inside the API process (expire reservations, close activations, end terms).
    # 0 disables it; then run `python -m scripts.maintenance` from cron instead.
    HOUSEKEEPING_INTERVAL_SECONDS: int = 60
    # Price floors (USD) enforced when an administrator sets prices. KES prices are compared at the current rate.
    MIN_SERVICE_NUMBER_USD: str = "5.00"     # per-service numbers (WhatsApp, Telegram, …)
    MIN_GENERAL_NUMBER_USD: str = "10.00"    # general-use numbers
    MIN_PROXY_USD: str = "8.00"              # every proxy, IPv4 and IPv6
    MIN_IPV4_PROXY_USD: str = ""             # deprecated name for MIN_PROXY_USD (still read if set)

    @property
    def proxy_floor_usd(self) -> str:
        return self.MIN_IPV4_PROXY_USD or self.MIN_PROXY_USD

    TELECOM_PROVIDER: str = "none"
    PROXY_PROVIDER: str = "manual"
    RDP_PROVIDER: str = "manual"

    # Fernet key for proxy/RDP credentials at rest. Generate with:
    #   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    CREDENTIALS_ENCRYPTION_KEY: str = ""

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def psycopg_driver(cls, v):
        # Hosts (Supabase, Neon, Render) hand out postgres:// or postgresql:// URLs; use the psycopg 3 driver.
        if isinstance(v, str):
            v = v.strip()
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @model_validator(mode="after")
    def vercel_defaults(self):
        """On Vercel, fill in what the platform already knows unless it was set explicitly."""
        if not os.environ.get("VERCEL"):
            return self
        given = self.model_fields_set
        if "SERVERLESS" not in given:
            self.SERVERLESS = True
        if "HOUSEKEEPING_INTERVAL_SECONDS" not in given:
            self.HOUSEKEEPING_INTERVAL_SECONDS = 0
        if os.environ.get("VERCEL_ENV") in ("production", "preview"):
            if "ENVIRONMENT" not in given:
                self.ENVIRONMENT = "production"
            if "COOKIE_SECURE" not in given:
                self.COOKIE_SECURE = True
        host = os.environ.get("VERCEL_PROJECT_PRODUCTION_URL", "").strip().rstrip("/")
        if host:
            site = host if host.startswith("http") else f"https://{host}"
            if "FRONTEND_URL" not in given:
                self.FRONTEND_URL = site
            if "CORS_ORIGINS" not in given:
                self.CORS_ORIGINS = site
        return self

    @field_validator("COOKIE_DOMAIN", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        return v or None

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def public_api_base(self) -> str:
        return (self.PUBLIC_API_URL or self.FRONTEND_URL).rstrip("/")

    @property
    def palpluss_configured(self) -> bool:
        return bool(self.PALPLUSS_API_KEY.strip())

    @property
    def palpluss_callback_url(self) -> str:
        return (self.PALPLUSS_CALLBACK_URL.strip()
                or f"{self.public_api_base}/api/payments/palpluss/webhook")

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

if settings.is_production and settings.SECRET_KEY.startswith("dev-insecure"):
    raise RuntimeError("SECRET_KEY must be set in production")
if settings.is_production and not settings.CREDENTIALS_ENCRYPTION_KEY:
    raise RuntimeError("CREDENTIALS_ENCRYPTION_KEY must be set in production")
