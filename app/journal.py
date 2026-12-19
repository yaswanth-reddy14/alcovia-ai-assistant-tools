"""Single-process journal. Publish one complete file before changing memory."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .repository import Repository


class Journal:
    def __init__(self, path: Path):
        self.path = path

    def replay(self, repo: Repository) -> None:
        if self.path.exists():
            for line in self.path.read_bytes().splitlines():
                self.apply(repo, json.loads(line))

    @staticmethod
    def apply(repo: Repository, entry: dict) -> None:
        if entry["tool"] == "reschedule_session":
            moved = entry["data"]["session"]
            key = moved["session_id"]
            repo.sessions[key] = {**repo.sessions[key], "start": moved["start"]}
            repo.moves[moved["student_id"], entry["at"][:7]] += 1

    def append(self, repo: Repository, entry: dict) -> None:
        before = self.path.read_bytes() if self.path.exists() else b""
        self.replace(before + json.dumps(entry).encode() + b"\n")
        self.apply(repo, entry)

    def replace(self, content: bytes) -> None:
        # Copy-on-write is inexpensive here and keeps failed writes out of the log.
        with NamedTemporaryFile(
            dir=self.path.parent, prefix=".actions-", suffix=".tmp", delete=False
        ) as temp:
            try:
                temp.write(content)
                temp.flush()
                os.fsync(temp.fileno())
                temp.close()  # Windows requires closing before rename.
                os.replace(temp.name, self.path)
            except OSError:
                temp.close()
                Path(temp.name).unlink(missing_ok=True)
                raise
