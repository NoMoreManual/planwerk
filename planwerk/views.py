"""Pages: Dashboard, Plan erstellen, Wochenplan, Historie, Stammdaten, Einstellungen."""

from __future__ import annotations

import json
import time
from datetime import date, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from planwerk import analytics, demo, exports, solver, ui
from planwerk.models import (CATEGORY_COLORS, DAYS_ALL, STATUSES, Course, MasterData, Patient, Room, Therapist,
                             hm, monday, parse_hm, split_list, week_label)
from planwerk.storage import Store

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
STATUS_DOT = {"Entwurf": "🟣", "Freigegeben": "🟢", "Archiviert": "⚪"}


def navigate(page: str, flash: str = "") -> None:
    st.session_state["nav_request"] = page
    if flash:
        st.session_state["flash"] = flash
    st.rerun()


def _need_data(store: Store, md: MasterData) -> bool:
    if md.patients and md.courses:
        return False
    ui.empty_state("Noch keine Stammdaten", "Lade die Demo-Klinik Dr. Becker am Möhnesee oder pflege Patient:innen, Kurse, "
                   "Personal und Räume unter „Stammdaten“.", "🏥")
    if st.button("Demo-Klinik laden", type="primary", icon=":material/rocket_launch:", key="need_demo"):
        store.save_master(demo.build())
        navigate(st.session_state.get("nav", "Dashboard"), "Demo-Klinik geladen")
    return True


def _plan_label(r: dict[str, Any]) -> str:
    return f"{STATUS_DOT.get(r.get('status'), '•')} {r.get('name')} · {r.get('week_start', '')} · {r.get('score', 0):.0f} Pkt."


# ------------------------------------------------------------------ dashboard
def dashboard(store: Store) -> None:
    md, plans, active = store.load_master(), store.list_plans(), store.active_plan()
    ui.hero("Dashboard", f"{md.settings.clinic}: Auslastung, Abdeckung und offene Bedarfe des aktiven Plans.", "dashboard",
            [(str(len(md.patients)), "Patient:innen"), (str(len(md.therapists)), "Fachkräfte"), (str(len(plans)), "Pläne")])
    if _need_data(store, md):
        return
    if active is None:
        ui.empty_state("Noch kein Plan gespeichert", "Unter „Plan erstellen“ entstehen automatisch mehrere Varianten. Speichere die beste.", "✨")
        if st.button("Jetzt Pläne generieren", type="primary", icon=":material/auto_awesome:"):
            navigate("Plan erstellen")
        return
    ui.strip([("Aktiver Plan", active["name"]), ("Woche", week_label(date.fromisoformat(active["week_start"]))),
              ("Status", active["status"]), ("Strategie", active["strategy"])])
    ui.render("dashboard.html", analytics.dashboard_bundle(active, plans))


