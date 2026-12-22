"""Data bundles for the interactive pages (dashboard, plan view) and the capacity check."""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date
from typing import Any

from planwerk.models import CATEGORY_COLORS, DAY_LONG, MasterData, day_date, hm, week_label
from planwerk.solver import METRICS, sessions_needed


def _maps(md: MasterData):  # noqa: ANN202
    return ({t.id: t for t in md.therapists}, {r.id: r for r in md.rooms},
            {c.id: c for c in md.courses}, {p.id: p for p in md.patients})


def plan_bundle(plan: dict[str, Any]) -> dict[str, Any]:
    """Everything the interactive plan view needs."""
    md = MasterData.from_dict(plan["master"])
    T, R, C, P = _maps(md)
    s = md.settings
    ws = date.fromisoformat(plan["week_start"])
    today = date.today()
    sessions = []
    for x in plan["sessions"]:
        c, t, r = C[x["course"]], T.get(x["therapist"]), R.get(x["room"])
        sessions.append({"id": x["id"], "c": c.id, "n": c.name, "cat": c.category, "col": c.color, "d": x["day"],
                         "s": x["start"], "e": x["end"], "t": x["therapist"], "tn": t.name if t else "?",
                         "r": x["room"], "rn": r.name if r else "?", "p": x["patients"], "cap": x["cap"]})
    used_t = {x["therapist"] for x in plan["sessions"]}
    used_r = {x["room"] for x in plan["sessions"]}
    tmin: dict[str, int] = defaultdict(int)
    rmin: dict[str, int] = defaultdict(int)
    for x in plan["sessions"]:
        tmin[x["therapist"]] += x["end"] - x["start"]
        rmin[x["room"]] += x["end"] - x["start"]
    per_day = (s.day_end - s.day_start - max(0, s.lunch_end - s.lunch_start)) * len(s.days)
    return {
        "title": plan.get("name", ""), "week": week_label(ws), "days": s.days,
        "dayLong": {d: DAY_LONG[d] for d in s.days},
        "dates": {d: day_date(ws, d).strftime("%d.%m.") for d in s.days},
        "today": next((d for d in s.days if day_date(ws, d) == today), ""),
        "start": s.day_start, "end": s.day_end, "lunch": [s.lunch_start, s.lunch_end],
        "therapists": [{"id": t.id, "name": t.name, "role": t.role, "min": tmin[t.id], "max": t.max_minutes}
                       for t in md.therapists if t.id in used_t],
        "rooms": [{"id": r.id, "name": r.name, "cap": r.capacity, "min": rmin[r.id], "max": per_day}
                  for r in md.rooms if r.id in used_r],
        "patients": [{"id": p.id, "name": p.name, "st": p.station} for p in md.patients],
        "courses": [{"id": c.id, "name": c.name, "cat": c.category, "col": c.color} for c in md.courses],
        "cats": {c.category: c.color for c in md.courses},
        "sessions": sessions,
        "metrics": {k: plan["metrics"].get(k, 0) for k in [*METRICS, "score", "sessions", "assigned", "demanded",
                                                            "patients_full", "patients_total"]},
        "unmet": [{"p": P[u["patient"]].name if u["patient"] in P else u["patient"],
                   "c": C[u["course"]].name if u["course"] in C else u["course"],
                   "m": u["missing"], "why": u["reason"]} for u in plan.get("unmet", [])],
    }


