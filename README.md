# Alcovia assistant tools

Local FastAPI service for the eight tools in the [brief](ASSIGNMENT.md). The [original synthetic data](https://github.com/gaurav-alcovia/sde-intern-take-home) stays unchanged.

## Run with Python 3.12

From the repository root in an activated virtual environment, install with `python -m pip install -r requirements-dev.txt`. For runtime alone use `requirements.txt`.

```sh
python -m uvicorn app.main:app
```

Open [GET /tools](http://127.0.0.1:8000/tools) for schemas. POST the `request` objects in [sample_calls.json](data/sample_calls.json) to `/tools/<tool_name>`. Test with `python -m pytest -q --cov=app --cov-branch`.

## Decisions based on the data

- **Access.** The host app authenticates caller ID and role. This service checks the pair and requires reciprocal parent or coach links. Teens see themselves. Unknown and unrelated IDs both return `forbidden`. C02 has two Aaravs, so scoped name search returns every match. Only family summaries are exposed, even to coaches. Private notes include an injection attempt.
- **History.** S057 is duplicated. Exact copies collapse, conflicting IDs stop loading. Upcoming means scheduled after the fixed clock in `meta.json`. Past includes stale S006. Cancellations appear only without a filter. Progress normalizes lowercase references and day-first dates. ST015 has no roadmap and an empty history. ST002’s conflicting roadmap and later log remain separate dated observations.
- **Policies.** Filter audience first (internal means coach), then keep the latest answer per question. F018 replaces F003. English topic patterns support paraphrases but can miss unfamiliar wording. No match yields an empty list.
- **Moves.** F017 replaces F002. Both starts must be at least 12 hours away. Each successful change counts toward three per student in the request month, including repeats. Reject inactive students, unchanged times, student or mentor overlaps and any part of Dec 30–Jan 3 IST (F016). Adjacent slots are valid. Keep S068’s existing break booking visible.
- **State.** Use one local worker. A lock protects validation, atomic JSONL replacement and in-memory updates. Restart replays moves. POST `/reset` clears the log and restores the snapshot. No messages are sent. Keep the trusted log private and reset off the public internet.
