"""Change copies of the snapshot to exercise failures absent from happy paths."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


def call(client, tool, caller, **args):
    role = {"S": "teen", "P": "parent", "C": "coach"}[caller[0]]
    return client.post(
        "/tools/" + tool, json={"caller_id": caller, "role": role, "args": args}
    ).json()


def test_bad_links_never_expand_access(data, journal):
    data["parents"][0]["student_ids"].append("ST002")
    data["parents"][1]["student_ids"] = None
    data["students"][2]["parent_ids"] = ["P003", "P003"]
    data["students"][0]["coach_id"] = "C02"
    with TestClient(create_app(data, journal)) as client:
        for caller, sid in [
            ("P001", "ST002"),
            ("P002", "ST002"),
            ("P003", "ST003"),
            ("C01", "ST001"),
            ("C02", "ST001"),
        ]:
            roster = call(client, "list_students", caller)["data"]["students"]
            assert sid not in [student["student_id"] for student in roster]
            assert (
                call(client, "get_progress", caller, student_id=sid)["error"]["code"]
                == "forbidden"
            )
        (student,) = call(client, "list_students", "ST001")["data"]["students"]
        assert student["coach_id"] is None
        assert (
            call(
                client,
                "escalate_to_coach",
                "P001",
                student_id="ST001",
                reason="help",
                summary="Please check",
            )["error"]["code"]
            == "not_found"
        )
        assert not journal.exists()


def test_ambiguous_session_ownership_stops_loading(data, journal):
    data["sessions"].append(dict(data["sessions"][0], student_id="ST002"))
    with pytest.raises(ValueError, match="session_id"):
        create_app(data, journal)


def test_private_and_unknown_progress_visibility(data, journal):
    data["progress_logs"][0]["visibility"] = "coach_only"
    data["progress_logs"][1]["visibility"] = "unknown"
    with TestClient(create_app(data, journal)) as client:
        for caller in ("ST001", "P001", "C01"):
            rows = call(client, "get_progress", caller, student_id="ST001")["data"][
                "entries"
            ]
            ids = {r["log_id"] for r in rows}
            assert ("L001" in ids) == (caller == "C01")
            assert "L002" not in ids
            assert {"L003", "L004"} <= ids


def test_empty_goals_and_nested_output_allowlists(data, journal):
    data["roadmaps"][0]["goals"] = []
    roadmap = data["roadmaps"][1]
    for row in (roadmap, roadmap["goals"][0], roadmap["goals"][0]["milestones"][0]):
        row["internal_note"] = "private marker"
    with TestClient(create_app(data, journal)) as client:
        assert (
            call(client, "get_roadmap", "P001", student_id="ST001")["data"]["goals"]
            == []
        )
        result = call(client, "get_roadmap", "P002", student_id="ST002")
        assert result["ok"] and "private marker" not in str(result)


def test_duplicate_keys_and_unknown_tool_do_not_write(client, journal):
    raw = b'{"role":"teen","caller_id":"ST001","args":{"student_id":"ST002","student_id":"ST001","text":"test"}}'
    assert (
        client.post("/tools/log_feedback", content=raw).json()["error"]["code"]
        == "invalid_request"
    )
    assert call(client, "dump_data", "C01")["error"]["code"] == "not_found"
    assert not journal.exists()


def test_normalized_foreign_key_must_be_unambiguous(data, journal):
    data["students"].append(dict(data["students"][2], student_id="st003"))
    with pytest.raises(ValueError, match="Ambiguous student_id"):
        create_app(data, journal)


def test_invisible_action_text_is_invalid(client, journal):
    for invisible in ("\u200b", "\x00", "  \ufeff\n"):
        answer = call(
            client, "log_feedback", "ST001", student_id="ST001", text=invisible
        )
        assert answer["error"]["code"] == "invalid_request"
    assert not journal.exists()
