"""Master data (settings, staff, rooms, courses, patients) and small helpers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, date, datetime, timedelta
from typing import Any

STEP = 5  # minutes per occupancy bit
DAYS_ALL = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
DAY_LONG = {"Mo": "Montag", "Di": "Dienstag", "Mi": "Mittwoch", "Do": "Donnerstag",
            "Fr": "Freitag", "Sa": "Samstag", "So": "Sonntag"}
CATEGORY_COLORS = {
    "Bewegung": "#0ea5e9", "Wasser": "#06b6d4", "Training": "#4f46e5", "Psychologie": "#8b5cf6",
    "Entspannung": "#14b8a6", "Ergotherapie": "#f59e0b", "Ernährung": "#22c55e",
    "Schulung": "#f43f5e", "Einzeltherapie": "#ec4899", "Sonstiges": "#64748b",
}
STATUSES = ["Entwurf", "Freigegeben", "Archiviert"]


def hm(minutes: int) -> str:
    """Format minutes after midnight as ``HH:MM``."""
    minutes = int(minutes)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def parse_hm(text: Any, default: int) -> int:
    """Parse ``HH:MM`` into minutes after midnight (``default`` on error)."""
    try:
        h, m = str(text).strip().split(":")
        value = int(h) * 60 + int(m)
    except (ValueError, AttributeError):
        return default
    return value if 0 <= value <= 24 * 60 else default


def split_list(text: Any) -> list[str]:
    """Split ``"a, b; c"`` into ``["a", "b", "c"]``."""
    if isinstance(text, list):
        return [str(x).strip() for x in text if str(x).strip()]
    return [x.strip() for x in str(text or "").replace(";", ",").split(",") if x.strip()]


def now_iso() -> str:
    """Current UTC time as ISO string."""
    return datetime.now(UTC).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def monday(day: date) -> date:
    """Return the Monday of the week of ``day``."""
    return day - timedelta(days=day.weekday())


def week_label(start: date) -> str:
    """Return e.g. ``"KW 51 · 14.12. – 18.12.2026"``."""
    end = start + timedelta(days=4)
    return f"KW {start.isocalendar()[1]} · {start:%d.%m.} – {end:%d.%m.%Y}"


def day_date(week_start: date, day: str) -> date:
    """Calendar date of a weekday code within the week."""
    return week_start + timedelta(days=DAYS_ALL.index(day))


def _pick(cls: type, data: dict[str, Any]) -> dict[str, Any]:
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in data.items() if k in names}


@dataclass
class Settings:
    """Clinic-wide planning rules."""

    clinic: str = "Meine Klinik"
    days: list[str] = field(default_factory=lambda: ["Mo", "Di", "Mi", "Do", "Fr"])
    day_start: int = 480
    day_end: int = 1050
    lunch_start: int = 720
    lunch_end: int = 780
    grid: int = 15
    buffer: int = 5


@dataclass
class Therapist:
    """Staff member with qualifications and working time."""

    id: str
    name: str
    role: str = ""
    qualifications: list[str] = field(default_factory=list)
    days: list[str] = field(default_factory=lambda: ["Mo", "Di", "Mi", "Do", "Fr"])
    start: int = 480
    end: int = 1020
    max_minutes: int = 1800


@dataclass
class Room:
    """Room with capacity and features (e.g. Wasser, Halle)."""

    id: str
    name: str
    capacity: int = 10
    features: list[str] = field(default_factory=list)


@dataclass
class Course:
    """Course or therapy type. ``max_participants == 1`` means individual therapy."""

    id: str
    name: str
    category: str = "Sonstiges"
    duration: int = 45
    max_participants: int = 12
    room_feature: str = ""
    qualification: str = ""
    earliest: int = 0
    latest: int = 24 * 60
    max_per_day: int = 2

    @property
    def individual(self) -> bool:
        """bool: One patient per session."""
        return self.max_participants <= 1

    @property
    def color(self) -> str:
        """str: Display colour of the category."""
        return CATEGORY_COLORS.get(self.category, CATEGORY_COLORS["Sonstiges"])


@dataclass
class Patient:
    """Patient with available days, daily limit and prescriptions (course id -> units per week)."""

    id: str
    name: str
    station: str = ""
    days: list[str] = field(default_factory=lambda: ["Mo", "Di", "Mi", "Do", "Fr"])
    max_minutes_day: int = 240
    prescriptions: dict[str, int] = field(default_factory=dict)


@dataclass
class MasterData:
    """Everything the generator needs."""

    settings: Settings = field(default_factory=Settings)
    therapists: list[Therapist] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    courses: list[Course] = field(default_factory=list)
    patients: list[Patient] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialise to JSON-compatible data."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> MasterData:
        """Deserialise, ignoring unknown keys."""
        data = data or {}
        return cls(
            settings=Settings(**_pick(Settings, data.get("settings", {}))),
            therapists=[Therapist(**_pick(Therapist, x)) for x in data.get("therapists", [])],
            rooms=[Room(**_pick(Room, x)) for x in data.get("rooms", [])],
            courses=[Course(**_pick(Course, x)) for x in data.get("courses", [])],
            patients=[Patient(**_pick(Patient, x)) for x in data.get("patients", [])],
        )

    @property
    def units(self) -> int:
        """int: Prescribed units per week (only existing courses)."""
        ids = {c.id for c in self.courses}
        return sum(n for p in self.patients for cid, n in p.prescriptions.items() if cid in ids)
