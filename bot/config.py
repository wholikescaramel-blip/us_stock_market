"""Settings, read from environment variables (.env locally, GitHub Secrets in the cloud)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

PAPER_BASE_URL = "https://paper-api.alpaca.markets"
DATA_URL = "https://data.alpaca.markets"


def _env(name: str, default: str = "") -> str:
    # An empty variable (e.g. an unset GitHub repo variable) means "use the default".
    return (os.environ.get(name) or "").strip() or default


def _flag(name: str, default: bool = False) -> bool:
    v = _env(name, "1" if default else "0").lower()
    return v in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    alpaca_key_id: str = field(default_factory=lambda: _env("ALPACA_KEY_ID"))
    alpaca_secret_key: str = field(default_factory=lambda: _env("ALPACA_SECRET_KEY"))
    alpaca_base_url: str = field(default_factory=lambda: _env("ALPACA_BASE_URL", PAPER_BASE_URL))
    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY"))
    gemini_triage_model: str = field(default_factory=lambda: _env("GEMINI_TRIAGE_MODEL", "gemini-3.5-flash-lite"))
    gemini_decide_model: str = field(default_factory=lambda: _env("GEMINI_DECIDE_MODEL", "gemini-3.5-flash"))
    gemini_fallback_model: str = field(default_factory=lambda: _env("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"))
    # Extra free-tier models tried when the main ones are busy (503) or out of quota (429). Each Gemini
    # model has its own free quota, so a longer chain means fewer runs with nothing screened.
    gemini_extra_models: str = field(default_factory=lambda: _env(
        "GEMINI_EXTRA_MODELS", "gemini-3.1-flash-lite,gemini-3.1-flash-lite-preview"))
    llm_daily_call_budget: int = field(default_factory=lambda: int(_env("LLM_DAILY_CALL_BUDGET", "220")))
    mail_address: str = field(default_factory=lambda: _env("GMAIL_ADDRESS"))
    mail_app_password: str = field(default_factory=lambda: _env("GMAIL_APP_PASSWORD"))
    report_to: str = field(default_factory=lambda: _env("REPORT_TO", "squad_1@pg27.mesaschool.co").lower())
    inbox_since: str = field(default_factory=lambda: _env("INBOX_SINCE"))  # YYYY-MM-DD; older mail is ignored
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL"))
    dashboard_url: str = field(default_factory=lambda: _env("DASHBOARD_URL") or "https://anchorline-pilot-lemon.vercel.app/karthik")
    # SEC asks automated clients to name themselves with a contact email, or it refuses the request.
    # By default that is the pilot's own mailbox (the address the bot sends from and reads).
    sec_user_agent: str = field(
        default_factory=lambda: _env("SEC_USER_AGENT", f"Anchorline Pilot {_env('GMAIL_ADDRESS')}".strip())
    )
    dry_run: bool = field(default_factory=lambda: _flag("DRY_RUN", False))

    @property
    def email_enabled(self) -> bool:
        return bool(self.mail_address and self.mail_app_password)

    def check(self) -> None:
        missing = [
            n for n, v in [
                ("ALPACA_KEY_ID", self.alpaca_key_id),
                ("ALPACA_SECRET_KEY", self.alpaca_secret_key),
                ("GEMINI_API_KEY", self.gemini_api_key),
                ("DATABASE_URL", self.database_url),
            ] if not v
        ]
        if missing:
            raise SystemExit(f"Missing settings: {', '.join(missing)}")
        # The brief forbids live trading: refuse anything but the paper endpoint.
        if self.alpaca_base_url.rstrip("/").removesuffix("/v2") != PAPER_BASE_URL:
            raise SystemExit("ALPACA_BASE_URL must be the paper endpoint. Live trading is not allowed.")


settings = Settings()
