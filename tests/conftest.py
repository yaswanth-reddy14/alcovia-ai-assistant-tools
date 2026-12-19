import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def data():
    root = Path(__file__).resolve().parents[1] / "data"
    return {
        p.stem: json.loads(p.read_text(encoding="utf-8")) for p in root.glob("*.json")
    }


@pytest.fixture
def journal(tmp_path):
    return tmp_path / "actions_log.jsonl"


@pytest.fixture
def client(data, journal):
    with TestClient(create_app(data, journal)) as session:
        yield session
