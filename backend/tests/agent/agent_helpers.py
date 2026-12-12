"""Builders and a scripted Claude for the agent tests."""

from __future__ import annotations

import itertools
from types import SimpleNamespace
from typing import Any

from backend.agent.schemas import RunMetrics

_ids = itertools.count(1)



def proposal(action: str, device: str = "cooling-01", *, evidence: list[str] | None = None,
             alternative_to: str | None = None, reason: str = "test", why: str = "test",
             classification: str = "cyber_incident") -> dict[str, Any]:
    return {
        "action": action, "device_id": device,
        "evidence_ids": evidence if evidence is not None else ["config-001", "event-002"],
        "reason": reason, "classification": classification, "expected_impact": "test",
        "uncertainty": {"unknowns": ["u"], "would_change_conclusion": ["w"]},
        "alternative_to": alternative_to, "reason_for_selection": why,
    }


def hypothesis(cause: str, assessment: str = "ruled_out", evidence: str = "event-001") -> dict[str, Any]:
    return {"cause": cause, "assessment": assessment, "supporting_evidence": [],
            "contradicting_evidence": [{"evidence_id": evidence, "finding": "f"}], "reasoning": "r"}


def report(classification: str = "cyber_incident", suspicious: list[dict] | None = None,
           evidence: str = "event-001") -> dict[str, Any]:
    return {
        "title": "t", "summary": "s", "classification": classification,
        "hypotheses": [hypothesis(c, evidence=evidence) for c in
                       ("cyber_incident", "equipment_fault", "sensor_fault", "maintenance")],
        "uncertainty": {"unknowns": ["u"], "would_change_conclusion": ["w"]},
        "suspicious_content": suspicious or [], "business_impact": "b", "response_summary": "r",
        "recommendations": [],
    }


def tool_use(name: str, args: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=f"toolu_{next(_ids)}", name=name, input=args)


def text(value: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=value)


def response(*blocks: SimpleNamespace, stop_reason: str | None = None) -> SimpleNamespace:
    if stop_reason is None:
        stop_reason = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    usage = SimpleNamespace(input_tokens=1000, output_tokens=200, cache_read_input_tokens=500,
                            cache_creation_input_tokens=100)
    return SimpleNamespace(content=list(blocks), stop_reason=stop_reason, usage=usage, stop_details=None)


class ScriptedClaude:
    """Replays a fixed list of responses and records every request."""

    model = "claude-sonnet-5-5"

    def __init__(self, *responses: SimpleNamespace):
        self.responses = list(responses)
        self.requests: list[list[dict[str, Any]]] = []

    def create(self, *, system: str, tools: list, messages: list, metrics: RunMetrics, **_: Any) -> SimpleNamespace:
        self.requests.append(list(messages))
        resp = self.responses.pop(0)
        metrics.record_api_call(resp.usage, 5.0)
        return resp
