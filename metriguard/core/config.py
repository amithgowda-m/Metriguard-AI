"""Application configuration.

Resolution order for every setting (first hit wins):

1. ``st.secrets``   - Streamlit Community Cloud / ``.streamlit/secrets.toml``
2. ``os.environ``   - shell environment
3. ``.env`` file    - local development convenience
4. hard-coded default

This ordering lets the exact same code run locally (``.env``) and on
Streamlit Cloud (Secrets UI) with no branching at the call site.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

# Repo root = two levels up from this file (metriguard/core/config.py)
ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
EXPORT_DIR = DATA_DIR / "exports"
LEGAL_DIR = ROOT_DIR / "legal"

APP_NAME = "MetriGuard AI"
APP_TAGLINE = "Legal Metrology Compliance Inspector"
APP_VERSION = "1.0.0"
RULESET_VERSION = "LMPC-2011.2021.10.31"


def _load_dotenv_once() -> None:
    """Load .env into os.environ without clobbering real environment vars."""
    try:
        from dotenv import load_dotenv
    except ImportError:  # pragma: no cover - dotenv is an install dep
        return
    load_dotenv(ROOT_DIR / ".env", override=False)


def _from_secrets(key: str) -> str | None:
    """Read a key from st.secrets, tolerating every failure mode.

    Streamlit raises (rather than returning None) when no secrets file exists,
    and this module is imported by non-Streamlit contexts such as pytest and
    the CLI seeder, so every access is defensive.
    """
    try:
        import streamlit as st

        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        return None
    return None


def get_setting(key: str, default: str = "") -> str:
    """Fetch a single setting using the documented resolution order."""
    value = _from_secrets(key)
    if value not in (None, ""):
        return value
    return os.environ.get(key, default)


def _get_bool(key: str, default: bool = False) -> bool:
    raw = get_setting(key, str(default)).strip().lower()
    return raw in {"1", "true", "yes", "on"}


def _get_int(key: str, default: int) -> int:
    try:
        return int(float(get_setting(key, str(default))))
    except (TypeError, ValueError):
        return default


def _get_float(key: str, default: float) -> float:
    try:
        return float(get_setting(key, str(default)))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    """Immutable resolved application settings."""

    app_env: str = "local"
    database_url: str = "sqlite:///data/metriguard.db"
    log_level: str = "INFO"

    # Custom ML field-retrieval assist (runs locally, no external API required)
    provider: str = "custom_ml"
    model: str = "CustomML-FieldRetriever-v1"
    gemini_api_key: str = ""

    # Uploads
    max_upload_mb: int = 10
    allowed_image_types: tuple[str, ...] = ("jpg", "jpeg", "png", "webp", "bmp")

    # OCR
    ocr_min_confidence: float = 0.50
    ocr_max_side_px: int = 1600
    #: Default OCR engine: "custom" (trained from scratch) or "rapidocr" (optional).
    ocr_engine: str = "custom"
    #: Apply domain-lexicon post-correction to OCR output.
    ocr_correction: bool = True
    #: Below this text-plausibility the OCR is treated as unreliable and the
    #: inspection is marked inconclusive instead of non-compliant.
    ocr_plausibility_min: float = 0.45

    # Demo
    seed_demo_data: bool = True

    @property
    def llm_enabled(self) -> bool:
        """True when the local custom ML field retriever is enabled."""
        return self.provider.lower() in {"custom_ml", "local"}

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Resolve settings once per process."""
    _load_dotenv_once()

    raw_types = get_setting("ALLOWED_IMAGE_TYPES", "jpg,jpeg,png,webp,bmp")
    types = tuple(t.strip().lower() for t in raw_types.split(",") if t.strip())

    return Settings(
        app_env=get_setting("APP_ENV", "local"),
        database_url=get_setting("DATABASE_URL", "sqlite:///data/metriguard.db"),
        log_level=get_setting("LOG_LEVEL", "INFO").upper(),
        provider=get_setting("PROVIDER", "custom_ml"),
        model=get_setting("MODEL", "CustomML-FieldRetriever-v1"),
        gemini_api_key=get_setting("GEMINI_API_KEY", ""),
        max_upload_mb=_get_int("MAX_UPLOAD_MB", 10),
        allowed_image_types=types or ("jpg", "jpeg", "png"),
        ocr_min_confidence=_get_float("OCR_MIN_CONFIDENCE", 0.50),
        ocr_max_side_px=_get_int("OCR_MAX_SIDE_PX", 1600),
        ocr_engine=get_setting("OCR_ENGINE", "custom").strip().lower() or "custom",
        ocr_correction=_get_bool("OCR_CORRECTION", True),
        ocr_plausibility_min=_get_float("OCR_PLAUSIBILITY_MIN", 0.45),
        seed_demo_data=_get_bool("SEED_DEMO_DATA", True),
    )


def ensure_directories() -> None:
    """Create the writable directories the app expects. Idempotent."""
    for d in (DATA_DIR, UPLOAD_DIR, EXPORT_DIR):
        d.mkdir(parents=True, exist_ok=True)
