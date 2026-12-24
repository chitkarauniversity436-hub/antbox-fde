"""Application and account configuration loader."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml
from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

VALID_ACCOUNTS: tuple[str, ...] = ("ALPHA", "BETA", "GAMMA")
CONTRACTUAL_TIMEZONES: dict[str, str] = {
    "ALPHA": "America/Los_Angeles",
    "BETA": "Europe/Berlin",
    "GAMMA": "Asia/Kolkata",
}
APPROVED_REMINDER_TEMPLATES: tuple[str, ...] = (
    "interview_reminder_v1",
    "interview_reminder_v2",
)
REPORTING_WEEK_START = "2026-10-05"
REPORTING_WEEK_END = "2026-11-29"


@dataclass(frozen=True)
class Settings:
    """Runtime settings read exclusively from environment variables."""

    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./antbox.db")
    )
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    data_pack_dir: Path = field(
        default_factory=lambda: Path(os.getenv("DATA_PACK_DIR", str(PROJECT_ROOT / "data" / "antbox_fde_pack")))
    )
    account_config_dir: Path = field(
        default_factory=lambda: Path(os.getenv("ACCOUNT_CONFIG_DIR", str(PROJECT_ROOT / "account_config")))
    )
    llm_enabled: bool = field(
        default_factory=lambda: os.getenv("LLM_ENABLED", "false").lower() in ("1", "true", "yes")
    )
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gemini-2.5-flash"))
    webhook_api_key: str = field(default_factory=lambda: os.getenv("WEBHOOK_API_KEY", ""))


def get_settings() -> Settings:
    return Settings()


def load_account_config(account: str, config_dir: Path | None = None) -> dict[str, Any]:
    """Load a single partner YAML configuration file."""
    code = account.upper()
    if code not in VALID_ACCOUNTS:
        raise ValueError(f"Unknown account: {account!r}")
    base = config_dir or get_settings().account_config_dir
    cfg_path = base / f"{code.lower()}.yaml"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Account config not found: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML structure in {cfg_path}")
    return data


def load_all_account_configs(config_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load all partner YAML configs keyed by uppercase account code."""
    return {acc: load_account_config(acc, config_dir=config_dir) for acc in VALID_ACCOUNTS}


def validate_account_config(cfg: dict[str, Any]) -> list[str]:
    """Return a list of contractual/safety warnings for an account YAML config."""
    issues: list[str] = []
    acc = str(cfg.get("account", "")).upper()
    if acc not in VALID_ACCOUNTS:
        issues.append(f"Invalid account code: {acc!r}")
        return issues

    tz_name = cfg.get("timezone")
    try:
        ZoneInfo(tz_name)
    except Exception:
        issues.append(f"{acc}: invalid timezone {tz_name!r}")
    expected_tz = CONTRACTUAL_TIMEZONES[acc]
    if tz_name != expected_tz:
        issues.append(f"{acc}: timezone {tz_name!r} differs from contractual timezone {expected_tz!r}")

    msgs = cfg.get("messages") or {}
    tpl = msgs.get("reminder_template")
    if tpl and tpl not in APPROVED_REMINDER_TEMPLATES:
        issues.append(
            f"{acc}: reminder_template {tpl!r} is not in approved list {list(APPROVED_REMINDER_TEMPLATES)}"
        )

    elig = cfg.get("eligibility") or {}
    min_score = elig.get("min_sprint_score")
    if acc == "BETA" and min_score is not None and min_score < 60:
        issues.append(f"{acc}: eligibility.min_sprint_score={min_score} is below recommended retention floor (60+)")

    return issues
