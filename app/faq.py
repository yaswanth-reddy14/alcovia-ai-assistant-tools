"""Match the same small vocabulary of intents in questions and user queries."""

import re

_MOVE = (
    (
        r"re ?schedul\w*|rebook\w*|postpon\w*|minimum notice|how much notice|"
        r"(mov(e|ing)|shift(ing)?|chang(e|ing)|switch(ing)?) (\w+ ){0,4}"
        r"(sessions?|appointments?|slots?|timings?)|session (date|time) change"
    ),
)
_DURATION = (
    r"how long (is|are|does|do)|duration|length|minutes|lasts?",
    r"sessions?|check ins?|one on one|1 on 1",
)
_CHANGE_MENTOR = (r"mentors?", r"change|switch|new|different|replace|swap")

# Each row is an intent. Require every group in the row, so e.g. changing
# a coach won't match changing a mentor or contacting a coach. Answers are
# never searched: incidental mentions and instructions in them are irrelevant.
_INTENTS = (
    (
        (
            r"^what is (the )?(alcovia( program(me)?)?|program(me)?)$|^alcovia$|"
            r"age range|what ages|how long is the (alcovia )?program(me)?$"
        ),
    ),
    _MOVE,
    (r"refund\w*|money back|reimburse\w*",),
    _DURATION,
    (
        r"miss(es|ed|ing)?|no show|skip\w*|(fail to|cannot|can t|unable to) attend",
        r"sessions?|appointments?|no show",
    ),
    (r"coach\w*", r"contact|reach|message|reply|respond|response|talk|speak|connect"),
    (
        r"progress reports?|monthly reports?|parents?",
        r"updates?|reports?|how often",
    ),
    (r"app", r"download\w*|install\w*|link|get the app"),
    (
        r"workshops?",
        r"held|when|time\w*|schedule|days?|dates?|saturdays?|how often|^workshops?$",
    ),
    _CHANGE_MENTOR,
    (
        r"paus\w*|freez\w*|on hold|exam break|take a break",
        r"program(me)?|alcovia|enrol+ment|exams?|travel|^pause$|take a break",
    ),
    (r"roadmaps?|road maps?|milestones?",),
    (r"progress", r"track\w*|log\w*|monitored|measured|record\w*|^progress$"),
    (
        (
            r"^payments?$|payment (methods?|options?|modes?|plans?)|how (can|do) (i|we) pay|"
            r"pay (by|in|with|using)|upi|instal+ments?|net banking|accept (credit |debit )?cards?"
        ),
    ),
    (
        r"siblings?|second child|two children|brother|sister",
        r"discount\w*|off|less|fees?|second child|two children",
    ),
    (
        (
            r"winter break|winter holidays?|holiday break|year end break|blackout|"
            r"new year|christmas|december 30|30 december"
        ),
    ),
    (
        r"privacy|confidential\w*|data|personal information|student (records|details|information)|my progress",
        r"protect\w*|privacy|confidential\w*|see|access|view|visible|shared|safe",
    ),
    (
        r"retention|renewal\w*|without approval|coaches?|coach",
        r"discount\w*|off|approv\w*",
    ),
    (r"escalat\w*|sla|service level agreement",),
    (
        r"whats ?app|support",
        r"hours?|tim\w*|available|open|close|when|whats ?app support",
    ),
    (r"certificat\w*|portfolio",),
    (r"university|college", r"appl\w*|admissions?"),
)


def _normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _topics(text: str) -> set[tuple[str, ...]]:
    matches: set[tuple[str, ...]] = {
        patterns
        for patterns in _INTENTS
        if all(re.search(rf"\b(?:{pattern})\b", text) for pattern in patterns)
    }
    # In a request to move a mentor appointment, "how long" refers to notice.
    if _MOVE in matches:
        matches.difference_update({_DURATION, _CHANGE_MENTOR})
    return matches


def search(faqs: list[dict], role: str, query: str) -> list[dict]:
    """Return only current, visible FAQ answers with positive topic evidence."""
    current: dict[str, dict] = {}
    ambiguous: set[str] = set()
    for row in faqs:
        audience = row.get("audience")
        if audience != "all" and not (role == "coach" and audience == "internal"):
            continue
        key = _normalize(row["question"])
        if key not in current or row["updated_at"] > current[key]["updated_at"]:
            current[key] = row
            ambiguous.discard(key)
        elif (
            row["updated_at"] == current[key]["updated_at"]
            and row["answer"] != current[key]["answer"]
        ):
            ambiguous.add(key)

    text = _normalize(query)
    topics = _topics(text)
    ranked = []
    for question, row in current.items():
        overlap = topics & _topics(question)
        if question not in ambiguous and (text == question or overlap):
            ranked.append((text == question, len(overlap), row))
    ranked.sort(key=lambda item: (-int(item[0]), -item[1], item[2]["faq_id"]))
    fields = ("faq_id", "question", "answer", "updated_at")
    return [{field: row[field] for field in fields} for _, _, row in ranked]
