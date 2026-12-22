"""Smoke test: generator, rules, exports, storage and all pages (headless). Run: python tests/smoke_test.py"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["PLANWERK_DATA"] = tempfile.mkdtemp(prefix="planwerk_test_")
for k in ("AUTH_USERNAME", "AUTH_PASSWORD_HASH"):
    os.environ.pop(k, None)

from planwerk import analytics, demo, exports, solver, ui  # noqa: E402
from planwerk.storage import Store  # noqa: E402

OK: list[bool] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    OK.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""))


md = demo.build()
variants = solver.generate(md, n_variants=4)
best = variants[0]
check("generator returns 4 variants", len(variants) == 4)
check("all variants conflict-free", all(not solver.validate(v) for v in variants), str([len(solver.validate(v)) for v in variants]))
check("coverage >= 95 %", best["metrics"]["coverage"] >= 0.95, f"{best['metrics']['coverage']:.3f}")
check("score sorted", [v["score"] for v in variants] == sorted([v["score"] for v in variants], reverse=True))
broken = dict(best, sessions=[dict(x) for x in best["sessions"]])
broken["sessions"][1].update(start=broken["sessions"][0]["start"], end=broken["sessions"][0]["end"], day=broken["sessions"][0]["day"],
                             therapist=broken["sessions"][0]["therapist"])
check("validator detects a double booking", any("Überschneidung" in t for t in solver.validate(broken)))
check("PDF overview", exports.pdf_overview(best)[:4] == b"%PDF")
check("PDF patient plans", exports.pdf_people(best, "patient")[:4] == b"%PDF")
check("PDF staff plans", exports.pdf_people(best, "therapist")[:4] == b"%PDF")
check("Excel", exports.excel_bytes(best)[:2] == b"PK")
check("CSV", exports.csv_bytes(best).count(b"\n") == len(best["sessions"]) + 1)
store = Store(os.environ["PLANWERK_DATA"])
store.save_master(md)
for v in variants[:2]:
    store.save_plan(v)
store.update_plan(variants[1]["id"], status="Freigegeben")
check("storage: index + active plan", len(store.list_plans()) == 2 and store.active_id() == variants[1]["id"])
for name in ("dashboard.html", "plan.html"):
    page = ui.embed(name, analytics.dashboard_bundle(best, store.list_plans()) if name == "dashboard.html" else analytics.plan_bundle(best))
    check(f"embed {name}", "__DATA__" not in page and "/*__BASE__*/" not in page)
check("capacity rows", len(analytics.capacity_rows(md)) > 3)

from streamlit.testing.v1 import AppTest  # noqa: E402

at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
at.run()
check("app starts", not at.exception, "; ".join(str(e.value) for e in at.exception))
for page in ["Dashboard", "Plan erstellen", "Wochenplan", "Historie", "Stammdaten", "Einstellungen"]:
    at.radio(key="nav").set_value(page).run()
    check(f"page {page}", not at.exception, "; ".join(str(e.value) for e in at.exception))
at.radio(key="nav").set_value("Plan erstellen").run()
next(b for b in at.button if b.label == "Pläne generieren").click().run()
check("generate in UI", not at.exception and len(at.session_state["variants"]) == 4, "; ".join(str(e.value) for e in at.exception))
n_before = len(store.list_plans())
next(b for b in at.button if b.label == "Plan speichern").click().run()
check("save in UI", len(store.list_plans()) == n_before + 1 and at.session_state["nav"] == "Wochenplan" and not at.exception,
      "; ".join(str(e.value) for e in at.exception))
at.radio(key="nav").set_value("Historie").run()
check("history after save", not at.exception)
print(f"\n{sum(OK)} / {len(OK)} checks passed")
sys.exit(0 if all(OK) else 1)
