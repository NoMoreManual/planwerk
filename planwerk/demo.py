"""Fictional demo data for 'Klinik Dr. Becker am Möhnesee' (all names and numbers are invented)."""

from __future__ import annotations

import random

from planwerk.models import Course, MasterData, Patient, Room, Settings, Therapist

WEEK = ["Mo", "Di", "Mi", "Do", "Fr"]


def build(seed: int = 7) -> MasterData:
    """Create a realistic but invented rehab clinic with ~64 patients."""
    rng = random.Random(seed)
    settings = Settings(clinic="Klinik Dr. Becker am Möhnesee (Demo)", days=WEEK, day_start=450, day_end=1050,
                        lunch_start=720, lunch_end=780, grid=15, buffer=5)
    rooms = [
        Room("R01", "Bewegungsbad", 12, ["Wasser"]), Room("R02", "Gymnastikhalle", 16, ["Halle"]),
        Room("R03", "MTT-Trainingsfläche", 10, ["Geräte"]), Room("R04", "Treffpunkt Seeufer", 15, ["Outdoor"]),
        Room("R05", "Gruppenraum Seeblick", 12, ["Gruppe", "Entspannung"]),
        Room("R06", "Gruppenraum Arnsberger Wald", 10, ["Gruppe"]), Room("R07", "Entspannungsraum", 12, ["Entspannung"]),
        Room("R08", "Ergotherapie-Werkstatt", 8, ["Ergo"]), Room("R09", "Lehrküche", 8, ["Küche"]),
        Room("R10", "Vortragssaal", 45, ["Vortrag"]), Room("R11", "Behandlungsraum 1", 1, ["Einzel"]),
        Room("R12", "Behandlungsraum 2", 1, ["Einzel"]), Room("R13", "Behandlungsraum 3", 1, ["Einzel"]),
        Room("R14", "Gesprächsraum 1", 1, ["Gespräch"]), Room("R15", "Gesprächsraum 2", 1, ["Gespräch"]),
    ]
    courses = [
        Course("K01", "Wassergymnastik", "Wasser", 45, 12, "Wasser", "Physio", 480, 1020, 2),
        Course("K02", "Rückenschule", "Bewegung", 45, 14, "Halle", "Physio", 480, 1050, 2),
        Course("K03", "Medizinische Trainingstherapie", "Training", 60, 10, "Geräte", "Sport", 450, 1050, 3),
        Course("K04", "Nordic Walking am See", "Bewegung", 60, 12, "Outdoor", "Sport", 480, 990, 2),
        Course("K05", "Qi Gong", "Entspannung", 45, 12, "Halle", "Sport", 450, 1050, 2),
        Course("K06", "Progressive Muskelentspannung", "Entspannung", 45, 12, "Entspannung", "Psychologie", 480, 1050, 2),
        Course("K07", "Stressbewältigung (Gruppe)", "Psychologie", 60, 10, "Gruppe", "Psychologie", 480, 1050, 2),
        Course("K08", "Ergotherapie Gruppe", "Ergotherapie", 45, 8, "Ergo", "Ergo", 480, 1020, 3),
        Course("K09", "Lehrküche", "Ernährung", 90, 8, "Küche", "Ernährung", 540, 990, 1),
        Course("K10", "Ernährungsvortrag", "Schulung", 45, 40, "Vortrag", "Ernährung", 780, 1050, 1),
        Course("K11", "Arztvortrag Gesundheit", "Schulung", 45, 45, "Vortrag", "Arzt", 780, 1050, 1),
        Course("K12", "Einzel-Physiotherapie", "Einzeltherapie", 30, 1, "Einzel", "Physio", 450, 1050, 6),
        Course("K13", "Psychologisches Einzelgespräch", "Einzeltherapie", 50, 1, "Gespräch", "Psychologie", 480, 1050, 6),
    ]
    therapists = [
        Therapist("T01", "Anna Hoffmann", "Physiotherapie", ["Physio"], WEEK, 450, 960, 1650),
        Therapist("T02", "Markus Schäfer", "Physiotherapie", ["Physio"], WEEK, 510, 1050, 1650),
        Therapist("T03", "Julia Wagner", "Physiotherapie", ["Physio"], ["Mo", "Di", "Mi", "Do"], 450, 990, 1440),
        Therapist("T04", "Lukas Neumann", "Physiotherapie", ["Physio"], ["Di", "Mi", "Do", "Fr"], 480, 1050, 1440),
        Therapist("T05", "Sarah König", "Sporttherapie", ["Sport"], WEEK, 450, 990, 1650),
        Therapist("T06", "Jan Richter", "Sporttherapie", ["Sport"], WEEK, 510, 1050, 1650),
        Therapist("T07", "Dr. Katrin Wolf", "Psychologie", ["Psychologie"], WEEK, 480, 1020, 1650),
        Therapist("T08", "Michael Braun", "Psychologie", ["Psychologie"], ["Mo", "Di", "Mi", "Do"], 480, 1050, 1440),
        Therapist("T09", "Lena Zimmermann", "Psychologie", ["Psychologie"], ["Mi", "Do", "Fr"], 480, 1020, 1200),
        Therapist("T10", "Petra Krüger", "Ergotherapie", ["Ergo"], WEEK, 480, 990, 1500),
        Therapist("T11", "Nina Hartmann", "Ernährungsberatung", ["Ernährung"], WEEK, 480, 1020, 1200),
        Therapist("T12", "Dr. Stefan Lange", "Oberarzt", ["Arzt"], ["Di", "Do"], 780, 1050, 300),
        Therapist("T13", "Eva Schulz", "Physio- und Sporttherapie", ["Physio", "Sport"], WEEK, 480, 1020, 1650),
    ]
    first = "ABCDEFGHIJKLMNPRSTW"
    patients: list[Patient] = []
    for i in range(64):
        ortho = i < 36
        days = list(WEEK)
        roll = rng.random()
        if roll < 0.14:
            days = ["Mi", "Do", "Fr"]  # arrival on Wednesday
        elif roll < 0.24:
            days = ["Mo", "Di", "Mi", "Do"]  # departure on Thursday evening
        f = len(days) / 5
        def n(x: float) -> int:  # noqa: E306
            return max(1, round(x * f))
        if ortho:
            rx = {"K01": n(rng.choice([2, 3, 3])), "K02": n(2), "K03": n(rng.choice([2, 3])), "K04": n(rng.choice([1, 2])),
                  "K12": n(rng.choice([2, 3])), "K10": 1, "K11": 1}
            if rng.random() < 0.3:
                rx["K05"] = 1
        else:
            rx = {"K06": n(rng.choice([2, 3])), "K07": n(2), "K13": n(2), "K08": n(2), "K05": n(2), "K04": 1, "K11": 1}
            if rng.random() < 0.5:
                rx["K09"] = 1
            if rng.random() < 0.5:
                rx["K10"] = 1
        initials = f"{rng.choice(first)}. {rng.choice(first)}."
        patients.append(Patient(f"P{i + 1:03d}", f"P-{i + 1:03d} · {initials}", "Orthopädie" if ortho else "Psychosomatik",
                                days, 240, rx))
    return MasterData(settings, therapists, rooms, courses, patients)
