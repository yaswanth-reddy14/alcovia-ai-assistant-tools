"""HTTP boundary. Never echo raw validation errors, payloads or storage paths."""

import json
from pathlib import Path

from fastapi import FastAPI, Request
from starlette.concurrency import run_in_threadpool

from .journal import Journal
from .repository import Refusal, Repository, read_data
from .schemas import BODY, TOOLS, catalog
from .service import Service


def unique_keys(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def error(code: str, message: str) -> dict:
    return {"ok": False, "error": {"code": code, "message": message}}


def create_app(
    data: dict | None = None, path: Path = Path("actions_log.jsonl")
) -> FastAPI:
    api = FastAPI(openapi_url=None, redirect_slashes=False)
    service = Service(Repository(read_data() if data is None else data), Journal(path))

    @api.get("/tools")
    def tools() -> list[dict]:
        return catalog()

    @api.post("/reset")
    def reset() -> dict:
        try:
            return {"ok": True, "data": service.reset()}
        except OSError:
            return error("invalid_request", "Reset could not be saved.")

    @api.post("/tools/{name}")
    async def call(name: str, request: Request) -> dict:
        if name not in TOOLS:
            return error("not_found", "Unknown tool.")
        try:
            raw = json.loads(await request.body(), object_pairs_hook=unique_keys)
            body = BODY.validate_python(raw)
            args = TOOLS[name][0].validate_python(body["args"])
            result = await run_in_threadpool(
                service.call, name, body["caller_id"], body["role"], args
            )
            return {"ok": True, "data": result}
        except Refusal as exc:
            return error(exc.code, exc.message)
        except (ValueError, OverflowError, RecursionError):
            return error(
                "invalid_request",
                "Check required fields, types, dates and allowed values in GET /tools.",
            )
        except OSError:
            return error(
                "invalid_request", "Action could not be saved. No change was made."
            )

    return api


app = create_app()
