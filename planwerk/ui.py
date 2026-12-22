"""Design helpers: theme, logo, hero banners, cards and embedded interactive pages."""

from __future__ import annotations

import base64
import json
from html import escape
from pathlib import Path
from typing import Any

import streamlit as st

from planwerk import __version__
from planwerk.solver import METRICS

ASSETS = Path(__file__).parent / "assets"
BRAND, APP = "NoMoreManual", "Planwerk"
CLAIM = "Nie wieder manuell Therapiepläne puzzeln."

ICONS = {
    "dashboard": '<rect x="3" y="3" width="7" height="9" rx="1.8"/><rect x="14" y="3" width="7" height="5" rx="1.8"/><rect x="14" y="12" width="7" height="9" rx="1.8"/><rect x="3" y="16" width="7" height="5" rx="1.8"/>',
    "spark": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>',
    "calendar": '<rect x="3" y="5" width="18" height="16" rx="2.5"/><path d="M8 3v4M16 3v4M3 10h18"/><path d="M8 14h3M8 17.5h6"/>',
    "history": '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/><path d="M12 8v4l3 2"/>',
    "database": '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6"/><path d="M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>',
    "settings": '<path d="M4 7h10M18 7h2M4 17h2M10 17h10"/><circle cx="16" cy="7" r="2"/><circle cx="8" cy="17" r="2"/>',
}

LOGO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#4f46e5"/><stop offset=".6" stop-color="#2563eb"/><stop offset="1" stop-color="#06b6d4"/></linearGradient></defs>'
        '<rect width="48" height="48" rx="14" fill="url(#g)"/><rect x="11.5" y="14" width="25" height="22" rx="4.5" fill="none" stroke="#fff" stroke-width="3"/>'
        '<path d="M11.5 21h25" stroke="#fff" stroke-width="3"/><path d="M18 10.5v6M30 10.5v6" stroke="#fff" stroke-width="3" stroke-linecap="round"/>'
        '<path d="M18.5 28.4l3.4 3.3 6.6-6.9" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def asset(name: str) -> str:
    """Read a text asset."""
    return (ASSETS / name).read_text(encoding="utf-8")


def _uri(svg: str) -> str:
    return 'url("data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode() + '")'


def _generated_css() -> str:
    rules = [f":root{{--logo:{_uri(LOGO)}}}"]
    for name, inner in ICONS.items():
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" stroke-width="2" '
               f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>')
        rules.append(f".ico-{name}{{--m:{_uri(svg)}}}")
    return "\n".join(rules)


def icon(name: str) -> str:
    return f'<i class="ico ico-{name}" aria-hidden="true"></i>'


def logo(size: int = 38, dark: bool = False, sub: str = "", word_size: int = 19) -> str:
    """Return the brand mark with wordmark."""
    small = f"<small>{escape(sub)}</small>" if sub else ""
    return (f'<span class="nmm-logo{" dark" if dark else ""}" style="--s:{size}px;--fs:{word_size}px">'
            f'<span class="nmm-mark"></span><span class="nmm-word"><span>No<em>More</em><i>Manual</i></span>{small}</span></span>')


def inject_css() -> None:
    st.html(f"<style>{asset('theme.css')}\n{_generated_css()}</style>")


def install_runtime() -> None:
    """Brand pill top right and the count-up script."""
    with st.container(key="nmm_pill"):
        st.html(f'<div class="nmm-pill">{logo(28, word_size=14)}<span class="tag">{APP}</span></div>')
    with st.container(key="nmm_rt"):
        st.html(f"<script>{asset('fx.js')}</script>", unsafe_allow_javascript=True)


def hero(title: str, subtitle: str, icon_name: str, chips: list[tuple[str, str]] | None = None) -> None:
    chip_html = "".join(f'<span class="chip" style="--i:{i}"><b>{escape(v)}</b>{escape(k)}</span>' for i, (v, k) in enumerate(chips or []))
    st.html('<div class="hero"><i class="b b1"></i><i class="b b2"></i><i class="b b3"></i><div class="grid"></div>'
            f'<div class="hero-in"><div class="hero-ico">{icon(icon_name)}</div><div class="hero-txt">'
            f'<div class="kick"><span class="dot"></span>{BRAND} · {APP}</div><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>'
            f'<div class="hero-chips">{chip_html}</div></div></div>')


def strip(items: list[tuple[str, str]]) -> None:
    st.html('<div class="strip">' + "".join(f'<div class="s" style="--i:{i}"><span>{escape(a)}</span><b title="{escape(b)}">{escape(b)}</b></div>'
                                            for i, (a, b) in enumerate(items)) + "</div>")


def empty_state(title: str, text: str, glyph: str = "🗓️") -> None:
    st.html(f'<div class="empty-card"><span class="big">{glyph}</span><b>{escape(title)}</b>{escape(text)}</div>')


def footer() -> None:
    st.html(f'<div class="nmm-footer"><span class="claim">{logo(22, word_size=14)}<span>{escape(CLAIM)}</span></span>'
            f'<span>{APP} <b>v{__version__}</b> · automatische Kurs- und Therapiepläne · entwickelt von <b>Dr.-Ing. Diyar Altinses</b></span></div>')


