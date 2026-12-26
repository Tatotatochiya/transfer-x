import json
import os

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_JWT_DEFAULT = "change-me-to-a-long-random-string"


class Settings(BaseSettings):
    # Look for .env in backend/ first, then fall back to repo root (../.env).
    # Later files in the tuple take precedence, so backend/.env overrides root.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # Database — Railway injects DATABASE_URL; individual vars used as fallback.
    postgres_db: str = "transferx"
    postgres_user: str = "transferx"
    postgres_password: str = "change-me"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    @property
    def database_url(self) -> str:
        raw = os.environ.get("DATABASE_URL")
        if raw:
            # Railway uses postgres:// scheme; asyncpg requires postgresql+asyncpg://
            return raw.replace("postgres://", "postgresql+asyncpg://", 1).replace(
                "postgresql://", "postgresql+asyncpg://", 1
            )
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def database_url_sync(self) -> str:
        """Sync URL for Alembic migrations."""
        raw = os.environ.get("DATABASE_URL")
        if raw:
            return raw.replace("postgres://", "postgresql+psycopg2://", 1).replace(
                "postgresql://", "postgresql+psycopg2://", 1
            )
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Auth
    jwt_secret_key: str = _INSECURE_JWT_DEFAULT
    jwt_algorithm: str = "HS256"

    @field_validator("jwt_secret_key")
    @classmethod
    def jwt_secret_must_be_changed(cls, v: str) -> str:
        if v == _INSECURE_JWT_DEFAULT:
            raise ValueError(
                "JWT_SECRET_KEY is still set to the insecure default. "
                "Set a secure random value in your .env file."
            )
        return v
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 30

    # CORS — accepts JSON array or comma-separated string; empty value uses dev defaults.
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    # Also allow the dev frontend when loaded from any private-LAN address
    # (phone/tablet on the same WiFi hitting the host's IP on :5173), since
    # that address isn't known ahead of time and can change between sessions.
    # Set to "" to disable.
    cors_origin_regex: str | None = (
        r"^http://(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1]))\.\d{1,3}\.\d{1,3}:5173$"
    )

    @field_validator("cors_origin_regex", mode="before")
    @classmethod
    def empty_regex_is_none(cls, v: object) -> object:
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: object) -> list[str]:
        if isinstance(v, list):
            return v
        if not isinstance(v, str) or not v.strip():
            return ["http://localhost:5173", "http://127.0.0.1:5173"]
        v = v.strip()
        if v.startswith("["):
            return json.loads(v)
        # comma-separated: https://a.com,https://b.com
        return [origin.strip() for origin in v.split(",") if origin.strip()]

    # How many proxies in front of the app append to X-Forwarded-For. The
    # client's address is the entry that many places from the right; anything
    # further left was sent by the client and can be forged. Railway's edge is
    # one hop, so it defaults to 1 there and to 0 (the socket address) elsewhere.
    trusted_proxy_hops: int = 1 if os.environ.get("RAILWAY_ENVIRONMENT") else 0

    # The longest contract personal terms may propose. FIFA's rules cap a
    # professional contract at five years; a national rule may differ.
    max_contract_years: int = 5

    # Vendor / API-Sports
    apisports_key: str | None = None
    api_football_base_url: str = "https://v3.football.api-sports.io"
    # Scheduled data refresh and monitoring (docs/feature_spec/scheduled-data-refresh.md).
    # Slack Incoming Webhook for run messages and alerts; nothing is posted when unset.
    slack_webhook_url: str | None = None
    # Stop calling API-Football when the day's remaining requests fall to this.
    apisports_reserve: int = 500

    # AI / LLM — set LLM_MODEL to the provider-prefixed model string, e.g.:
    #   "claude-sonnet-4-6"       (Anthropic)
    #   "gpt-4o"                  (OpenAI)
    #   "deepseek/deepseek-flash"  (DeepSeek)
    llm_model: str = "claude-sonnet-5"
    # Optional: another model for squad fit. Unset, or without its key, squad
    # fit runs on LLM_MODEL like everything else.
    analysis_llm_model: str | None = None
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    deepseek_api_key: str | None = None
    # Global daily AI call ceiling across all users (0 disables).
    ai_global_daily_limit: int = 2000

    # Feature flags
    transferx_enable_anti_sniping: bool = False
    transferx_sniping_window_minutes: int = 2
    transferx_sniping_extend_minutes: int = 2
    transferx_bid_rate: str = "10/m"

    # TRA-44: Email (SMTP) — leave smtp_host unset to disable email sending (dev/test default)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_email: str = "noreply@transferx.local"
    smtp_from_name: str = "TransferEx"
    smtp_use_tls: bool = True
    # Where the marketing page's demo requests and messages are emailed
    # (marketing-page §9.2). Unset: they're only listed in Admin.
    contact_requests_to: str | None = None
    frontend_base_url: str = "http://localhost:5173"

    # Web Push (docs/feature_spec/mobile-notifications §5). Leave unset to
    # disable pushes (dev/test default), as with SMTP. Generate a key pair
    # with `python scripts/generate_vapid_keys.py`. VAPID_SUBJECT is a
    # "mailto:" address push services can contact about our traffic.
    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str | None = None

    # Daily reference rates for the "≈ €21.0m" estimates next to £ amounts
    # (docs/product/decisions: amounts are agreed in pounds). Leave unset to
    # use the fixed fallback rates (tests do).
    fx_rates_url: str | None = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"

    # Clubs join by invitation (clubs/service.create_club_invitation). Public
    # club sign-up is off unless this is set — the test suite sets it, since
    # its fixtures register clubs directly; real environments leave it off.
    allow_club_self_registration: bool = False
    # Two-factor for owners, approvers and TransferEx staff (TX-05). Off: no
    # one is asked or held at set-up, though anyone can still turn it on. On:
    # they're asked, and it's required 14 days later (auth/two_factor.py).
    two_factor_required_for_approvers: bool = False
    # Players join by invitation from their club (a player account can accept
    # personal terms). The test suite turns this on to register players directly.
    allow_player_self_registration: bool = False
    # Agents join by invitation/vetting too: an agent can claim mandates and
    # negotiate commission and personal terms. Off in real environments; the
    # test suite turns this on for its fixtures.
    allow_agent_self_registration: bool = False
    # Mandates require confirmation by the player (or their club / staff) before
    # activating (TRA-144). On in real environments; legacy test fixtures turn
    # it off while dedicated mandate-confirmation tests cover the default.
    mandate_requires_confirmation: bool = True
    # Lite mode's default for club members who have never chosen
    # (docs/feature_spec/lite-mode, decision 1). On since 2026-10-13: Lite is
    # every club member's home until they switch to the full app (product
    # owner). LITE_DEFAULT_ON=false makes the full app the default again.
    lite_default_on: bool = True
    # Demo mode (app/demo): testers can start a demo run, and staff can make
    # unused clubs house clubs. Off by default; turning it off stops new runs
    # and journaling, and leaves open runs to be reset.
    demo_enabled: bool = False
    # P3.3: only allow "End, keep changes" in dev environments so demo runs can never
    # promote fake transfers into live data.
    demo_allow_keep: bool = False
    # The market-v3 last-fee anchor (valuation/engine_v2.py, Stage G2). Off until
    # the production backtest and outcome report have been reviewed: while off,
    # new valuation rows are computed and labelled exactly as market-v2. The
    # staff-entered fees and the fee's provenance work either way.
    valuation_fee_anchor_enabled: bool = False
    # Whether transfers completed on TransferEx count as real fees: a player's
    # last transfer, the comparable sales and the anchor. Off while an
    # environment's deals are tests (Railway is a demo environment, and its
    # testers complete deals with real players). Turn on where real clubs
    # transact. Recent Transfers lists them either way.
    transferx_deal_fees_enabled: bool = False


settings = Settings()
