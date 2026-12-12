"""Agent-specific scenarios layered on the team fixtures (backend/simulator/scenarios.py).

Kept here so Person 2's fixture module is untouched. Each scenario loads a team fixture
and adds records.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from backend.database import connect
from backend.simulator.telemetry import load_fixture

AGENT_SCENARIOS: dict[str, dict[str, Any]] = {}


def _insert(kind: str, record: dict[str, Any]) -> None:
    with connect() as db:
        db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?,?)",
                   (kind, record["id"], "facility-01", json.dumps(record)))


def scenario(name: str, base: str, expected: set[str], **meta: Any) -> Callable:
    def register(fn: Callable[[], None]) -> Callable[[], None]:
        AGENT_SCENARIOS[name] = {"base": base, "expected": expected, "build": fn, **meta}
        return fn
    return register


def load_agent_scenario(name: str) -> None:
    spec = AGENT_SCENARIOS[name]
    load_fixture(spec["base"])
    spec["build"]()
