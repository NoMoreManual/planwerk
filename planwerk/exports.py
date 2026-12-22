"""Exports of a plan: PDF (overview, patient and staff plans), Excel and CSV."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from datetime import date
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from planwerk.models import DAY_LONG, MasterData, day_date, hm, week_label

INK = colors.HexColor("#0b1b3a")
MUTED = colors.HexColor("#5b6280")
RULE = colors.HexColor("#e3e9f4")


def _ctx(plan: dict[str, Any]):  # noqa: ANN202
    md = MasterData.from_dict(plan["master"])
    return (md, {t.id: t for t in md.therapists}, {r.id: r for r in md.rooms}, {c.id: c for c in md.courses},
            {p.id: p for p in md.patients}, date.fromisoformat(plan["week_start"]))


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("b", parent=getSampleStyleSheet()["Normal"], fontSize=8.5, leading=11)
    return {"b": base, "s": ParagraphStyle("s", parent=base, fontSize=7.5, textColor=MUTED),
            "h": ParagraphStyle("h", parent=base, fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=INK),
            "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=INK),
            "w": ParagraphStyle("w", parent=base, fontName="Helvetica-Bold", textColor=colors.white)}


def _doc(buf: io.BytesIO, title: str, clinic: str) -> tuple[SimpleDocTemplate, Any]:
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=12 * mm, bottomMargin=14 * mm, title=title, author=clinic)

    def foot(canvas, d) -> None:  # noqa: ANN001
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(14 * mm, 8 * mm, f"{clinic} · erstellt mit NoMoreManual Planwerk")
        canvas.drawRightString(283 * mm, 8 * mm, f"Seite {canvas.getPageNumber()}")
        canvas.restoreState()

    return doc, foot


def _table(data: list[list[Any]], widths: list[float]) -> Table:
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def pdf_overview(plan: dict[str, Any]) -> bytes:
    """One page per day with all sessions."""
    md, T, R, C, P, ws = _ctx(plan)
    st = _styles()
    buf = io.BytesIO()
    doc, foot = _doc(buf, plan["name"], md.settings.clinic)
    story: list[Any] = []
    for i, d in enumerate(md.settings.days):
        if i:
            story.append(PageBreak())
        story += [Paragraph(escape(f"{plan['name']} · {DAY_LONG[d]}, {day_date(ws, d):%d.%m.%Y}"), st["h"]),
                  Paragraph(escape(f"{md.settings.clinic} · {week_label(ws)}"), st["s"]), Spacer(1, 4 * mm)]
        rows = [[Paragraph(h, st["w"]) for h in ("Zeit", "Kurs / Therapie", "Raum", "Fachkraft", "TN", "Teilnehmende")]]
        for x in sorted((x for x in plan["sessions"] if x["day"] == d), key=lambda x: (x["start"], x["room"])):
            names = ", ".join(P[p].name for p in x["patients"] if p in P)
            rows.append([Paragraph(f"{hm(x['start'])}–{hm(x['end'])}", st["b"]), Paragraph(escape(C[x["course"]].name), st["b"]),
                         Paragraph(escape(R[x["room"]].name), st["b"]), Paragraph(escape(T[x["therapist"]].name), st["b"]),
                         Paragraph(f"{len(x['patients'])}/{x['cap']}", st["b"]), Paragraph(escape(names), st["s"])])
        story.append(_table(rows, [24 * mm, 52 * mm, 42 * mm, 38 * mm, 13 * mm, 100 * mm]))
    doc.build(story, onFirstPage=foot, onLaterPages=foot)
    return buf.getvalue()


def pdf_people(plan: dict[str, Any], kind: str = "patient") -> bytes:
    """One page per patient (``kind="patient"``) or staff member (``kind="therapist"``) with a week grid."""
    md, T, R, C, P, ws = _ctx(plan)
    st = _styles()
    buf = io.BytesIO()
    doc, foot = _doc(buf, plan["name"], md.settings.clinic)
    items: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for x in plan["sessions"]:
        for who in (x["patients"] if kind == "patient" else [x["therapist"]]):
            items[who].append(x)
    people = [(p.id, p.name, p.station) for p in md.patients] if kind == "patient" else [(t.id, t.name, t.role) for t in md.therapists]
    days = md.settings.days
    width = 269 * mm / len(days)
    story: list[Any] = []
    for pid, name, sub in people:
        if pid not in items:
            continue
        if story:
            story.append(PageBreak())
        mins = sum(x["end"] - x["start"] for x in items[pid])
        story += [Paragraph(escape(f"Wochenplan {name}"), st["h"]),
                  Paragraph(escape(f"{sub} · {week_label(ws)} · {len(items[pid])} Termine · {mins / 60:.1f} Std."), st["s"]),
                  Spacer(1, 4 * mm)]
        head = [Paragraph(f"{DAY_LONG[d]} {day_date(ws, d):%d.%m.}", st["w"]) for d in days]
        cells = []
        for d in days:
            lines = []
            for x in sorted((x for x in items[pid] if x["day"] == d), key=lambda x: x["start"]):
                extra = R[x["room"]].name if kind == "patient" else f"{R[x['room']].name} · {len(x['patients'])} TN"
                lines.append(f"<b>{hm(x['start'])}–{hm(x['end'])}</b><br/>{escape(C[x['course']].name)}<br/>"
                             f"<font color='#5b6280'>{escape(extra)}</font>")
            cells.append(Paragraph("<br/><br/>".join(lines) or "<font color='#94a3b8'>frei</font>", st["b"]))
        t = Table([head, cells], colWidths=[width] * len(days))
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), INK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("GRID", (0, 1), (-1, -1), 0.4, RULE), ("TOPPADDING", (0, 0), (-1, -1), 6),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story.append(t)
    if not story:
        story.append(Paragraph("Keine Termine.", st["b"]))
    doc.build(story, onFirstPage=foot, onLaterPages=foot)
    return buf.getvalue()


def rows(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Flat session list for CSV and Excel."""
    md, T, R, C, P, ws = _ctx(plan)
    return [{"Tag": DAY_LONG[x["day"]], "Datum": day_date(ws, x["day"]).strftime("%d.%m.%Y"), "Beginn": hm(x["start"]),
             "Ende": hm(x["end"]), "Kurs": C[x["course"]].name, "Kategorie": C[x["course"]].category,
             "Raum": R[x["room"]].name, "Fachkraft": T[x["therapist"]].name, "TN": len(x["patients"]), "Kapazität": x["cap"],
             "Teilnehmende": ", ".join(P[p].name for p in x["patients"] if p in P)} for x in plan["sessions"]]


