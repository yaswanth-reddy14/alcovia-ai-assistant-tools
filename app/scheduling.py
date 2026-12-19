"""F017 supersedes F002. F016 closes Dec 30 through Jan 3 in local time."""

from datetime import datetime, timedelta

from .repository import Refusal, Repository

NOTICE = timedelta(hours=12)
MAX_MOVES = 3


def in_break(moment: datetime) -> bool:
    return (moment.month, moment.day) >= (12, 30) or (moment.month, moment.day) <= (
        1,
        3,
    )


def plan_move(repo: Repository, session: dict, target: str) -> dict:
    """Validate under the repository lock, without editing the booking."""
    sid = session["student_id"]
    if repo.students[sid]["status"] != "active" or session["status"] != "scheduled":
        raise Refusal("Only an active student's scheduled session can move.")
    old = datetime.fromisoformat(session["start"])
    start = datetime.fromisoformat(target).astimezone(repo.now.tzinfo)
    if start == old:
        raise Refusal("Choose a different start time.")
    if min(old, start) - repo.now < NOTICE:
        raise Refusal(
            "Both the booking and proposed start need at least 12 hours' notice."
        )
    if repo.moves[sid, repo.now.strftime("%Y-%m")] >= MAX_MOVES:
        raise Refusal("Monthly limit of three changes reached.")
    end = start + timedelta(minutes=session["duration_min"])
    if in_break(start) or in_break(end - timedelta(microseconds=1)):
        raise Refusal("No sessions during winter break (Dec 30 through Jan 3 IST).")
    for other in repo.sessions.values():
        if (
            other["session_id"] == session["session_id"]
            or other["status"] == "cancelled"
        ):
            continue
        if other["student_id"] != sid and other["mentor_id"] != session["mentor_id"]:
            continue
        other_start = datetime.fromisoformat(other["start"])
        other_end = other_start + timedelta(minutes=other["duration_min"])
        if start < other_end and other_start < end:
            raise Refusal("That slot is unavailable. Choose another time.")
    return {**session, "start": start.isoformat()}
