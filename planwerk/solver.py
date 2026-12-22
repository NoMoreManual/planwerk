"""Automatic generation of conflict-free weekly plans (randomised greedy, multi-start)."""

from __future__ import annotations

import hashlib
import math
import random
import time
import uuid
from collections import defaultdict
from collections.abc import Callable
from datetime import date
from statistics import mean, pstdev
from typing import Any

from planwerk.models import STEP, Course, MasterData, Patient, monday, now_iso

STRATEGIES: dict[str, str] = {
    "Ausgewogen": "verteilt Termine gleichmäßig über Tage und Personal",
    "Kompakt": "bündelt Termine, wenig Leerlauf für Patient:innen und Personal",
    "Vormittags": "plant Therapien bevorzugt früh am Tag",
}
DEFAULT_WEIGHTS: dict[str, int] = {"coverage": 50, "balance": 20, "fill": 15, "compact": 15}
METRICS: dict[str, str] = {"coverage": "Abdeckung", "balance": "Faire Auslastung", "fill": "Gruppenfüllung",
                           "compact": "Wenig Leerlauf"}


def _mask(start: int, end: int) -> int:
    a, b = start // STEP, -(-end // STEP)
    return ((1 << (b - a)) - 1) << a if b > a else 0


def sessions_needed(md: MasterData, c: Course) -> int:
    """Number of sessions a course needs per week to cover all prescriptions."""
    demand = [p.prescriptions.get(c.id, 0) for p in md.patients if p.prescriptions.get(c.id, 0) > 0]
    if not demand:
        return 0
    if c.individual:
        return sum(demand)
    caps = [r.capacity for r in md.rooms if not c.room_feature or c.room_feature in r.features]
    cap = max(1, min(c.max_participants, max(caps) if caps else c.max_participants))
    n = max(max(demand), math.ceil(sum(demand) / cap))
    return min(n, len(md.settings.days) * max(1, c.max_per_day))


