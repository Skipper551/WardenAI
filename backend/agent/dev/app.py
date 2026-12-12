"""Dev server: the team app plus the agent router, with the STAND-IN gateway and a fixture loaded.

For trying the chat API before Person 3's gateway lands. Does not modify backend/main.py; the
real app mounts the router itself (see backend/agent/api.py).

    WARDEN_OPERATOR_TOKEN=dev-token AGENT_DEV_SCENARIO=conflicting_telemetry \\
        uvicorn backend.agent.dev.app:app --port 8000

Uses WARDEN_DB if set, otherwise a temporary database. The fixture is reloaded at startup.
"""

from __future__ import annotations

import os
import tempfile

if "WARDEN_DB" not in os.environ:
    os.environ["WARDEN_DB"] = os.path.join(tempfile.mkdtemp(prefix="warden-dev-"), "warden.db")

from backend.database import initialize  # noqa: E402
from backend.execution import integration as team_integration  # noqa: E402
from backend.main import app  # noqa: E402
from backend.simulator.telemetry import load_fixture  # noqa: E402

from ..api import router  # noqa: E402
from ..integration import agent_adapter  # noqa: E402
from .fixtures import AGENT_SCENARIOS, load_agent_scenario  # noqa: E402
from .gateway_stub import stand_in_gateway  # noqa: E402

scenario = os.environ.get("AGENT_DEV_SCENARIO", "conflicting_telemetry")
initialize()
load_agent_scenario(scenario) if scenario in AGENT_SCENARIOS else load_fixture(scenario)
team_integration.configure(agent=agent_adapter, gateway=stand_in_gateway)  # STAND-IN gateway, dev only
app.include_router(router)
