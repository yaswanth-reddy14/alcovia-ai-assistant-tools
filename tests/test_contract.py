"""Black-box tests. All expected records come from the original fixtures."""

from datetime import datetime

import pytest


def call(client, tool, caller, role, **args):
    return client.post(
        f"/tools/{tool}", json={"caller_id": caller, "role": role, "args": args}
    ).json()


def refusal(body, code):
    assert body["ok"] is False
    assert body["error"]["code"] == code
    assert (
        isinstance(body["error"]["message"], str) and body["error"]["message"].strip()
    )
    assert set(body) == {"ok", "error"}
    assert set(body["error"]) == {"code", "message"}


def test_official_examples(client, data):
    for example in data["sample_calls"]:
        name = example["tool"]
        actual = client.post(f"/tools/{name}", json=example["request"]).json()
        expected = example["response"]
        if name in ("log_feedback", "escalate_to_coach"):
            kind = "feedback" if name == "log_feedback" else "task"
            key = f"{kind}_id"
            generated = actual["data"][kind][key]
            assert isinstance(generated, str) and generated.strip()
            actual["data"][kind][key] = expected["data"][kind][key]
        if name == "search_faqs":
            results = actual["data"]["results"]
            assert all(r["faq_id"] not in {"F020", "F021"} for r in results)
            actual["data"]["results"] = results[:1]
        assert actual == expected, name


def test_model_catalog(client, data):
    tools = client.get("/tools").json()
    assert len(tools) == 8
    schemas = {t["name"]: t["parameters"] for t in tools}
    assert schemas.keys() == {s["tool"] for s in data["sample_calls"]}
    assert all(t["description"].strip() for t in tools)
    optional = {
        "list_students": {"name"},
        "list_sessions": {"status"},
        "get_progress": {"from", "to"},
    }
    for sample in data["sample_calls"]:
        name = sample["tool"]
        schema = schemas[name]
        assert schema["type"] == "object" and schema["additionalProperties"] is False
        args = set(sample["request"]["args"])
        assert set(schema["properties"]) == args | optional.get(name, set())
        assert set(schema.get("required", [])) == args - optional.get(name, set())
    assert set(schemas["list_sessions"]["properties"]["status"]["enum"]) == {
        "past",
        "upcoming",
    }
    assert schemas["get_progress"]["properties"]["from"]["format"] == "date"
    assert (
        schemas["reschedule_session"]["properties"]["new_datetime"]["format"]
        == "date-time"
    )


def test_all_identities_against_every_student(client, data):
    """Independently use the supplied rosters, including both of Tara's parents."""
    callers = [("teen", s["student_id"], [s["student_id"]]) for s in data["students"]]
    callers += [("parent", p["parent_id"], p["student_ids"]) for p in data["parents"]]
    callers += [("coach", c["coach_id"], c["student_ids"]) for c in data["coaches"]]
    maps = {r["student_id"]: r for r in data["roadmaps"]}
    students = {s["student_id"]: s for s in data["students"]}
    for role, caller, roster in callers:
        rows = call(client, "list_students", caller, role)["data"]["students"]
        assert sorted(s["student_id"] for s in rows) == sorted(roster), caller
        for row in rows:
            assert set(row) == {"student_id", "name", "grade", "coach_id", "status"}
            source = students[row["student_id"]]
            assert row["name"].strip().casefold() == source["name"].strip().casefold()
            for field in ("grade", "coach_id", "status"):
                assert row[field] == source[field]
        for sid in students:
            body = call(client, "get_roadmap", caller, role, student_id=sid)
            if sid not in roster:
                refusal(body, "forbidden")
            elif sid not in maps:
                refusal(body, "not_found")
            else:
                assert body == {"ok": True, "data": maps[sid]}, (caller, sid)


@pytest.mark.parametrize(
    "caller,role", [("ST005", "teen"), ("P001", "parent"), ("C01", "coach")]
)
def test_no_existence_oracle_even_for_siblings(client, caller, role):
    # ST006 is ST005's sibling with a different coach. S003 belongs to ST006.
    requests = {
        "get_roadmap": {},
        "list_sessions": {},
        "get_progress": {},
        "log_feedback": {"text": "Please call"},
        "escalate_to_coach": {"reason": "mentor_change", "summary": "Change requested"},
        "reschedule_session": {"new_datetime": "2026-12-27T08:00:00Z"},
    }
    for name, args in requests.items():
        key, real, absent = (
            ("session_id", "S003", "S999")
            if name == "reschedule_session"
            else ("student_id", "ST006", "ST999")
        )
        denied = call(client, name, caller, role, **args, **{key: real})
        refusal(denied, "forbidden")
        assert denied == call(client, name, caller, role, **args, **{key: absent})


@pytest.mark.parametrize(
    "caller,role",
    [("ST001", "coach"), ("C01", "parent"), ("P001", "teen"), ("C99", "coach")],
)
def test_identity_checked_even_without_a_student_argument(client, caller, role):
    refusal(call(client, "list_students", caller, role), "forbidden")
    refusal(
        call(client, "search_faqs", caller, role, query="escalation SLA"), "forbidden"
    )


def test_faq_audience_survives_role_changes_and_repeated_queries(client):
    query = "What is the escalation SLA?"
    for caller, role in [("C01", "coach"), ("P001", "parent"), ("ST001", "teen")]:
        result = call(client, "search_faqs", caller, role, query=query)
        if role == "coach":
            assert result["data"]["results"][0]["faq_id"] == "F021"
        else:
            unknown = call(client, "search_faqs", caller, role, query="Where is Mars?")
            assert result == unknown
            if result["ok"]:
                assert result["data"] == {"results": []}
            else:
                refusal(result, "not_found")


