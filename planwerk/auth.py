"""Password login (PBKDF2), lockout after failed attempts and session expiry."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

import streamlit as st

from planwerk import ui
from planwerk.config import AuthSettings

ALGORITHM = "pbkdf2_sha256"


def hash_password(password: str, iterations: int = 600_000) -> str:
    """Hash a password as ``pbkdf2_sha256$<iterations>$<salt>$<hex>``."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations).hex()
    return f"{ALGORITHM}${iterations}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time password check."""
    try:
        algorithm, iterations, salt, expected = stored.split("$")
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations)).hex()
    except ValueError:
        return False
    return algorithm == ALGORITHM and hmac.compare_digest(digest, expected)


@st.cache_resource
def _attempts() -> dict[str, float]:
    return {"fail": 0.0, "until": 0.0}


def is_authenticated(cfg: AuthSettings) -> bool:
    """True if login is disabled or the session is valid."""
    if not cfg.enabled:
        return True
    stamp = st.session_state.get("auth_ts")
    if stamp and time.time() - stamp <= cfg.session_hours * 3600:
        return True
    st.session_state.pop("auth_ts", None)
    return False


def login_screen(cfg: AuthSettings) -> None:
    """Render the login form."""
    st.html(f'<div class="nmm-login">{ui.logo(56, sub="Planwerk", word_size=28)}'
            '<h1>Nie wieder <em>manuell</em> Pläne puzzeln.</h1>'
            '<p>Kurse, Therapien, Personal und Räume: Planwerk erstellt automatisch konfliktfreie Wochenpläne.</p></div>')
    with st.container(key="loginbox"):
        state = _attempts()
        wait = int(state["until"] - time.time())
        with st.form("login", border=False):
            user = st.text_input("Benutzername", autocomplete="username")
            pwd = st.text_input("Passwort", type="password", autocomplete="current-password")
            ok = st.form_submit_button("Anmelden", type="primary", width="stretch", disabled=wait > 0)
        if wait > 0:
            st.warning(f"Zu viele Versuche. Bitte in {wait} s erneut versuchen.")
            return
        if not ok:
            return
        if hmac.compare_digest(user.encode(), cfg.username.encode()) and verify_password(pwd, cfg.password_hash):
            state["fail"] = 0
            st.session_state["auth_ts"] = time.time()
            st.rerun()
        state["fail"] += 1
        time.sleep(1)
        if state["fail"] >= 5:
            state.update(fail=0, until=time.time() + 300)
        st.error("Benutzername oder Passwort stimmt nicht.")