# ------------------------------------------------------------------ generate
def generate(store: Store) -> None:
    md, ss = store.load_master(), st.session_state
    ui.hero("Plan erstellen", "Aus Kursen, Verordnungen, Personal und Räumen entstehen automatisch mehrere konfliktfreie Planvarianten.",
            "spark", [(str(md.units), "Einheiten"), (str(len(md.courses)), "Kurse"), (str(len(md.rooms)), "Räume")])
    if _need_data(store, md):
        return
    left, right = st.columns([1.35, 1], gap="large")
    with left, st.container(key="card_setup"):
        st.html('<div class="card-title">Planungsauftrag</div>')
        a, b = st.columns(2)
        week = a.date_input("Woche", value=monday(date.today() + timedelta(days=7)), format="DD.MM.YYYY", key="g_week")
        n = b.slider("Anzahl Varianten", 2, 8, 4, key="g_n")
        strategies = st.pills("Strategien", list(solver.STRATEGIES), selection_mode="multi",
                              default=list(solver.STRATEGIES), key="g_strat") or list(solver.STRATEGIES)
        st.caption(" · ".join(f"**{k}** {v}" for k, v in solver.STRATEGIES.items()))
        with st.expander("Gewichtung der Bewertung", icon=":material/tune:"):
            c1, c2 = st.columns(2)
            weights = {"coverage": c1.slider("Abdeckung der Verordnungen", 0, 100, 50, key="w_cov"),
                       "balance": c2.slider("Faire Auslastung des Personals", 0, 100, 20, key="w_bal"),
                       "fill": c1.slider("Gut gefüllte Gruppen", 0, 100, 15, key="w_fill"),
                       "compact": c2.slider("Wenig Leerlauf für Patient:innen", 0, 100, 15, key="w_comp")}
            seed = st.number_input("Startwert (gleicher Wert = gleiches Ergebnis)", 0, 99_999, 2026, key="g_seed")
        go = st.button("Pläne generieren", type="primary", width="stretch", icon=":material/auto_awesome:")
    with right, st.container(key="card_check"):
        st.html('<div class="card-title">Kapazitäts-Check</div>' + ui.cap_html(analytics.capacity_rows(md))
                + ui.checks_html(analytics.data_issues(md)))
    if go:
        bar = st.progress(0.0, text="Pläne werden berechnet …")
        t0 = time.perf_counter()
        variants = solver.generate(md, n_variants=n, weights=weights, strategies=strategies, seed=int(seed),
                                   week_start=monday(week), progress=lambda f, t: bar.progress(min(1.0, f), text=t))
        bar.empty()
        ss["variants"] = variants
        ss.pop("v_pick", None)
        st.toast(f"{len(variants)} Varianten in {time.perf_counter() - t0:.1f} s berechnet", icon="✅")
    variants = ss.get("variants")
    if not variants:
        return
    pick = st.segmented_control("Variante ansehen", list(range(len(variants))), default=0, key="v_pick",
                                format_func=lambda i: f"{i + 1}. {variants[i]['strategy']} · {variants[i]['score']:.0f}")
    pick = 0 if pick is None or pick >= len(variants) else pick
    st.html(ui.variant_cards_html(variants, pick))
    plan = variants[pick]
    m, conflicts = plan["metrics"], solver.validate(plan)
    ui.strip([("Score", f"{plan['score']:.1f} / 100"), ("Abdeckung", f"{m['coverage'] * 100:.1f} %"),
              ("Sitzungen", str(m["sessions"])), ("Offene Einheiten", str(m["unmet"])),
              ("Regelprüfung", "0 Konflikte ✓" if not conflicts else f"{len(conflicts)} Konflikte")])
    for text in conflicts[:5]:
        st.error(text)
    ui.render("plan.html", analytics.plan_bundle(plan))
    with st.container(key="card_save"):
        st.html('<div class="card-title">Speichern</div>')
        a, b, c = st.columns([2.2, 1, 1.2], vertical_alignment="bottom")
        kw = date.fromisoformat(plan["week_start"]).isocalendar()[1]
        name = a.text_input("Name", value=f"KW {kw} · {plan['strategy']}", key=f"v_name_{plan['id']}")
        status = b.selectbox("Status", STATUSES[:2], key=f"v_status_{plan['id']}")
        if c.button("Plan speichern", type="primary", width="stretch", icon=":material/save:"):
            plan.update(name=name.strip() or plan["name"], status=status)
            store.save_plan(plan)
            ss.pop("variants", None)
            ss["plan_focus"] = plan["id"]
            navigate("Wochenplan", f"„{plan['name']}“ gespeichert")
        if st.button("Alle Varianten als Entwurf speichern", icon=":material/library_add:"):
            for v in variants:
                v["name"] = f"KW {kw} · {v['name']}"
                store.save_plan(v)
            ss.pop("variants", None)
            navigate("Historie", f"{len(variants)} Varianten gespeichert")


