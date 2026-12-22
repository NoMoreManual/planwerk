"""Settings from Streamlit secrets or environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AuthSettings:
    """Login data. Without username and hash the app runs without login."""

    username: str = ""
    password_hash: str = ""
    session_hours: float = 8.0

    @property
    def enabled(self) -> bool:
        """bool: Login is configured."""
        return bool(self.username and self.password_hash)


@dataclass(frozen=True)
class AppSettings:
    """All runtime settings."""

    auth: AuthSettings
    data_dir: Path


def _secret(section: str, key: str) -> str:
    try:
        import streamlit as st

        return str(st.secrets.get(section, {}).get(key, "") or "")
    except Exception:  # noqa: BLE001 - no secrets file is fine
        return ""


def load_settings() -> AppSettings:
    """Read settings (environment variables win over secrets)."""
    auth = AuthSettings(
        username=os.environ.get("AUTH_USERNAME") or _secret("auth", "username"),
        password_hash=os.environ.get("AUTH_PASSWORD_HASH") or _secret("auth", "password_hash"),
        session_hours=float(os.environ.get("AUTH_SESSION_HOURS") or _secret("auth", "session_hours") or 8),
    )
    return AppSettings(auth, Path(os.environ.get("PLANWERK_DATA") or _secret("app", "data_dir") or "data"))