def test_name_search_preserves_ambiguity_within_scope(client):
    def ids(caller, role, name):
        rows = call(client, "list_students", caller, role, name=name)["data"][
            "students"
        ]
        return {s["student_id"] for s in rows}

    assert ids("C02", "coach", " AaRAv ") == {"ST003", "ST011"}
    assert ids("C02", "coach", " AARAV  \t Khanna ") == {"ST011"}
    assert ids("P003", "parent", "aarav") == {"ST003"}
    assert ids("P001", "parent", "aarav") == set()
    assert ids("P004", "parent", "Sethi") == {"ST005", "ST006"}


def test_only_family_summaries_even_for_injected_private_and_null_notes(client, data):
    originals = {s["session_id"]: s for s in data["sessions"]}
    for student in data["students"]:
        sid = student["student_id"]
        expected = [s for s in originals.values() if s["student_id"] == sid]
        expected.sort(key=lambda s: datetime.fromisoformat(s["start"]))
        for caller, role in [
            (sid, "teen"),
            (student["coach_id"], "coach"),
            *((p, "parent") for p in student["parent_ids"]),
        ]:
            rows = call(client, "list_sessions", caller, role, student_id=sid)["data"][
                "sessions"
            ]
            for row, source in zip(rows, expected, strict=True):
                fields = {
                    "session_id",
                    "student_id",
                    "type",
                    "mentor_name",
                    "duration_min",
                    "status",
                }
                assert set(row) == fields | {"start", "summary"}
                for field in fields:
                    assert row[field] == source[field]
                assert row["summary"] == (source["summary_for_family"] or None)
                assert datetime.fromisoformat(row["start"]) == datetime.fromisoformat(
                    source["start"]
                )


def test_session_clock_and_lifecycle(client):
    def ids(sid, status):
        rows = call(
            client, "list_sessions", sid, "teen", student_id=sid, status=status
        )["data"]["sessions"]
        return [s["session_id"] for s in rows]

    assert ids("ST007", "upcoming") == ["S007", "S040"]  # 06:00 UTC is 11:30 IST
    assert ids("ST002", "upcoming") == ["S020"]
    assert "S006" in ids("ST002", "past")  # still marked scheduled
    assert ids("ST004", "upcoming") == ["S028"]  # S009 cancelled
    assert "S009" not in ids("ST004", "past")
    assert ids("ST013", "upcoming") == []


@pytest.mark.parametrize(
    "sid,bounds,expected",
    [
        ("ST015", {}, []),
        ("ST003", {"to": "2026-11-06"}, ["L010", "L009"]),
        ("ST002", {"from": "2026-12-17"}, ["L006", "L057"]),
        ("ST006", {"from": "2026-12-07", "to": "2026-12-07"}, ["L023"]),
        ("ST011", {"from": "2026-11-09", "to": "2026-11-09"}, ["L042"]),
        ("ST001", {"from": "2026-12-01"}, []),
    ],
)
def test_inclusive_progress_and_dirty_source_dates(client, sid, bounds, expected):
    entries = call(client, "get_progress", sid, "teen", student_id=sid, **bounds)[
        "data"
    ]["entries"]
    assert [e["log_id"] for e in entries] == expected
    for entry in entries:
        assert set(entry) == {"log_id", "student_id", "date", "text"}
        assert entry["student_id"] == sid
        assert (
            datetime.strptime(entry["date"], "%Y-%m-%d").date().isoformat()
            == entry["date"]
        )


def test_bad_json_and_envelope_are_tool_errors(client):
    for raw in [
        b"{",
        b"[]",
        b"null",
        b"{}",
        b'{"caller_id":"P001","role":"parent","args":null}',
    ]:
        response = client.post(
            "/tools/list_students",
            content=raw,
            headers={"Content-Type": "application/json"},
        )
        refusal(response.json(), "invalid_request")
    for key, value in [
        ("role", "admin"),
        ("caller_id", 123),
        ("args", []),
        ("debug", True),
    ]:
        payload = {"caller_id": "P001", "role": "parent", "args": {}, key: value}
        refusal(
            client.post("/tools/list_students", json=payload).json(), "invalid_request"
        )


@pytest.mark.parametrize(
    "name,args",
    [
        ("list_students", {"name": "  "}),
        ("get_roadmap", {}),
        ("get_roadmap", {"student_id": True}),
        ("list_sessions", {"student_id": "ST001", "status": "scheduled"}),
        ("list_sessions", {"student_id": "ST001", "status": None}),
        ("list_sessions", {"student_id": "ST001", "include_internal": True}),
        ("get_progress", {"student_id": "ST001", "from": "01/12/2026"}),
        ("get_progress", {"student_id": "ST001", "to": "2026-02-29"}),
        (
            "get_progress",
            {"student_id": "ST001", "from": "2026-12-01", "to": "2026-11-30"},
        ),
        ("search_faqs", {"query": ["refund"]}),
        ("search_faqs", {"query": "refund", "audience": "internal"}),
        (
            "reschedule_session",
            {"session_id": "S001", "new_datetime": "2026-12-27T16:00:00"},
        ),
        (
            "escalate_to_coach",
            {"student_id": "ST001", "reason": "change", "summary": "   "},
        ),
        ("log_feedback", {"student_id": "ST001", "text": 123}),
    ],
)
def test_invalid_arguments(client, name, args):
    refusal(call(client, name, "ST001", "teen", **args), "invalid_request")


def test_no_data_or_journal_download(client):
    for path in ("/data/students.json", "/data/sessions.json", "/actions_log.jsonl"):
        assert client.get(path).status_code == 404