# ------------------------------------------------------------------ week plan
@st.cache_data(show_spinner=False, max_entries=24)
def _export(kind: str, plan_id: str, stamp: str, _store: Store) -> bytes:
    plan = _store.load_plan(plan_id)
    if kind == "overview":
        return exports.pdf_overview(plan)
    if kind in ("patient", "therapist"):
        return exports.pdf_people(plan, kind)
    if kind == "xlsx":
        return exports.excel_bytes(plan)
    return exports.csv_bytes(plan)


def week_plan(store: Store) -> None:
    plans, ss = store.list_plans(), st.session_state
    ui.hero("Wochenplan", "Interaktiv je Tag, Raum, Fachkraft oder Patient:in, mit Export als PDF, Excel und CSV.", "calendar",
            [(str(len(plans)), "gespeicherte Pläne"), (str(sum(1 for p in plans if p["status"] == "Freigegeben")), "freigegeben")])
    if not plans:
        ui.empty_state("Noch kein Plan gespeichert", "Erstelle zuerst Varianten unter „Plan erstellen“.", "🗓️")
        if st.button("Zu „Plan erstellen“", type="primary", icon=":material/auto_awesome:"):
            navigate("Plan erstellen")
        return
    ids = [p["id"] for p in plans]
    focus = ss.get("plan_focus") if ss.get("plan_focus") in ids else store.active_id()
    labels = {p["id"]: _plan_label(p) for p in plans}
    pid = st.selectbox("Plan", ids, index=ids.index(focus) if focus in ids else 0, format_func=labels.get)
    ss["plan_focus"] = pid
    plan = store.load_plan(pid)
    m = plan["metrics"]
    ui.strip([("Woche", week_label(date.fromisoformat(plan["week_start"]))), ("Score", f"{plan['score']:.1f}"),
              ("Abdeckung", f"{m['coverage'] * 100:.1f} %"), ("Voll versorgt", f"{m['patients_full']} / {m['patients_total']}"),
              ("Status", plan["status"])])
    ui.render("plan.html", analytics.plan_bundle(plan))
    left, right = st.columns([1.5, 1], gap="large")
    with left, st.container(key="card_export"):
        st.html('<div class="card-title">Export</div>')
        stamp, base = plan.get("updated_at", ""), plan["name"].replace(" ", "_").replace("·", "-")
        a, b, c = st.columns(3)
        a.download_button("Gesamtplan (PDF)", _export("overview", pid, stamp, store), f"{base}_Gesamtplan.pdf", "application/pdf",
                          width="stretch", icon=":material/picture_as_pdf:")
        b.download_button("Patientenpläne (PDF)", _export("patient", pid, stamp, store), f"{base}_Patienten.pdf", "application/pdf",
                          width="stretch", icon=":material/badge:")
        c.download_button("Personalpläne (PDF)", _export("therapist", pid, stamp, store), f"{base}_Personal.pdf", "application/pdf",
                          width="stretch", icon=":material/groups:")
        a.download_button("Excel", _export("xlsx", pid, stamp, store), f"{base}.xlsx", XLSX, width="stretch", icon=":material/table_view:")
        b.download_button("CSV", _export("csv", pid, stamp, store), f"{base}.csv", "text/csv", width="stretch", icon=":material/download:")
    with right, st.container(key="card_status"):
        st.html('<div class="card-title">Status &amp; Notiz</div>')
        status = st.selectbox("Status", STATUSES, index=STATUSES.index(plan["status"]), key=f"st_{pid}")
        note = st.text_area("Notiz", plan.get("note", ""), key=f"note_{pid}", height=80)
        a, b = st.columns(2)
        if a.button("Speichern", type="primary", width="stretch", icon=":material/save:"):
            store.update_plan(pid, status=status, note=note)
            navigate("Wochenplan", "Plan aktualisiert")
        with b.popover("Löschen", icon=":material/delete:", width="stretch"):
            if st.button("Ja, endgültig löschen", type="primary", key=f"del_{pid}"):
                store.delete_plan(pid)
                ss.pop("plan_focus", None)
                navigate("Wochenplan", "Plan gelöscht")


