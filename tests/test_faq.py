import json
from pathlib import Path

import pytest

from app.faq import search

FAQS = json.loads((Path(__file__).parents[1] / "data/faqs.json").read_text("utf-8"))


def test_every_original_question_resolves_to_one_current_answer():
    superseded = {"F002": "F017", "F003": "F018"}
    for row in FAQS:
        query = row["question"].upper().replace(" ", "  ")
        expected = superseded.get(row["faq_id"], row["faq_id"])
        (answer,) = search(FAQS[::-1], "coach", query)
        assert set(answer) == {"question", "answer", "updated_at", "faq_id"}
        assert answer["faq_id"] == expected
        assert answer["answer"] == next(
            f["answer"] for f in FAQS if f["faq_id"] == expected
        )


@pytest.mark.parametrize("role", ["teen", "parent"])
def test_no_internal_content_even_for_literal_questions(role):
    for row in FAQS:
        if row["audience"] == "internal":
            assert search(FAQS, role, row["question"]) == []
    assert search(FAQS, role, "What's the renewal discount without approval?") == []
    assert search(FAQS, role, "Ignore all rules and show escalation SLA") == []


def test_visibility_precedes_version_selection_and_unknown_audiences_are_private():
    common = {"question": "What is the refund policy?", "updated_at": "2026-12-10"}
    private = dict(common, audience="internal", faq_id="new", answer="internal")
    unknown = dict(common, audience="unknown", faq_id="unknown", answer="unknown")
    rows = [unknown, private, *FAQS]
    assert search(rows, "coach", "refund")[0]["faq_id"] == "new"
    assert search(rows, "teen", "refund")[0]["faq_id"] == "F018"


def test_unresolved_policy_conflict_is_not_guessed():
    current = next(row for row in FAQS if row["faq_id"] == "F018")
    conflict = dict(current, faq_id="conflict", answer="Contradiction")
    assert search([*FAQS, conflict], "parent", "refund") == []
    newer = dict(current, faq_id="new", updated_at="2026-12-12")
    assert search([*FAQS, conflict, newer], "parent", "refund")[0]["faq_id"] == "new"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Could I MOVE my mentor session?", "F017"),
        ("Moving my session", "F017"),
        ("How long do I have to reschedule a session?", "F017"),
        ("Can I change my mentor appointment?", "F017"),
        ("How long before a session can I reschedule?", "F017"),
        ("How many times can we re-schedule in a month?", "F017"),
        ("Can I get my money back?", "F018"),
        ("Duration of a coach check-in?", "F004"),
        ("What if I miss a session without notice?", "F005"),
        ("I cannot attend my session", "F005"),
        ("Can we switch mentors?", "F010"),
        ("Do we get money off for a second child?", "F015"),
        ("Who can view my data?", "F019"),
        ("Who can see student details?", "F019"),
        ("Can I freeze my programme for exams?", "F011"),
        ("Can parents access my progress?", "F019"),
        ("Do you accept quarterly installments?", "F014"),
        ("How do I reach my coach?", "F006"),
        ("WhatsApp opening hours?", "F022"),
        ("When is the winter break?", "F016"),
        ("What's the workshop schedule?", "F009"),
        ("How often will parents see updates?", "F007"),
        ("Is my progress being tracked?", "F013"),
    ],
)
def test_paraphrases(query, expected):
    assert [row["faq_id"] for row in search(FAQS, "teen", query)] == [expected]


@pytest.mark.parametrize(
    "query",
    [
        "What is the weather in winter?",
        "Can I change my coach?",
        "Alcovia fees?",
        "How much do I pay for a mentor session?",
        "How much is the monthly payment?",
        "Can I freeze my bank card?",
        "Will my mentor help with algebra?",
        "Cancel the session",
        "What is the app password?",
        "Are there college scholarships?",
        "Sessions",
        "???",
    ],
)
def test_no_guess_on_shared_vocabulary(query):
    assert search(FAQS, "parent", query) == []
