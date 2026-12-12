"""HTTP router: auth, start, stream, approve with follow-up, chat."""

import json

import pytest
from agent_helpers import ScriptedClaude, proposal, report, response, text, tool_use
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.agent import api, integration
from backend.agent.dev.gateway_stub import stand_in_gateway
from backend.execution import integration as team

TOKEN = {"Authorization": "Bearer t0ken"}


def outcome():
    return {"verdict": "not_resolved", "actions_checked": ["x"],
            "evidence": [{"evidence_id": "event-002", "finding": "unchanged"}], "explanation": "Unchanged.",
            "still_wrong": ["readings disagree"], "next_step": "escalate_to_operator",
            "operator_message": "Inspect the sensor."}


@pytest.fixture
def client(load, monkeypatch):
    load("conflicting_telemetry")
    monkeypatch.setenv("WARDEN_OPERATOR_TOKEN", "t0ken")
    claude = ScriptedClaude(
        response(text("Looking."), tool_use("propose_action", proposal("restrict_remote_access", "cooling-01"))),
        response(tool_use("propose_action", proposal("create_incident"))),
        response(tool_use("generate_report", report(evidence="config-001"))),
        # after approval: follow-up
        response(tool_use("report_outcome", outcome())),
        # chat message
        response(text("The restriction is in place; the readings still disagree.")),
    )
    monkeypatch.setattr(integration, "ClaudeClient", lambda **_: claude)
    monkeypatch.setattr(api, "sessions", api.SessionStore())
    team.configure(agent=integration.agent_adapter, gateway=stand_in_gateway)
    app = FastAPI()
    app.include_router(api.router)
    yield TestClient(app)
    team.configure(agent=None, gateway=None)


def _events(client, sid, after=0):
    with client.stream("GET", f"/api/agent/sessions/{sid}/events?follow=false&after={after}", headers=TOKEN) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        body = "".join(r.iter_text())
    return [json.loads(line[6:]) for line in body.splitlines() if line.startswith("data: ")]


def _wait_idle(client, sid):
    _events(client, sid)  # returns once the agent is idle
    return client.get(f"/api/agent/sessions/{sid}", headers=TOKEN).json()


def test_auth_required(client):
    assert client.post("/api/agent/sessions", json={}).status_code == 401
    assert client.post("/api/agent/sessions", json={}, headers={"Authorization": "Bearer nope"}).status_code == 401


def test_unknown_action_rejected(client):
    r = client.post("/api/agent/sessions", json={"authorised_actions": ["disable_firewall"]}, headers=TOKEN)
    assert r.status_code == 422


def test_503_until_integration_configured(client):
    team.configure(agent=None, gateway=None)
    assert client.post("/api/agent/sessions", json={}, headers=TOKEN).status_code == 503


def test_investigate_approve_follow_up_chat(client):
    r = client.post("/api/agent/sessions", headers=TOKEN, json={
        "message": "Cooling looks wrong", "authorised_actions": ["create_incident", "restrict_remote_access"]})
    assert r.status_code == 202
    sid = r.json()["session_id"]
    state = _wait_idle(client, sid)
    assert state["report"]["classification"] == "cyber_incident"
    assert [(s["action"], s["status"]) for s in state["submissions"]] == [
        ("restrict_remote_access", "pending"), ("create_incident", "executed")]

    events = _events(client, sid)
    types = [e["type"] for e in events]
    for t in ("step_started", "text", "tool_call", "proposal", "report", "submission", "step_finished"):
        assert t in types, t
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert _events(client, sid, after=len(events)) == []  # resume from Last-Event-ID / after

    pending = state["pending_approvals"][0]["proposal_id"]
    assert client.post(f"/api/agent/sessions/{sid}/approvals", json={"proposal_id": "nope"},
                       headers=TOKEN).status_code == 409
    assert client.post(f"/api/agent/sessions/{sid}/approvals", json={"proposal_id": pending},
                       headers=TOKEN).status_code == 202
    state = _wait_idle(client, sid)
    assert state["outcome"]["verdict"] == "not_resolved" and state["escalated"]
    assert all(s["status"] == "executed" for s in state["submissions"])
    later = [e["type"] for e in _events(client, sid, after=len(events))]
    assert {"follow_up", "outcome", "escalation"} <= set(later)

    r = client.post(f"/api/agent/sessions/{sid}/messages", json={"message": "Is it fixed?"}, headers=TOKEN)
    assert r.status_code == 202
    state = _wait_idle(client, sid)
    assert "still disagree" in state["final_text"]


def test_token_query_parameter_for_eventsource(client):
    sid = client.post("/api/agent/sessions", json={"message": "x"}, headers=TOKEN).json()["session_id"]
    _wait_idle(client, sid)
    r = client.get(f"/api/agent/sessions/{sid}/events?follow=false&token=t0ken")
    assert r.status_code == 200 and "data: " in r.text
    assert client.get(f"/api/agent/sessions/{sid}/events?follow=false&token=bad").status_code == 401
