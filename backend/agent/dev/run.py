"""Shared setup for running the agent against a team fixture.

Every run uses a fresh temporary database (WARDEN_DB), so it never touches backend/warden.db.
"""

from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from typing import Iterator

from backend.database import initialize
from backend.execution import integration as team_integration
from backend.simulator.scenarios import SCENARIOS
from backend.simulator.telemetry import load_fixture

from .gateway_stub import stand_in_gateway


def scenario_names() -> list[str]:
    from .fixtures import AGENT_SCENARIOS

    return [*SCENARIOS, *AGENT_SCENARIOS]


@contextmanager
def scenario_database(name: str) -> Iterator[str]:
    """A temporary database loaded with the named fixture, and the stand-in gateway registered."""
    from .fixtures import AGENT_SCENARIOS, load_agent_scenario

    previous_db = os.environ.get("WARDEN_DB")
    previous = (team_integration.agent_adapter, team_integration.security_adapter)
    with tempfile.TemporaryDirectory(prefix="warden-agent-") as tmp:
        os.environ["WARDEN_DB"] = os.path.join(tmp, "warden.db")
        try:
            initialize()
            if name in AGENT_SCENARIOS:
                load_agent_scenario(name)
            else:
                load_fixture(name)
            from backend.agent.integration import agent_adapter

            team_integration.configure(agent=agent_adapter, gateway=stand_in_gateway)
            yield os.environ["WARDEN_DB"]
        finally:
            team_integration.configure(agent=previous[0], gateway=previous[1])
            if previous_db is None:
                os.environ.pop("WARDEN_DB", None)
            else:
                os.environ["WARDEN_DB"] = previous_db
