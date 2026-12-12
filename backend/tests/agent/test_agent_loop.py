import json

from backend.agent.orchestrator import AgentSession
from backend.agent.dev.gateway_stub import stand_in_gateway

from agent_helpers import ScriptedClaude, proposal, report, response, text, tool_use


def _results(request):
    return [json.loads(r["content"]) for r in request[-1]["content"] if isinstance(r, dict)
            and r.get("type") == "tool_result"]


def test_routine_state_never_calls_claude(load, isolated):
    load("normal")
    claude = ScriptedClaude()  # any call would fail
    result = AgentSession(claude, stand_in_gateway).triage_and_investigate()
    assert result.status == "handled_by_monitor" and claude.requests == []
    entry = json.loads((isolated / "invocations.jsonl").read_text())
    assert entry["claude_invoked"] is False


def test_rejection_alternative_and_final_proposals(load):
    load("conflicting_telemetry")
    claude = ScriptedClaude(
        response(tool_use("get_sensor_history", {"device_id": "cooling-01", "metric": None}),
                 tool_use("get_configuration_history", {"device_id": None})),
        # Restricting the building network would cut essential services: N4.
        response(tool_use("propose_action", proposal("restrict_remote_access", "wifi-01"))),
        response(tool_use("propose_action", proposal("restrict_remote_access", "wifi-01", why="again"))),
        response(tool_use("propose_action", proposal("restrict_remote_access", "cooling-01", alternative_to="P1",
                                                     why="Complies with N4: only cooling-01 is affected.")),
                 tool_use("propose_action", proposal("create_incident"))),
        response(text("Done."), tool_use("generate_report", report(evidence="config-001"))),
    )
    session = AgentSession(claude, stand_in_gateway)
    result = session.triage_and_investigate()

    assert result.status == "completed", result.error
    statuses = [(r.proposal_id, r.status) for r in result.proposals]
    # wifi-01's policy doesn't allow restrict_remote_access at all, so the executor precheck blocks it first.
    assert statuses == [("P1", "rejected"), ("P2", "blocked_by_planner"), ("P3", "needs_approval"),
                        ("P4", "accepted")]
    assert _results(claude.requests[2])[0]["status"] == "rejected"
    assert [p.model_dump()["action"] for p in result.final_proposals()] == ["restrict_remote_access",
                                                                           "create_incident"]


def test_gateway_n4_blocks_restricting_a_network_hub(load):
    load("network_disruption")
    from backend.agent.evidence import gateway_context
    from backend.agent.schemas import ProposeActionInput

    p = ProposeActionInput.model_validate(proposal("restrict_remote_access", "wifi-01", evidence=["event-002"]))
    decision = stand_in_gateway(p.to_team_proposal(), gateway_context("x", "wifi-01", None))
    assert decision["decision"] == "BLOCK" and decision["rule_ids"] == ["N4"]


def test_citations_must_exist(load):
    load("conflicting_telemetry")
    claude = ScriptedClaude(
        response(tool_use("propose_action", proposal("create_incident", evidence=["event-999"]))),
        response(tool_use("generate_report", report())),
    )
    result = AgentSession(claude, stand_in_gateway).triage_and_investigate()
    assert "event-999" in _results(claude.requests[1])[0]["error"] and result.proposals == []


def test_no_gateway_means_nothing_is_accepted(load):
    load("conflicting_telemetry")
    claude = ScriptedClaude(response(tool_use("propose_action", proposal("create_incident"))),
                            response(tool_use("generate_report", report())))
    result = AgentSession(claude, None).triage_and_investigate()
    assert result.proposals[0].status == "rejected" and result.final_proposals() == []


def test_adapter_matches_the_integration_contract(load, monkeypatch):
    load("conflicting_telemetry")
    from backend.agent import integration
    from backend.execution import integration as team

    claude = ScriptedClaude(response(tool_use("propose_action", proposal("create_incident"))),
                            response(tool_use("generate_report", report())))
    monkeypatch.setattr(integration, "ClaudeClient", lambda **_: claude)
    team.configure(agent=integration.agent_adapter, gateway=stand_in_gateway)
    try:
        out = integration.agent_adapter("Investigate cooling")
        assert out == [{"action": "create_incident", "device_id": "cooling-01", "parameters": {},
                        "evidence_ids": ["config-001", "event-002"], "reason": "test"}]
        # The backend can submit it as-is.
        from backend.execution.service import ExecutionService
        res = ExecutionService(stand_in_gateway).submit(out[0], actor="op", authorised_actions=["create_incident"])
        assert res["decision"] == "ALLOW"
    finally:
        team.configure(agent=None, gateway=None)