# ------------------------------------------------------------------ history
def history(store: Store) -> None:
    plans, ss = store.list_plans(), st.session_state
    ui.hero("Historie", "Alle gespeicherten Pläne mit Bewertung, Vergleich und Freigabe.", "history",
            [(str(len(plans)), "Pläne")] + [(str(sum(1 for p in plans if p["status"] == s)), s) for s in STATUSES[:2]])
    if not plans:
        ui.empty_state("Noch keine Historie", "Gespeicherte Pläne erscheinen hier mit Score-Verlauf und Vergleich.", "🕓")
        return
    with st.container(key="card_trend"):
        st.html('<div class="card-title">Score-Verlauf · grün = freigegeben</div>' + ui.history_html(list(reversed(plans[:16]))))
    frame = pd.DataFrame(plans)
    view = pd.DataFrame({"Status": [f"{STATUS_DOT.get(s, '')} {s}" for s in frame["status"]], "Name": frame["name"],
                         "Woche": frame["week_start"], "Score": frame["score"], "Abdeckung": frame["coverage"] * 100,
                         "Sitzungen": frame["sessions"], "Offen": frame["unmet"], "Strategie": frame["strategy"],
                         "Erstellt": frame["created_at"].str.replace("T", " ").str[:16]})
    event = st.dataframe(view, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="hist_table",
                         column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f"),
                                        "Abdeckung": st.column_config.NumberColumn(format="%.1f %%")})
    rows = event.selection.rows
    if rows:
        p = plans[rows[0]]
        with st.container(key="card_actions"):
            st.html(f'<div class="card-title">{p["name"]}</div>')
            a, b, c, d = st.columns(4)
            if a.button("Öffnen", type="primary", width="stretch", icon=":material/open_in_new:"):
                ss["plan_focus"] = p["id"]
                navigate("Wochenplan")
            if b.button("Freigeben", width="stretch", icon=":material/verified:"):
                store.update_plan(p["id"], status="Freigegeben")
                navigate("Historie", "Plan freigegeben, er ist jetzt der aktive Plan")
            if c.button("Archivieren", width="stretch", icon=":material/inventory_2:"):
                store.update_plan(p["id"], status="Archiviert")
                navigate("Historie", "Plan archiviert")
            with d.popover("Löschen", icon=":material/delete:", width="stretch"):
                if st.button("Ja, löschen", type="primary", key=f"hdel_{p['id']}"):
                    store.delete_plan(p["id"])
                    navigate("Historie", "Plan gelöscht")
    else:
        st.caption("Zeile anklicken für Öffnen, Freigeben, Archivieren oder Löschen.")
    if len(plans) >= 2:
        with st.container(key="card_compare"):
            st.html('<div class="card-title">Vergleich</div>')
            ids, labels = [p["id"] for p in plans], {p["id"]: _plan_label(p) for p in plans}
            a, b = st.columns(2)
            x = a.selectbox("Plan A", ids, index=0, format_func=labels.get, key="cmp_a")
            y = b.selectbox("Plan B", ids, index=1, format_func=labels.get, key="cmp_b")
            pa, pb = next(p for p in plans if p["id"] == x), next(p for p in plans if p["id"] == y)
            st.html(ui.compare_html(pa, pb))
            st.caption(f"Score A {pa['score']:.1f} · Score B {pb['score']:.1f} · Differenz {pa['score'] - pb['score']:+.1f} Punkte")


# ------------------------------------------------------------------ master data
def _new_id(prefix: str, used: set[str]) -> str:
    i = 1
    while f"{prefix}{i:03d}" in used:
        i += 1
    used.add(f"{prefix}{i:03d}")
    return f"{prefix}{i:03d}"


