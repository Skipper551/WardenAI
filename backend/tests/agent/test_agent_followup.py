"""Feedback loop: after approved actions run, the agent re-checks and resolves, investigates or escalates."""

import json

import pytest
from agent_helpers import ScriptedClaude, proposal, report, response, text, tool_use
from pydantic import ValidationError

from backend.agent import integration
from backend.agent.dev.gateway_stub import stand_in_gateway
from backend.agent.orchestrator import AgentSession
from backend.agent.schemas import ACTIONS, OutcomeReport
from backend.execution import integration as team


def outcome(verdict="not_resolved", next_step="escalate_to_operator", still_wrong=("readings still disagree",),
            evidence="event-002"):
    return {"verdict": verdict, "actions_checked": ["x"],
            "evidence": [{"evidence_id": evidence, "finding": "still present"}],
            "explanation": "Remote access is restricted; the readings are unchanged.",
            "still_wrong": list(still_wrong), "next_step": next_step,
            "operator_message": "Please inspect the cooling sensor on site."}


@pytest.fixture
def wired():
    team.configure(agent=integration.agent_adapter, gateway=stand_in_gateway)
    yield
    team.configure(agent=None, gateway=None)


def _investigate(load):
    load("conflicting_telemetry")
    return [
        response(tool_use("propose_action", proposal("restrict_remote_access", "cooling-01"))),
        response(tool_use("propose_action", proposal("create_incident"))),
        response(tool_use("generate_report", report(evidence="config-001"))),
    ]


def test_executed_actions_are_verified_then_escalated_when_unresolved(load, wired):
    claude = ScriptedClaude(
        *_investigate(load),
        response(tool_use("get_device_status", {"device_id": "cooling-01"}),
                 tool_use("get_sensor_history", {"device_id": "cooling-01", "metric": None})),
        response(text("Not fixed."), tool_use("report_outcome", outcome())),
    )
    events = []
    session = AgentSession(claude, stand_in_gateway, on_event=events.append)
    result = session.triage_and_investigate()
    submissions = integration.submit(result, actor="op", authorised_actions=ACTIONS)
    assert [s["status"] for s in submissions] == ["pending", "executed"]
    submissions = [integration.approve(s, actor="op") if s["status"] == "pending" else s for s in submissions]
    assert [s["status"] for s in submissions] == ["executed", "executed"]

    follow = session.follow_up(submissions)

    assert follow.status == "completed", follow.error
    assert follow.outcome.verdict == "not_resolved" and follow.escalated
    assert follow.proposals == []
    sent = claude.requests[3][-1]["content"]  # the follow-up message carries the team's verification
    assert "remote_access_restricted" in sent and '"verified"' in sent
    assert [e["type"] for e in events if e["type"] in ("follow_up", "outcome", "escalation")] == [
        "follow_up", "outcome", "escalation"]


def test_investigate_further_then_escalate(load, wired):
    claude = ScriptedClaude(
        *_investigate(load),
        response(tool_use("report_outcome", outcome(next_step="investigate_further"))),
        response(tool_use("propose_action", proposal("request_maintenance", alternative_to=None))),
        response(tool_use("report_outcome", outcome())),
    )
    session = AgentSession(claude, stand_in_gateway)
    result = session.triage_and_investigate()
    subs = integration.submit(result, actor="op", authorised_actions=ACTIONS)
    follow = session.follow_up(subs)
    assert follow.escalated and follow.outcome.next_step == "escalate_to_operator"
    # Only the new proposal goes back to the backend.
    assert [(r.proposal_id, r.proposal.action.value, r.status) for r in follow.proposals] == [
        ("P3", "request_maintenance", "accepted")]


def test_still_investigating_after_max_rounds_is_escalated(load, wired):
    claude = ScriptedClaude(
        *_investigate(load),
        response(tool_use("report_outcome", outcome(next_step="investigate_further"))),
        response(tool_use("report_outcome", outcome(next_step="investigate_further"))),
    )
    session = AgentSession(claude, stand_in_gateway)
    follow = session.follow_up(integration.submit(session.triage_and_investigate(), actor="op",
                                                  authorised_actions=ACTIONS))
    assert follow.escalated and not claude.responses


def test_resolved_is_not_escalated(load, wired):
    claude = ScriptedClaude(
        *_investigate(load),
        response(tool_use("report_outcome", outcome("resolved", "none", ()))),
    )
    session = AgentSession(claude, stand_in_gateway)
    follow = session.follow_up(integration.submit(session.triage_and_investigate(), actor="op",
                                                  authorised_actions=ACTIONS))
    assert follow.outcome.verdict == "resolved" and not follow.escalated


def test_outcome_must_be_consistent():
    with pytest.raises(ValidationError):
        OutcomeReport(**outcome("resolved", "escalate_to_operator"))
    with pytest.raises(ValidationError):
        OutcomeReport(**outcome("not_resolved", "none"))
    with pytest.raises(ValidationError):  # no numeric confidence here either
        OutcomeReport(**{**outcome(), "explanation": "Resolved with 90% confidence."})