def csv_bytes(plan: dict[str, Any]) -> bytes:
    """Sessions as semicolon-separated CSV (opens directly in German Excel)."""
    data = rows(plan)
    buf = io.StringIO()
    if data:
        w = csv.DictWriter(buf, fieldnames=list(data[0]), delimiter=";")
        w.writeheader()
        w.writerows(data)
    return buf.getvalue().encode("utf-8-sig")


def excel_bytes(plan: dict[str, Any]) -> bytes:
    """Workbook with sheets Sitzungen, Patientenplan and Offene Bedarfe."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    md, T, R, C, P, ws_ = _ctx(plan)
    wb = Workbook()
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1B3A")

    def sheet(ws, data: list[dict[str, Any]]) -> None:  # noqa: ANN001
        if not data:
            ws.append(["Keine Daten"])
            return
        ws.append(list(data[0]))
        for row in data:
            ws.append(list(row.values()))
        for cell in ws[1]:
            cell.font, cell.fill = head_font, head_fill
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col) + 2))
        ws.freeze_panes = "A2"

    first = wb.active
    first.title = "Sitzungen"
    sheet(first, rows(plan))
    per = [{"Patient:in": P[p].name, "Station": P[p].station, "Tag": DAY_LONG[x["day"]], "Beginn": hm(x["start"]),
            "Ende": hm(x["end"]), "Kurs": C[x["course"]].name, "Raum": R[x["room"]].name, "Fachkraft": T[x["therapist"]].name}
           for x in plan["sessions"] for p in x["patients"] if p in P]
    per.sort(key=lambda r: (r["Patient:in"], md.settings.days.index(next(k for k, v in DAY_LONG.items() if v == r["Tag"])), r["Beginn"]))
    sheet(wb.create_sheet("Patientenplan"), per)
    sheet(wb.create_sheet("Offene Bedarfe"), [{"Patient:in": P[u["patient"]].name if u["patient"] in P else u["patient"],
                                              "Kurs": C[u["course"]].name if u["course"] in C else u["course"],
                                              "Fehlend": u["missing"], "Grund": u["reason"]} for u in plan.get("unmet", [])])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