def _txt(v: Any) -> str:
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def _num(v: Any, default: int) -> int:
    try:
        return default if v is None or pd.isna(v) else int(round(float(v)))
    except (TypeError, ValueError):
        return default


def _save_button(store: Store, md: MasterData, key: str, what: str) -> bool:
    return st.button(f"{what} speichern", type="primary", icon=":material/save:", key=key)


def master_data(store: Store) -> None:
    md = store.load_master()
    ui.hero("Stammdaten", "Patient:innen, Verordnungen, Kurse, Personal und Räume pflegen. Daraus entstehen die Pläne.", "database",
            [(str(len(md.patients)), "Patient:innen"), (str(md.units), "Einheiten"), (str(len(md.therapists)), "Fachkräfte")])
    a, b, c = st.columns([1, 1, 1.4], vertical_alignment="bottom")
    with a.popover("Demo-Klinik laden", icon=":material/rocket_launch:", width="stretch"):
        st.write("Ersetzt alle Stammdaten durch die erfundene Demo-Klinik Dr. Becker am Möhnesee.")
        if st.button("Ja, Demo laden", type="primary"):
            store.save_master(demo.build())
            navigate("Stammdaten", "Demo-Klinik geladen")
    b.download_button("Stammdaten exportieren", json.dumps(md.to_dict(), ensure_ascii=False, indent=1).encode(),
                      "planwerk_stammdaten.json", "application/json", width="stretch", icon=":material/download:")
    up = c.file_uploader("Stammdaten importieren (JSON)", type=["json"], label_visibility="collapsed")
    if up is not None and st.button("Import übernehmen", icon=":material/upload:"):
        store.save_master(MasterData.from_dict(json.loads(up.getvalue())))
        navigate("Stammdaten", "Stammdaten importiert")
    st.html(ui.checks_html(analytics.data_issues(md)))
    tabs = st.tabs(["Patient:innen", "Verordnungen", "Kurse & Therapien", "Personal", "Räume"])
    day_help = f"Kürzel mit Komma, z. B. {', '.join(md.settings.days)}"
    with tabs[0]:
        df = pd.DataFrame([{"ID": p.id, "Name": p.name, "Station": p.station, "Tage": ", ".join(p.days),
                            "Max. Min./Tag": p.max_minutes_day} for p in md.patients], columns=["ID", "Name", "Station", "Tage", "Max. Min./Tag"])
        ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="ed_pat",
                            column_config={"Tage": st.column_config.TextColumn(help=day_help)})
        if _save_button(store, md, "sv_pat", "Patient:innen"):
            old, used, out = {p.id: p for p in md.patients}, {_txt(x) for x in ed["ID"]}, []
            for r in ed.to_dict("records"):
                if not _txt(r["Name"]):
                    continue
                pid = _txt(r["ID"]) or _new_id("P", used)
                out.append(Patient(pid, _txt(r["Name"]), _txt(r["Station"]), [d for d in split_list(r["Tage"]) if d in DAYS_ALL] or list(md.settings.days),
                                   _num(r["Max. Min./Tag"], 240), old[pid].prescriptions if pid in old else {}))
            md.patients = out
            store.save_master(md)
            navigate("Stammdaten", "Patient:innen gespeichert")
    with tabs[1]:
        plab = {p.id: f"{p.id} · {p.name}" for p in md.patients}
        clab = {c.id: f"{c.id} · {c.name}" for c in md.courses}
        df = pd.DataFrame([{"Patient:in": plab[p.id], "Kurs": clab[k], "Einheiten/Woche": n}
                           for p in md.patients for k, n in p.prescriptions.items() if k in clab],
                          columns=["Patient:in", "Kurs", "Einheiten/Woche"])
        ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="ed_rx",
                            column_config={"Patient:in": st.column_config.SelectboxColumn(options=list(plab.values()), required=True),
                                           "Kurs": st.column_config.SelectboxColumn(options=list(clab.values()), required=True),
                                           "Einheiten/Woche": st.column_config.NumberColumn(min_value=1, max_value=14, step=1, default=1)})
        if _save_button(store, md, "sv_rx", "Verordnungen"):
            rx: dict[str, dict[str, int]] = {p.id: {} for p in md.patients}
            for r in ed.to_dict("records"):
                pid, cid = _txt(r["Patient:in"]).split(" · ")[0], _txt(r["Kurs"]).split(" · ")[0]
                if pid in rx and cid in clab:
                    rx[pid][cid] = rx[pid].get(cid, 0) + max(1, _num(r["Einheiten/Woche"], 1))
            for p in md.patients:
                p.prescriptions = rx[p.id]
            store.save_master(md)
            navigate("Stammdaten", "Verordnungen gespeichert")
    with tabs[2]:
        cols = ["ID", "Name", "Kategorie", "Dauer (Min.)", "Max. TN", "Raummerkmal", "Qualifikation", "Frühestens", "Spätestens", "Max. pro Tag"]
        df = pd.DataFrame([{"ID": c.id, "Name": c.name, "Kategorie": c.category, "Dauer (Min.)": c.duration, "Max. TN": c.max_participants,
                            "Raummerkmal": c.room_feature, "Qualifikation": c.qualification, "Frühestens": hm(c.earliest),
                            "Spätestens": hm(c.latest), "Max. pro Tag": c.max_per_day} for c in md.courses], columns=cols)
        ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="ed_course",
                            column_config={"Kategorie": st.column_config.SelectboxColumn(options=list(CATEGORY_COLORS), default="Sonstiges"),
                                           "Max. TN": st.column_config.NumberColumn(help="1 = Einzeltherapie", min_value=1)})
        st.caption("Max. TN = 1 bedeutet Einzeltherapie. Raummerkmal und Qualifikation müssen genauso bei Räumen und Personal stehen.")
        if _save_button(store, md, "sv_course", "Kurse"):
            used, out = {_txt(x) for x in ed["ID"]}, []
            for r in ed.to_dict("records"):
                if not _txt(r["Name"]):
                    continue
                dur = max(5, round(_num(r["Dauer (Min.)"], 45) / 5) * 5)
                out.append(Course(_txt(r["ID"]) or _new_id("K", used), _txt(r["Name"]), _txt(r["Kategorie"]) or "Sonstiges", dur,
                                  max(1, _num(r["Max. TN"], 10)), _txt(r["Raummerkmal"]), _txt(r["Qualifikation"]),
                                  parse_hm(r["Frühestens"], 0), parse_hm(r["Spätestens"], 1440), max(1, _num(r["Max. pro Tag"], 2))))
            md.courses = out
            store.save_master(md)
            navigate("Stammdaten", "Kurse gespeichert")
    with tabs[3]:
        cols = ["ID", "Name", "Rolle", "Qualifikationen", "Tage", "Von", "Bis", "Std./Woche"]
        df = pd.DataFrame([{"ID": t.id, "Name": t.name, "Rolle": t.role, "Qualifikationen": ", ".join(t.qualifications),
                            "Tage": ", ".join(t.days), "Von": hm(t.start), "Bis": hm(t.end), "Std./Woche": t.max_minutes / 60}
                           for t in md.therapists], columns=cols)
        ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="ed_staff",
                            column_config={"Std./Woche": st.column_config.NumberColumn(help="Maximale Therapiezeit pro Woche", format="%.1f"),
                                           "Tage": st.column_config.TextColumn(help=day_help)})
        if _save_button(store, md, "sv_staff", "Personal"):
            used, out = {_txt(x) for x in ed["ID"]}, []
            for r in ed.to_dict("records"):
                if not _txt(r["Name"]):
                    continue
                hours = r["Std./Woche"]
                out.append(Therapist(_txt(r["ID"]) or _new_id("T", used), _txt(r["Name"]), _txt(r["Rolle"]), split_list(r["Qualifikationen"]),
                                     [d for d in split_list(r["Tage"]) if d in DAYS_ALL] or list(md.settings.days),
                                     parse_hm(r["Von"], 480), parse_hm(r["Bis"], 1020),
                                     int(float(hours) * 60) if hours is not None and not pd.isna(hours) else 1800))
            md.therapists = out
            store.save_master(md)
            navigate("Stammdaten", "Personal gespeichert")
    with tabs[4]:
        df = pd.DataFrame([{"ID": r.id, "Name": r.name, "Kapazität": r.capacity, "Merkmale": ", ".join(r.features)} for r in md.rooms],
                          columns=["ID", "Name", "Kapazität", "Merkmale"])
        ed = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key="ed_room")
        if _save_button(store, md, "sv_room", "Räume"):
            used = {_txt(x) for x in ed["ID"]}
            md.rooms = [Room(_txt(r["ID"]) or _new_id("R", used), _txt(r["Name"]), max(1, _num(r["Kapazität"], 10)), split_list(r["Merkmale"]))
                        for r in ed.to_dict("records") if _txt(r["Name"])]
            store.save_master(md)
            navigate("Stammdaten", "Räume gespeichert")


