"""Explicit projections for every read, including nested roadmap records."""

from datetime import datetime

from .repository import Refusal, Repository


def pick(row: dict, *keys: str) -> dict:
    return {key: row[key] for key in keys}


def students(repo: Repository, scope: dict, name: str = "") -> dict:
    needle = " ".join(name.casefold().split())
    results = []
    for row in scope.values():
        display = " ".join(row["name"].split())
        if needle in display.casefold():
            results.append(
                {
                    **pick(row, "student_id", "grade", "status"),
                    "name": display,
                    "coach_id": repo.assigned_coach(row),
                }
            )
    return {"students": results}


def roadmap(repo: Repository, sid: str) -> dict:
    source = repo.maps.get(sid)
    if source is None:
        raise Refusal("No roadmap on file.", "not_found")
    goals = []
    for goal in source["goals"]:
        milestones = [
            pick(m, "milestone_id", "title", "status", "due_date")
            for m in goal["milestones"]
        ]
        goals.append({**pick(goal, "goal_id", "title"), "milestones": milestones})
    return {**pick(source, "student_id", "updated_at"), "goals": goals}


def session_view(row: dict) -> dict:
    summary = row.get("summary_for_family")
    return {
        **pick(
            row,
            "session_id",
            "student_id",
            "type",
            "mentor_name",
            "start",
            "duration_min",
            "status",
        ),
        "summary": summary if summary and summary.strip() else None,
    }


def sessions(repo: Repository, sid: str, status: str | None) -> dict:
    matches = []
    for row in repo.sessions.values():
        if row["student_id"] != sid:
            continue
        start = datetime.fromisoformat(row["start"])
        if status == "upcoming" and (row["status"] != "scheduled" or start <= repo.now):
            continue
        if status == "past" and (row["status"] == "cancelled" or start > repo.now):
            continue
        matches.append(session_view(row))
    return {
        "sessions": sorted(
            matches, key=lambda row: datetime.fromisoformat(row["start"])
        )
    }


def progress(repo: Repository, sid: str, role: str, args: dict) -> dict:
    lower, upper = args.get("from", "0001-01-01"), args.get("to", "9999-12-31")
    if lower > upper:
        raise Refusal("from must be on or before to.")
    visible = {"all", "family"}
    if role == "coach":
        visible.update({"internal", "coach", "coach_only"})
    return {
        "entries": [
            pick(row, "log_id", "student_id", "date", "text")
            for row in repo.logs
            if row["student_id"] == sid
            and row.get("visibility", "all") in visible
            and lower <= row["date"] <= upper
        ]
    }
