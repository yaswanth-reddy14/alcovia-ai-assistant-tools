"""Load the synthetic snapshot. Only session times and move counts can change."""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Never

DATA = Path(__file__).resolve().parents[1] / "data"


class Refusal(Exception):
    def __init__(self, message: str, code: str = "invalid_request"):
        self.message = message
        self.code = code


def deny() -> Never:
    raise Refusal("No access to this resource.", "forbidden")


def read_data() -> dict:
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8")) for p in DATA.glob("*.json")
    }


def index(rows: list[dict], key: str) -> dict[str, dict]:
    """Coalesce exact duplicates. Never choose a winner on an ID collision."""
    unique: dict[str, dict] = {}
    for row in rows:
        if unique.setdefault(row[key], row) != row:
            raise ValueError(f"Conflicting records for {key}")
    return unique


def normalized_log(row: dict) -> dict:
    day = row["date"]
    if "/" in day:
        day = datetime.strptime(day, "%d/%m/%Y").date().isoformat()
    return {**row, "date": day, "student_id": row["student_id"].strip().upper()}


class Repository:
    def __init__(self, data: dict):
        self.lock = Lock()
        self.now = datetime.fromisoformat(data["meta"]["now"])
        self.students = index(data["students"], "student_id")
        # Progress foreign keys are normalized. Reject collisions before joining.
        canonical = {sid.strip().upper() for sid in self.students}
        if len(canonical) != len(self.students):
            raise ValueError("Ambiguous student_id after normalization")
        self.people = {
            "teen": self.students,
            "parent": index(data["parents"], "parent_id"),
            "coach": index(data["coaches"], "coach_id"),
        }
        self.maps = index(data["roadmaps"], "student_id")
        self.logs = sorted(
            (
                normalized_log(r)
                for r in index(data["progress_logs"], "log_id").values()
            ),
            key=lambda r: r["date"],
        )
        self.faqs = data["faqs"]
        self.original = index(data["sessions"], "session_id")
        self.reset()

    def reset(self) -> None:
        # Moved sessions are replaced, never edited.
        self.sessions = self.original.copy()
        self.moves: Counter[tuple[str, str]] = Counter()

    def scope(self, role: str, caller: str) -> dict[str, dict]:
        person = self.people[role].get(caller)
        if not person:
            deny()
        if role == "teen":
            return {caller: self.students[caller]}
        roster = person.get("student_ids")
        if not isinstance(roster, list):
            return {}
        return {
            sid: row
            for sid, row in self.students.items()
            if roster.count(sid) == 1 and self.linked(role, caller, row)
        }

    @staticmethod
    def linked(role: str, caller: str, student: dict) -> bool:
        if role == "coach":
            return student.get("coach_id") == caller
        parents = student.get("parent_ids")
        return isinstance(parents, list) and parents.count(caller) == 1

    def assigned_coach(self, student: dict) -> str | None:
        coach = student.get("coach_id")
        if coach in self.people["coach"] and student["student_id"] in self.scope(
            "coach", coach
        ):
            return coach
        return None