# ------------------------------------------------------------------ settings
def settings_page(store: Store) -> None:
    md = store.load_master()
    s = md.settings
    ui.hero("Einstellungen", "Planungstage, Kernzeiten, Mittagspause, Raster und Puffer zwischen Terminen.", "settings",
            [(f"{hm(s.day_start)}–{hm(s.day_end)}", "Kernzeit"), (str(len(s.days)), "Planungstage")])
    times = [hm(m) for m in range(360, 1321, 15)]
    with st.container(key="card_settings"), st.form("settings", border=False):
        st.html('<div class="card-title">Klinik &amp; Regeln</div>')
        clinic = st.text_input("Name der Klinik", s.clinic)
        days = st.multiselect("Planungstage", DAYS_ALL, default=s.days)
        a, b, c, d = st.columns(4)
        start = a.selectbox("Tagesbeginn", times, index=times.index(hm(s.day_start)) if hm(s.day_start) in times else 8)
        end = b.selectbox("Tagesende", times, index=times.index(hm(s.day_end)) if hm(s.day_end) in times else 44)
        ls = c.selectbox("Mittagspause von", times, index=times.index(hm(s.lunch_start)) if hm(s.lunch_start) in times else 24)
        le = d.selectbox("Mittagspause bis", times, index=times.index(hm(s.lunch_end)) if hm(s.lunch_end) in times else 28)
        a, b = st.columns(2)
        grid = a.select_slider("Startzeiten-Raster (Min.)", [5, 10, 15, 30], value=s.grid if s.grid in (5, 10, 15, 30) else 15)
        buf = b.select_slider("Puffer zwischen Terminen (Min.)", [0, 5, 10, 15], value=s.buffer if s.buffer in (0, 5, 10, 15) else 5)
        if st.form_submit_button("Einstellungen speichern", type="primary", icon=":material/save:"):
            if parse_hm(end, 0) <= parse_hm(start, 0) or not days:
                st.error("Tagesende muss nach dem Tagesbeginn liegen und mindestens ein Tag gewählt sein.")
            else:
                md.settings.clinic, md.settings.days = clinic.strip() or s.clinic, [x for x in DAYS_ALL if x in days]
                md.settings.day_start, md.settings.day_end = parse_hm(start, 480), parse_hm(end, 1050)
                md.settings.lunch_start, md.settings.lunch_end = parse_hm(ls, 720), parse_hm(le, 780)
                md.settings.grid, md.settings.buffer = int(grid), int(buf)
                store.save_master(md)
                navigate("Einstellungen", "Einstellungen gespeichert")
