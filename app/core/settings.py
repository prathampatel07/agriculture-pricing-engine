import os
from dataclasses import dataclass
from pathlib import Path

from app.core.config_loader import DEFAULT_CONFIG_PATH, PROJECT_ROOT

DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "pricing_engine.db"
DEFAULT_DATABASE_URL = f"sqlite:///{DEFAULT_DATABASE_PATH.as_posix()}"
DEFAULT_RETENTION_YEARS = 7


@dataclass(frozen=True)
class Settings:
    """Runtime settings sourced from environment variables with safe defaults."""

    app_name: str = "Agriculture Pricing Engine"
    app_version: str = "1.0.0"
    pricing_config_path: Path = DEFAULT_CONFIG_PATH
    database_url: str = DEFAULT_DATABASE_URL
    retention_years: int = DEFAULT_RETENTION_YEARS


def _resolve_config_path(raw_path: str | None) -> Path:
    if not raw_path or not raw_path.strip():
        return DEFAULT_CONFIG_PATH

    candidate = Path(raw_path.strip())
    if candidate.is_absolute():
        return candidate

    cwd_candidate = Path.cwd() / candidate
    if cwd_candidate.exists():
        return cwd_candidate.resolve()

    return (PROJECT_ROOT / candidate).resolve()


def _resolve_retention_years(raw_value: str | None) -> int:
    if not raw_value or not raw_value.strip():
        return DEFAULT_RETENTION_YEARS

    years = int(raw_value.strip())
    if years <= 0:
        raise ValueError("RETENTION_YEARS must be a positive integer.")
    return years


def load_settings() -> Settings:
    """Build application settings from current environment variables."""

    return Settings(
        pricing_config_path=_resolve_config_path(
            os.getenv("PRICING_CONFIG_PATH")
        ),
        database_url=(
            os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL).strip()
            or DEFAULT_DATABASE_URL
        ),
        retention_years=_resolve_retention_years(
            os.getenv("RETENTION_YEARS")
        ),
    )
