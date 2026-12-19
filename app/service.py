"""Authorize first. All access to mutable state runs under the same lock."""

from uuid import uuid4

from . import faq, reads
from .journal import Journal
from .repository import Refusal, Repository, deny
from .scheduling import plan_move


class Service:
    def __init__(self, repo: Repository, journal: Journal):
        self.repo = repo
        self.journal = journal
        self.journal.replay(repo)

    def reset(self) -> dict:
        with self.repo.lock:
            self.journal.replace(b"")
            self.repo.reset()
            return {}

    def call(self, name: str, caller: str, role: str, args: dict) -> dict:
        with self.repo.lock:
            return self._dispatch(name, caller, role, args)

    def _dispatch(self, name: str, caller: str, role: str, args: dict) -> dict:
        repo = self.repo
        scope = repo.scope(role, caller)
        if name == "list_students":
            return reads.students(repo, scope, args.get("name", ""))
        if name == "search_faqs":
            return {"results": faq.search(repo.faqs, role, args["query"])}

        if name == "reschedule_session":
            session = repo.sessions.get(args["session_id"])
            if not session or session["student_id"] not in scope:
                deny()
            moved = plan_move(repo, session, args["new_datetime"])
            result = {"session": reads.session_view(moved)}
        else:
            sid = args["student_id"]
            if sid not in scope:
                deny()
            if name == "get_roadmap":
                return reads.roadmap(repo, sid)
            if name == "list_sessions":
                return reads.sessions(repo, sid, args.get("status"))
            if name == "get_progress":
                return reads.progress(repo, sid, role, args)
            if name == "escalate_to_coach":
                coach = repo.assigned_coach(scope[sid])
                if not coach:
                    raise Refusal("No confirmed coach assignment.", "not_found")
                result = {
                    "task": {
                        "task_id": f"T-{uuid4().hex}",
                        "student_id": sid,
                        "coach_id": coach,
                        "reason": args["reason"],
                    }
                }
            elif name == "log_feedback":
                result = {
                    "feedback": {"feedback_id": f"FB-{uuid4().hex}", "student_id": sid}
                }
            else:
                raise Refusal("Unknown tool.", "not_found")

        self.journal.append(
            repo,
            {
                "tool": name,
                "at": repo.now.isoformat(),
                "caller_id": caller,
                "role": role,
                "args": args,
                "data": result,
            },
        )
        return result
