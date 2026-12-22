"""JSON persistence of master data and saved plans (one file per plan plus an index)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from planwerk.models import MasterData, now_iso

SUMMARY_KEYS = ["id", "name", "week_start", "created_at", "updated_at", "strategy", "status", "score", "note"]


def summary(plan: dict[str, Any]) -> dict[str, Any]:
    """Short index entry of a plan."""
    m = plan.get("metrics", {})
    row = {k: plan.get(k, "") for k in SUMMARY_KEYS}
    row.update(coverage=m.get("coverage", 0), sessions=m.get("sessions", 0), unmet=m.get("unmet", 0),
               util=m.get("util_avg", 0), balance=m.get("balance", 0), fill=m.get("fill", 0),
               compact=m.get("compact", 0), patients=m.get("patients_total", 0))
    return row


class Store:
    """Local data folder: ``master.json``, ``index.json`` and ``plans/<id>.json``."""

    def __init__(self, root: Path | str = "data") -> None:
        self.root = Path(root)
        (self.root / "plans").mkdir(parents=True, exist_ok=True)

    def _read(self, path: Path, default: Any) -> Any:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default

    def _write(self, path: Path, data: Any) -> None:
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)

    # master data
    def load_master(self) -> MasterData:
        return MasterData.from_dict(self._read(self.root / "master.json", {}))

    def save_master(self, md: MasterData) -> None:
        self._write(self.root / "master.json", md.to_dict())

    # plans
    def list_plans(self) -> list[dict[str, Any]]:
        """Index entries, newest first."""
        rows = self._read(self.root / "index.json", [])
        return sorted(rows, key=lambda r: r.get("created_at", ""), reverse=True)

    def _save_index(self, rows: list[dict[str, Any]]) -> None:
        self._write(self.root / "index.json", rows)

    def save_plan(self, plan: dict[str, Any]) -> None:
        plan["updated_at"] = now_iso()
        self._write(self.root / "plans" / f"{plan['id']}.json", plan)
        rows = [r for r in self.list_plans() if r["id"] != plan["id"]] + [summary(plan)]
        self._save_index(rows)

    def load_plan(self, plan_id: str) -> dict[str, Any] | None:
        return self._read(self.root / "plans" / f"{plan_id}.json", None)

    def update_plan(self, plan_id: str, **fields: Any) -> None:
        plan = self.load_plan(plan_id)
        if plan:
            plan.update(fields)
            self.save_plan(plan)

    def delete_plan(self, plan_id: str) -> None:
        path = self.root / "plans" / f"{plan_id}.json"
        if path.exists():
            path.unlink()
        self._save_index([r for r in self.list_plans() if r["id"] != plan_id])

    def active_id(self) -> str | None:
        """Newest released plan, otherwise the newest plan."""
        rows = self.list_plans()
        released = [r for r in rows if r.get("status") == "Freigegeben"]
        return (released or rows or [{"id": None}])[0]["id"]

    def active_plan(self) -> dict[str, Any] | None:
        pid = self.active_id()
        return self.load_plan(pid) if pid else None
