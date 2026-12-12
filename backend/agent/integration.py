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


def agent_adapter(message: str, *, authorised_actions=None) -> list[dict[str, Any]]:
    """The `agent(message) -> iterable[ActionProposal | dict]` adapter in INTEGRATION.md."""
    result = new_session(authorised_actions=None if authorised_actions is None else set(authorised_actions)).send(message)
    return [p.model_dump() for p in result.final_proposals()] if result.status == "completed" else []


def submit(result: Any, *, actor: str, authorised_actions: list[str] | set[str]) -> list[dict[str, Any]]:
    """Submit a result's accepted proposals through the team executor, as POST /api/agent does.

    Each entry is the executor's answer plus the agent's local id, action and device, which the
    executor's answer leaves out and AgentSession.follow_up needs.
    """
    service = team_integration.service()
    out = []
    for rec in result.proposals:
        if rec.final:
            proposal = rec.proposal.to_team_proposal()
            answer = service.submit(proposal, actor=actor, authorised_actions=list(authorised_actions))
            out.append({"agent_proposal_id": rec.proposal_id, "action": proposal.action,
                        "device_id": proposal.device_id, **answer})
    return out


def approve(submission: dict[str, Any], *, actor: str) -> dict[str, Any]:
    """An operator approves a pending submission (POST /api/approve); returns the updated entry."""
    return {**submission, **team_integration.service().approve(submission["proposal_id"], actor=actor)}