class _Builder:
    """One randomised construction run."""

    def __init__(self, md: MasterData, strategy: str, seed: int) -> None:
        self.md, self.s, self.strategy = md, md.settings, strategy
        self.rng = random.Random(seed)
        self.days = list(self.s.days)
        blocked = ((1 << (24 * 60 // STEP)) - 1) ^ _mask(self.s.day_start, self.s.day_end)
        if self.s.lunch_end > self.s.lunch_start:
            blocked |= _mask(self.s.lunch_start, self.s.lunch_end)
        self.blocked, self.buf = blocked, max(0, int(self.s.buffer))
        self.pat = {p.id: p for p in md.patients}
        self.t_busy = {t.id: dict.fromkeys(self.days, 0) for t in md.therapists}
        self.r_busy = {r.id: dict.fromkeys(self.days, 0) for r in md.rooms}
        self.p_busy = {p.id: dict.fromkeys(self.days, 0) for p in md.patients}
        self.p_min = {p.id: dict.fromkeys(self.days, 0) for p in md.patients}
        self.t_min = dict.fromkeys(self.t_busy, 0)
        self.quals = {c.id: [t for t in md.therapists if not c.qualification or c.qualification in t.qualifications]
                      for c in md.courses}
        self.rooms: dict[str, list] = {}
        for c in md.courses:
            fit = [r for r in md.rooms if not c.room_feature or c.room_feature in r.features]
            if not c.individual:
                fit = [r for r in fit if r.capacity >= 2]
            big = sorted([r for r in fit if r.capacity >= c.max_participants], key=lambda r: r.capacity)
            small = sorted([r for r in fit if r.capacity < c.max_participants], key=lambda r: -r.capacity)
            self.rooms[c.id] = big + small
        self.sessions: list[dict[str, Any]] = []
        self.used: dict[tuple[str, str], set[str]] = defaultdict(set)
        self.pref: dict[tuple[str, str], str] = {}
        self.missing: dict[tuple[str, str], int] = defaultdict(int)
        self.reason: dict[tuple[str, str], str] = {}
        self._starts: dict[str, list[int]] = {}

    # ------------------------------------------------------------ helpers
    def starts(self, c: Course) -> list[int]:
        if c.id not in self._starts:
            g = max(STEP, int(self.s.grid))
            lo, hi = max(self.s.day_start, c.earliest), min(self.s.day_end, c.latest)
            s = lo + (-(lo - self.s.day_start)) % g
            out = []
            while s + c.duration <= hi:
                if not _mask(s, s + c.duration) & self.blocked:
                    out.append(s)
                s += g
            self._starts[c.id] = out
        return self._starts[c.id]

    def t_ok(self, t, d: str, s: int, e: int) -> bool:  # noqa: ANN001
        if d not in t.days or s < t.start or e > t.end or self.t_min[t.id] + (e - s) > t.max_minutes:
            return False
        return not self.t_busy[t.id][d] & _mask(s, e + self.buf)

    def room_free(self, c: Course, d: str, s: int, e: int):  # noqa: ANN201
        m = _mask(s, e + self.buf)
        return next((r for r in self.rooms[c.id] if not self.r_busy[r.id][d] & m), None)

    def adj(self, busy: int, s: int, e: int) -> int:
        near = _mask(max(0, s - 20), s) | _mask(e + self.buf, e + self.buf + 20)
        return 1 if busy & near else 0

    def time_pen(self, s: int) -> float:
        return (s - self.s.day_start) / 60 * 2.5 if self.strategy == "Vormittags" else 0.0

    def day_allowed(self, p: Patient, c: Course, d: str) -> bool:
        avail = [x for x in self.days if x in p.days]
        used = self.used[(p.id, c.id)]
        return d in p.days and not (d in used and len(used) < len(avail))

    def add(self, c: Course, d: str, s: int, t, r, pts: list[Patient]) -> dict[str, Any]:  # noqa: ANN001
        e, m = s + c.duration, _mask(s, s + c.duration + self.buf)
        self.t_busy[t.id][d] |= m
        self.r_busy[r.id][d] |= m
        self.t_min[t.id] += c.duration
        x = {"id": "", "course": c.id, "day": d, "start": s, "end": e, "therapist": t.id, "room": r.id,
             "cap": max(1, min(c.max_participants, r.capacity)), "patients": []}
        self.sessions.append(x)
        for p in pts:
            self.join(x, p, c)
        return x

    def join(self, x: dict[str, Any], p: Patient, c: Course) -> None:
        x["patients"].append(p.id)
        self.p_busy[p.id][x["day"]] |= _mask(x["start"], x["end"] + self.buf)
        self.p_min[p.id][x["day"]] += c.duration
        self.used[(p.id, c.id)].add(x["day"])

    # ------------------------------------------------------------ group courses
    def place_group(self, c: Course, need: list[Patient] | None = None) -> dict[str, Any] | None:
        per_day: dict[str, int] = defaultdict(int)
        for x in self.sessions:
            if x["course"] == c.id:
                per_day[x["day"]] += 1
        best = None
        for d in self.days:
            if per_day[d] >= c.max_per_day:
                continue
            for s in self.starts(c):
                e = s + c.duration
                r = self.room_free(c, d, s, e)
                if r is None:
                    continue
                free = 0
                if need:
                    m = _mask(s, e + self.buf)
                    free = sum(1 for p in need if self.day_allowed(p, c, d) and not self.p_busy[p.id][d] & m
                               and self.p_min[p.id][d] + c.duration <= p.max_minutes_day)
                    if free == 0:
                        continue
                for t in self.quals[c.id]:
                    if not self.t_ok(t, d, s, e):
                        continue
                    pen = per_day[d] * 12 + self.time_pen(s) + self.rng.random() * 3 - free * 8
                    if self.strategy == "Ausgewogen":
                        pen += self.t_min[t.id] / max(1, t.max_minutes) * 10
                    elif self.strategy == "Kompakt":
                        pen -= self.adj(self.t_busy[t.id][d], s, e) * 5
                    if best is None or pen < best[0]:
                        best = (pen, d, s, t, r)
        return self.add(c, best[1], best[2], best[3], best[4], []) if best else None

    def assign(self, p: Patient, c: Course, sess: list[dict[str, Any]]) -> bool:
        best = None
        for x in sess:
            d = x["day"]
            if len(x["patients"]) >= x["cap"] or p.id in x["patients"] or not self.day_allowed(p, c, d):
                continue
            if self.p_min[p.id][d] + c.duration > p.max_minutes_day:
                continue
            if self.p_busy[p.id][d] & _mask(x["start"], x["end"] + self.buf):
                continue
            pen = len(x["patients"]) / x["cap"] * 4 + self.rng.random()
            if self.strategy == "Kompakt":
                pen -= self.adj(self.p_busy[p.id][d], x["start"], x["end"]) * 4
            elif self.strategy == "Vormittags":
                pen += self.time_pen(x["start"])
            else:
                pen += self.p_min[p.id][d] / 60
            if best is None or pen < best[0]:
                best = (pen, x)
        if best is None:
            self.reason.setdefault((p.id, c.id), "Gruppentermine voll oder kollidieren mit anderen Terminen")
            return False
        self.join(best[1], p, c)
        return True

    # ------------------------------------------------------------ individual therapy
    def place_individual(self, p: Patient, c: Course) -> bool:
        if not self.quals[c.id]:
            self.reason[(p.id, c.id)] = "Keine qualifizierte Fachkraft"
            return False
        if not self.rooms[c.id]:
            self.reason[(p.id, c.id)] = "Kein passender Raum"
            return False
        pref = self.pref.get((p.id, c.id))
        ts = sorted(self.quals[c.id], key=lambda t: t.id != pref)
        best = None
        for d in self.days:
            if not self.day_allowed(p, c, d) or self.p_min[p.id][d] + c.duration > p.max_minutes_day:
                continue
            pb = self.p_busy[p.id][d]
            for s in self.starts(c):
                e = s + c.duration
                if pb & _mask(s, e + self.buf):
                    continue
                r = None
                for t in ts:
                    if not self.t_ok(t, d, s, e):
                        continue
                    if r is None:
                        r = self.room_free(c, d, s, e)
                        if r is None:
                            break
                    pen = self.time_pen(s) + self.rng.random() * 2 + (6 if pref and t.id != pref else 0)
                    if self.strategy == "Ausgewogen":
                        pen += self.t_min[t.id] / max(1, t.max_minutes) * 10 + self.p_min[p.id][d] / 45
                    elif self.strategy == "Kompakt":
                        pen -= self.adj(pb, s, e) * 5 + self.adj(self.t_busy[t.id][d], s, e) * 3
                    else:
                        pen += self.p_min[p.id][d] / 60
                    if best is None or pen < best[0]:
                        best = (pen, d, s, t, r)
        if best is None:
            self.reason[(p.id, c.id)] = "Kein gemeinsamer freier Termin (Fachkraft, Raum, Patient:in)"
            return False
        _, d, s, t, r = best
        self.add(c, d, s, t, r, [p])
        self.pref[(p.id, c.id)] = t.id
        return True

    # ------------------------------------------------------------ run
    def run(self) -> None:
        md = self.md
        group = [c for c in md.courses if not c.individual]
        indiv = [c for c in md.courses if c.individual]
        tasks = []
        for c in group:
            if not self.quals[c.id] or not self.rooms[c.id]:
                why = "Keine qualifizierte Fachkraft" if not self.quals[c.id] else "Kein passender Raum"
                for p in md.patients:
                    if p.prescriptions.get(c.id, 0) > 0:
                        self.missing[(p.id, c.id)] += p.prescriptions[c.id]
                        self.reason[(p.id, c.id)] = why
                continue
            tasks += [(k, self.rng.random(), c) for k in range(sessions_needed(md, c))]
        tasks.sort(key=lambda x: (x[0], x[1]))
        for _, _, c in tasks:
            self.place_group(c)
        order = [c for c in group if self.quals[c.id] and self.rooms[c.id]]
        self.rng.shuffle(order)
        for c in order:
            sess = [x for x in self.sessions if x["course"] == c.id]
            need = [(p, p.prescriptions.get(c.id, 0)) for p in md.patients if p.prescriptions.get(c.id, 0) > 0]
            self.rng.shuffle(need)
            need.sort(key=lambda x: -x[1])
            for k in range(max((n for _, n in need), default=0)):
                for p, n in need:
                    if k < n and not self.assign(p, c, sess):
                        self.missing[(p.id, c.id)] += 1
            for _ in range(4):  # repair: extra sessions for patients that are still missing units
                lacking = [self.pat[pid] for (pid, cid), m in self.missing.items() if cid == c.id and m > 0]
                if not lacking:
                    break
                x = self.place_group(c, need=lacking)
                if x is None:
                    break
                for p in lacking:
                    if self.missing[(p.id, c.id)] > 0 and self.assign(p, c, [x]):
                        self.missing[(p.id, c.id)] -= 1
                sess.append(x)
        units = [(p, c) for p in md.patients for c in indiv for _ in range(p.prescriptions.get(c.id, 0))]
        self.rng.shuffle(units)
        units.sort(key=lambda u: len([d for d in u[0].days if d in self.days]))
        for p, c in units:
            if not self.place_individual(p, c):
                self.missing[(p.id, c.id)] += 1
        self.sessions = [x for x in self.sessions if x["patients"]]
        order_day = {d: i for i, d in enumerate(self.days)}
        self.sessions.sort(key=lambda x: (order_day[x["day"]], x["start"], x["room"]))
        for i, x in enumerate(self.sessions, start=1):
            x["id"] = f"S{i:03d}"


# ---------------------------------------------------------------- metrics and validation
def compute_metrics(plan: dict[str, Any], weights: dict[str, int] | None = None) -> dict[str, Any]:
    """Quality figures (0..1) and the weighted score (0..100) of a plan."""
    md = MasterData.from_dict(plan["master"])
    weights = weights or plan.get("weights") or DEFAULT_WEIGHTS
    courses = {c.id: c for c in md.courses}
    sessions = plan["sessions"]
    demanded = md.units
    assigned = sum(len(x["patients"]) for x in sessions)
    tmin = {t.id: 0 for t in md.therapists}
    rmin = {r.id: 0 for r in md.rooms}
    for x in sessions:
        tmin[x["therapist"]] = tmin.get(x["therapist"], 0) + x["end"] - x["start"]
        rmin[x["room"]] = rmin.get(x["room"], 0) + x["end"] - x["start"]
    utils = [tmin[t.id] / t.max_minutes for t in md.therapists if t.max_minutes > 0 and tmin.get(t.id)]
    balance = max(0.0, 1 - pstdev(utils) / mean(utils)) if len(utils) > 1 and mean(utils) > 0 else 1.0
    groups = [len(x["patients"]) / x["cap"] for x in sessions if not courses[x["course"]].individual]
    fill = mean(groups) if groups else 1.0
    per: dict[tuple[str, str], list[tuple[int, int]]] = defaultdict(list)
    for x in sessions:
        for pid in x["patients"]:
            per[(pid, x["day"])].append((x["start"], x["end"]))
    idles = []
    for slots in per.values():
        if len(slots) > 1:
            idle = max(e for _, e in slots) - min(s for s, _ in slots) - sum(e - s for s, e in slots)
            idles.append(max(0, idle))
    compact = max(0.0, 1 - mean(idles) / 240) if idles else 1.0
    s = md.settings
    day_minutes = (s.day_end - s.day_start - max(0, s.lunch_end - s.lunch_start)) * max(1, len(s.days))
    values = {"coverage": assigned / demanded if demanded else 1.0, "balance": balance, "fill": fill, "compact": compact}
    total_w = sum(weights.get(k, 0) for k in values) or 1
    full = 0
    for p in md.patients:
        need = sum(n for cid, n in p.prescriptions.items() if cid in courses)
        got = sum(1 for x in sessions if p.id in x["patients"])
        full += 1 if need and got >= need else 0
    return {
        **{k: round(v, 4) for k, v in values.items()},
        "score": round(sum(values[k] * weights.get(k, 0) for k in values) / total_w * 100, 1),
        "sessions": len(sessions), "group_sessions": len(groups), "demanded": demanded, "assigned": assigned,
        "staff_minutes": sum(tmin.values()), "patient_minutes": sum((x["end"] - x["start"]) * len(x["patients"]) for x in sessions),
        "util_avg": round(mean(utils), 4) if utils else 0.0,
        "room_util": round(sum(rmin.values()) / (day_minutes * max(1, len(md.rooms))), 4),
        "patients_full": full, "patients_total": len([p for p in md.patients if p.prescriptions]),
        "unmet": sum(u["missing"] for u in plan.get("unmet", [])),
    }


def validate(plan: dict[str, Any]) -> list[str]:
    """Independent check of all hard rules. Returns readable conflicts (empty = valid)."""
    md = MasterData.from_dict(plan["master"])
    s = md.settings
    T, R = {t.id: t for t in md.therapists}, {r.id: r for r in md.rooms}
    C, P = {c.id: c for c in md.courses}, {p.id: p for p in md.patients}
    out: list[str] = []
    occ: dict[tuple[str, str, str], list[tuple[int, int, str]]] = defaultdict(list)
    for x in plan["sessions"]:
        c, t, r = C.get(x["course"]), T.get(x["therapist"]), R.get(x["room"])
        sid = x["id"]
        if not (c and t and r):
            out.append(f"{sid}: unbekannter Kurs, Fachkraft oder Raum")
            continue
        if x["end"] - x["start"] != c.duration:
            out.append(f"{sid}: falsche Dauer")
        if x["start"] < max(s.day_start, c.earliest) or x["end"] > min(s.day_end, c.latest):
            out.append(f"{sid}: außerhalb des erlaubten Zeitfensters")
        if x["start"] < s.lunch_end and s.lunch_start < x["end"]:
            out.append(f"{sid}: überschneidet die Mittagspause")
        if c.qualification and c.qualification not in t.qualifications:
            out.append(f"{sid}: {t.name} hat keine Qualifikation {c.qualification}")
        if c.room_feature and c.room_feature not in r.features:
            out.append(f"{sid}: Raum {r.name} ohne Merkmal {c.room_feature}")
        if x["day"] not in t.days or x["start"] < t.start or x["end"] > t.end:
            out.append(f"{sid}: außerhalb der Arbeitszeit von {t.name}")
        if len(x["patients"]) > min(c.max_participants, r.capacity):
            out.append(f"{sid}: Kapazität überschritten")
        occ[("T", t.id, x["day"])].append((x["start"], x["end"], sid))
        occ[("R", r.id, x["day"])].append((x["start"], x["end"], sid))
        for pid in x["patients"]:
            if pid not in P or x["day"] not in P[pid].days:
                out.append(f"{sid}: {pid} an diesem Tag nicht anwesend")
            occ[("P", pid, x["day"])].append((x["start"], x["end"], sid))
    for (kind, who, day), items in occ.items():
        items.sort()
        gap = s.buffer if kind != "P" else 0
        for (s1, e1, a), (s2, _e2, b) in zip(items, items[1:]):
            if s2 < e1 + gap:
                label = {"T": "Fachkraft", "R": "Raum", "P": "Patient:in"}[kind]
                out.append(f"Überschneidung {label} {who} am {day}: {a} und {b}")
    for t in md.therapists:
        used = sum(x["end"] - x["start"] for x in plan["sessions"] if x["therapist"] == t.id)
        if used > t.max_minutes:
            out.append(f"{t.name}: Wochenstunden überschritten")
    return out


# ---------------------------------------------------------------- public API
def generate(md: MasterData, n_variants: int = 4, weights: dict[str, int] | None = None,
             strategies: list[str] | None = None, seed: int = 2026, week_start: date | None = None,
             progress: Callable[[float, str], None] | None = None) -> list[dict[str, Any]]:
    """Generate several distinct plan variants and return the best ones (best first)."""
    weights = dict(weights or DEFAULT_WEIGHTS)
    strategies = [x for x in (strategies or list(STRATEGIES)) if x in STRATEGIES] or list(STRATEGIES)
    week_start = week_start or monday(date.today())
    tries = max(n_variants + 2, n_variants * 2)
    found: list[dict[str, Any]] = []
    seen: set[str] = set()
    snapshot = md.to_dict()
    for i in range(tries):
        strategy = strategies[i % len(strategies)]
        t0 = time.perf_counter()
        b = _Builder(md, strategy, seed * 1000 + i)
        b.run()
        unmet = [{"patient": pid, "course": cid, "missing": m, "reason": b.reason.get((pid, cid), "Keine freie Kapazität")}
                 for (pid, cid), m in sorted(b.missing.items()) if m > 0]
        plan = {"id": uuid.uuid4().hex[:10], "name": strategy, "strategy": strategy, "seed": seed * 1000 + i,
                "week_start": week_start.isoformat(), "created_at": now_iso(), "updated_at": now_iso(),
                "status": "Entwurf", "note": "", "weights": weights, "sessions": b.sessions, "unmet": unmet,
                "master": snapshot, "runtime_ms": round((time.perf_counter() - t0) * 1000)}
        plan["metrics"] = compute_metrics(plan, weights)
        plan["score"] = plan["metrics"]["score"]
        sig = hashlib.md5(repr([(x["course"], x["day"], x["start"], x["therapist"], x["room"], x["patients"])
                                for x in b.sessions]).encode()).hexdigest()
        if sig not in seen:
            seen.add(sig)
            found.append(plan)
        if progress:
            progress((i + 1) / tries, f"Variante {i + 1} von {tries} berechnet ({strategy})")
    found.sort(key=lambda p: -p["score"])
    chosen: list[dict[str, Any]] = []
    for strategy in strategies:  # keep the best of every strategy for diversity
        best = next((p for p in found if p["strategy"] == strategy), None)
        if best and len(chosen) < n_variants:
            chosen.append(best)
    ids = {p["id"] for p in chosen}
    chosen += [p for p in found if p["id"] not in ids][: max(0, n_variants - len(chosen))]
    chosen.sort(key=lambda p: -p["score"])
    for rank, p in enumerate(chosen, start=1):
        p["rank"] = rank
        p["name"] = f"Variante {rank} · {p['strategy']}"
    return chosen