def sidebar_brand() -> None:
    st.html(f'<div class="nmm-side-brand">{logo(42, dark=True, sub=APP, word_size=21)}</div><div class="nmm-nav-label">Navigation</div>')


def sidebar_status(rows: list[tuple[str, str, str]], note: str) -> None:
    body = "".join(f'<div class="r"><span><i class="d" style="--c:{c}"></i>{escape(a)}</span><b>{escape(b)}</b></div>' for a, b, c in rows)
    st.html(f'<div class="nmm-side-card"><div class="t">Live</div>{body}</div><div class="nmm-side-foot">{note}</div>')


def embed(name: str, bundle: dict[str, Any]) -> str:
    """Build a complete interactive page (base CSS + data)."""
    data = json.dumps(bundle, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
    return (asset(name).replace("/*__BASE__*/", asset("base.css"))
            .replace("__MARK__", LOGO.replace('id="g"', 'id="lg"').replace("url(#g)", "url(#lg)")).replace("__DATA__", data))


def render(name: str, bundle: dict[str, Any], height: int | str = "content") -> None:
    st.iframe(embed(name, bundle), width="stretch", height=height)


def ring_html(percent: float, title: str, text: str) -> str:
    p = max(0, min(100, round(percent)))
    color = "#10b981" if p >= 85 else ("#4f46e5" if p >= 65 else "#f59e0b")
    return (f'<div class="ringbox"><div class="ring" style="--p:{p};--c:{color}"><b>{p}</b></div>'
            f'<div class="tx"><b>{escape(title)}</b><span>{escape(text)}</span></div></div>')


def checks_html(items: list[tuple[str, bool]]) -> str:
    return '<ul class="checks">' + "".join(f'<li class="{"" if ok else "no"}" style="--i:{i}"><i>{"✓" if ok else "!"}</i>{escape(t)}</li>'
                                           for i, (t, ok) in enumerate(items)) + "</ul>"


def _bar(label: str, value: float, i: int, c1: str = "#4f46e5", c2: str = "#0ea5e9") -> str:
    pct = max(0.0, min(100.0, value * 100))
    return (f'<div class="mb"><div class="t"><span>{escape(label)}</span><b>{pct:.0f} %</b></div>'
            f'<div class="tr"><i style="width:{pct:.1f}%;--i:{i};--c1:{c1};--c2:{c2}"></i></div></div>')


def variant_cards_html(plans: list[dict[str, Any]], chosen: int) -> str:
    cards = []
    for i, p in enumerate(plans):
        m = p["metrics"]
        cls = "vcard" + (" best" if i == 0 else "") + (" on" if i == chosen else "")
        bars = "".join(_bar(lab, m[k], i) for k, lab in METRICS.items())
        cards.append(f'<div class="{cls}" style="--i:{i}"><span class="rk">{"BESTE" if i == 0 else f"#{i + 1}"}</span>'
                     f'<h4>{escape(p["name"])}</h4><div class="st">{m["sessions"]} Sitzungen · {m["unmet"]} offen · {p["runtime_ms"]} ms</div>'
                     f'{ring_html(p["score"], "Gesamtscore", f"{m["patients_full"]} von {m["patients_total"]} voll versorgt")}{bars}</div>')
    return f'<div class="vgrid">{"".join(cards)}</div>'


def cap_html(rows: list[dict[str, Any]]) -> str:
    out = []
    for i, r in enumerate(rows):
        ratio = r["need"] / r["have"] if r["have"] else 2
        color = "#10b981" if ratio < .7 else ("#f59e0b" if ratio < .9 else "#f43f5e")
        text = f'{r["need"] / 60:.0f} von {r["have"] / 60:.0f} Std. · {ratio * 100:.0f} %' if r["have"] else "keine Kapazität"
        out.append(f'<div class="it"><div class="t"><span>{escape(r["label"])}</span><b>{text}</b></div>'
                   f'<div class="tr"><i style="width:{min(100, ratio * 100):.0f}%;--c:{color};--i:{i}"></i></div></div>')
    return f'<div class="cap">{"".join(out)}</div>'


def history_html(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    top = max(r.get("score", 0) for r in rows) or 1
    cols = []
    for i, r in enumerate(rows):
        c = ("#10b981", "#14b8a6") if r.get("status") == "Freigegeben" else (("#94a3b8", "#cbd5e1") if r.get("status") == "Archiviert" else ("#4f46e5", "#0ea5e9"))
        cols.append(f'<div class="c" title="{escape(r.get("name", ""))}"><b>{r.get("score", 0):.0f}</b>'
                    f'<i style="height:{max(6, r.get("score", 0) / top * 150):.0f}px;--c1:{c[0]};--c2:{c[1]};--i:{i}"></i>'
                    f'<span>{escape(r.get("week_start", "")[5:].replace("-", "."))}</span></div>')
    return f'<div class="hcols">{"".join(cols)}</div>'


def compare_html(a: dict[str, Any], b: dict[str, Any]) -> str:
    out = []
    for i, (k, lab) in enumerate(METRICS.items()):
        out.append(f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:1rem">{_bar(f"{lab} · A", a.get(k, 0), i)}'
                   f'{_bar(f"{lab} · B", b.get(k, 0), i, "#14b8a6", "#22c55e")}</div>')
    return "".join(out)
