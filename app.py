"""Planwerk: Streamlit entry point (login, navigation, routing)."""

from __future__ import annotations

import streamlit as st

from planwerk import auth, ui, views
from planwerk.config import load_settings
from planwerk.storage import Store

PAGES = {
    "Dashboard": ("space_dashboard", views.dashboard),
    "Plan erstellen": ("auto_awesome", views.generate),
    "Wochenplan": ("calendar_month", views.week_plan),
    "Historie": ("history", views.history),
    "Stammdaten": ("database", views.master_data),
    "Einstellungen": ("tune", views.settings_page),
}


@st.cache_resource
def get_store(path: str) -> Store:
    return Store(path)


def main() -> None:
    st.set_page_config(page_title="Planwerk · NoMoreManual", page_icon="🗓️", layout="wide")
    ui.inject_css()
    ui.install_runtime()
    cfg = load_settings()
    if not auth.is_authenticated(cfg.auth):
        auth.login_screen(cfg.auth)
        st.stop()
    if "nav_request" in st.session_state:
        st.session_state["nav"] = st.session_state.pop("nav_request")
    if "flash" in st.session_state:
        st.toast(st.session_state.pop("flash"), icon="✅")
    store = get_store(str(cfg.data_dir))
    with st.sidebar:
        ui.sidebar_brand()
        page = st.radio("Navigation", list(PAGES), key="nav", label_visibility="collapsed",
                        format_func=lambda p: f":material/{PAGES[p][0]}:  {p}")
        md, plans, active = store.load_master(), store.list_plans(), store.active_id()
        act = next((p for p in plans if p["id"] == active), None)
        ui.sidebar_status([("Patient:innen", str(len(md.patients)), "#0ea5e9"), ("Fachkräfte", str(len(md.therapists)), "#14b8a6"),
                           ("Pläne", str(len(plans)), "#8b5cf6"), ("Aktiver Score", f"{act['score']:.0f}" if act else "–", "#10b981")],
                          "Login aktiv" if cfg.auth.enabled else "Ohne Login (siehe README)")
        if cfg.auth.enabled and st.button("Abmelden", width="stretch", icon=":material/logout:"):
            st.session_state.clear()
            st.rerun()
    PAGES[page][1](store)
    ui.footer()


main()
