"""How the agent plugs into the team backend (backend/execution/INTEGRATION.md).

Register from trusted server startup code, together with Person 3's gateway:

    from backend.execution import integration
    from backend.agent.integration import agent_adapter
    integration.configure(agent=agent_adapter, gateway=security_gateway)

`agent_adapter(message)` runs one investigation and returns the proposals the gateway
accepted in its dry run; POST /api/agent then submits each one through the executor, which
asks the gateway again and enforces scope and approval.
"""

from __future__ import annotations

from typing import Any

from backend.execution import integration as team_integration

from .claude_client import ClaudeClient
from .orchestrator import AgentSession
from .tools import EventSink


def registered_gateway():
    """The gateway registered with the backend, or None (then every proposal is blocked)."""
    return team_integration.security_adapter


def new_session(*, authorised_actions: set[str] | None = None, on_event: EventSink | None = None,
                model: str | None = None, effort: str | None = None, **kwargs: Any) -> AgentSession:
    claude_kwargs = {k: v for k, v in (("model", model), ("effort", effort)) if v is not None}
    return AgentSession(ClaudeClient(**claude_kwargs), registered_gateway(), authorised_actions=authorised_actions,
                        on_event=on_event, **kwargs)


def agent_adapter(message: str) -> list[dict[str, Any]]:
    """The `agent(message) -> iterable[ActionProposal | dict]` adapter in INTEGRATION.md."""
    result = new_session().send(message)
    return [p.model_dump() for p in result.final_proposals()]