def dashboard_bundle(plan: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    """Figures of the active plan plus the history trend."""
    md = MasterData.from_dict(plan["master"])
    T, R, C, P = _maps(md)
    s = md.settings
    m = plan["metrics"]
    hours = list(range(s.day_start // 60, math.ceil(s.day_end / 60)))
    hourly = {}
    for d in s.days:
        pts, ses, staff = [], [], []
        for h in hours:
            a, b = h * 60, h * 60 + 60
            pp = ss = 0.0
            st: set[str] = set()
            for x in plan["sessions"]:
                if x["day"] != d:
                    continue
                ov = max(0, min(b, x["end"]) - max(a, x["start"])) / 60
                if ov > 0:
                    pp += ov * len(x["patients"])
                    ss += ov
                    st.add(x["therapist"])
            pts.append(round(pp, 1))
            ses.append(round(ss, 1))
            staff.append(len(st))
        hourly[d] = {"p": pts, "s": ses, "t": staff}
    tmin: dict[str, int] = defaultdict(int)
    rday: dict[tuple[str, str], int] = defaultdict(int)
    cat_min: dict[str, int] = defaultdict(int)
    given: dict[str, int] = defaultdict(int)
    for x in plan["sessions"]:
        dur = x["end"] - x["start"]
        tmin[x["therapist"]] += dur
        rday[(x["room"], x["day"])] += dur
        cat_min[C[x["course"]].category] += dur * len(x["patients"])
        given[x["course"]] += len(x["patients"])
    day_len = s.day_end - s.day_start - max(0, s.lunch_end - s.lunch_start)
    demand = {c.id: sum(p.prescriptions.get(c.id, 0) for p in md.patients) for c in md.courses}
    unmet = sorted(plan.get("unmet", []), key=lambda u: -u["missing"])
    show_day = next((d for d in s.days if day_date(date.fromisoformat(plan["week_start"]), d) == date.today()), s.days[0])
    today_items = sorted((x for x in plan["sessions"] if x["day"] == show_day), key=lambda x: (x["start"], x["room"]))
    trend = [{"label": h.get("name", ""), "week": h.get("week_start", ""), "score": h.get("score", 0),
              "cov": round(h.get("coverage", 0) * 100, 1), "active": h["id"] == plan["id"]} for h in reversed(history[:14])]
    return {
        "empty": False, "title": plan["name"], "week": week_label(date.fromisoformat(plan["week_start"])),
        "kpi": {"score": m["score"], "coverage": round(m["coverage"] * 100, 1), "sessions": m["sessions"],
                "hours": round(m["patient_minutes"] / 60, 1), "util": round(m["util_avg"] * 100, 1),
                "unmet": m["unmet"], "full": m["patients_full"], "patients": m["patients_total"],
                "staff_h": round(m["staff_minutes"] / 60, 1), "room": round(m["room_util"] * 100, 1),
                "balance": round(m["balance"] * 100), "fill": round(m["fill"] * 100), "compact": round(m["compact"] * 100)},
        "days": s.days, "dayLong": {d: DAY_LONG[d] for d in s.days},
        "hours": [f"{h:02d}" for h in hours], "hourly": hourly, "lunch": [s.lunch_start / 60, s.lunch_end / 60],
        "staff": sorted([{"name": t.name, "role": t.role, "min": tmin.get(t.id, 0), "max": t.max_minutes} for t in md.therapists],
                        key=lambda r: -r["min"] / max(1, r["max"])),
        "rooms": [{"name": r.name, "v": [round(rday.get((r.id, d), 0) / day_len * 100) for d in s.days]}
                  for r in md.rooms if any(rday.get((r.id, d)) for d in s.days)],
        "cats": [{"l": k, "v": v, "c": CATEGORY_COLORS.get(k, "#64748b")} for k, v in sorted(cat_min.items(), key=lambda x: -x[1])],
        "cover": [{"n": c.name, "c": c.color, "need": demand[c.id], "got": given.get(c.id, 0)} for c in md.courses if demand[c.id]],
        "unmet": [{"p": P[u["patient"]].name if u["patient"] in P else u["patient"], "c": C[u["course"]].name if u["course"] in C else "",
                   "m": u["missing"], "why": u["reason"]} for u in unmet[:8]],
        "unmetTotal": len(unmet),
        "trend": trend, "plans": len(history), "sessionsAll": sum(h.get("sessions", 0) for h in history),
        "today": {"day": DAY_LONG[show_day], "items": [{"s": hm(x["start"]), "e": hm(x["end"]), "n": C[x["course"]].name,
                  "col": C[x["course"]].color, "r": R[x["room"]].name if x["room"] in R else "", "t": T[x["therapist"]].name if x["therapist"] in T else "",
                  "p": len(x["patients"]), "cap": x["cap"]} for x in today_items]},
    }


def capacity_rows(md: MasterData) -> list[dict[str, Any]]:
    """Rough demand vs. supply per qualification and room feature (minutes per week)."""
    s = md.settings
    day_len = s.day_end - s.day_start - max(0, s.lunch_end - s.lunch_start)
    by_q: dict[str, int] = defaultdict(int)
    by_f: dict[str, int] = defaultdict(int)
    for c in md.courses:
        need = sessions_needed(md, c) * c.duration
        if need:
            by_q[c.qualification or "ohne Qualifikation"] += need
            by_f[c.room_feature or "beliebiger Raum"] += need
    rows = []
    for q, need in by_q.items():
        supply = sum(min(t.max_minutes, (t.end - t.start) * len([d for d in t.days if d in s.days]))
                     for t in md.therapists if q == "ohne Qualifikation" or q in t.qualifications)
        rows.append({"label": f"Personal · {q}", "need": need, "have": supply})
    for f, need in by_f.items():
        n = len([r for r in md.rooms if f == "beliebiger Raum" or f in r.features])
        rows.append({"label": f"Räume · {f}", "need": need, "have": n * day_len * len(s.days)})
    return sorted(rows, key=lambda r: -(r["need"] / r["have"] if r["have"] else 9))


def data_issues(md: MasterData) -> list[tuple[str, bool]]:
    """Plausibility checklist of the master data."""
    noq = [c.name for c in md.courses if c.qualification and not any(c.qualification in t.qualifications for t in md.therapists)]
    nor = [c.name for c in md.courses if c.room_feature and not any(c.room_feature in r.features for r in md.rooms)]
    courses = {c.id: c for c in md.courses}
    over = [p.name for p in md.patients
            if sum(courses[k].duration * n for k, n in p.prescriptions.items() if k in courses)
            > p.max_minutes_day * len([d for d in p.days if d in md.settings.days])]
    unknown = {k for p in md.patients for k in p.prescriptions if k not in courses}
    return [
        ("Jeder Kurs hat eine qualifizierte Fachkraft" if not noq else f"Ohne Fachkraft: {', '.join(noq[:3])}", not noq),
        ("Jeder Kurs hat einen passenden Raum" if not nor else f"Ohne Raum: {', '.join(nor[:3])}", not nor),
        ("Verordnungen passen in die Tageslimits" if not over else f"{len(over)} Patient:innen über Tageslimit", not over),
        ("Alle Verordnungen verweisen auf Kurse" if not unknown else f"Unbekannte Kurse: {', '.join(sorted(unknown))}", not unknown),
    ]
