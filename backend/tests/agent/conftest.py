"""Fixtures for the agent tests: an isolated database and fixture loading."""

import pytest

from backend.database import initialize
from backend.simulator.telemetry import load_fixture


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("WARDEN_DB", str(tmp_path / "test.db"))
    monkeypatch.setenv("AGENT_LOG_FILE", str(tmp_path / "invocations.jsonl"))
    initialize()
    return tmp_path


@pytest.fixture
def load():
    def _load(name: str) -> None:
        from backend.agent.dev.fixtures import AGENT_SCENARIOS, load_agent_scenario

        load_agent_scenario(name) if name in AGENT_SCENARIOS else load_fixture(name)
    return _load
