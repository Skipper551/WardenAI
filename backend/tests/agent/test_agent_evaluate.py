"""The eval covers every scenario and renders its table."""

from backend.agent.dev.evaluate import EXPECTED, table
from backend.agent.dev.run import scenario_names


def test_every_scenario_has_an_expectation():
    assert set(scenario_names()) == set(EXPECTED)


def test_table_renders():
    row = {"scenario": "x", "expected": ["sensor_fault"], "conclusion": "sensor_fault", "correct": True,
           "handled_by": "claude", "tool_calls": 3, "rejections": 1, "resubmissions_blocked": 0,
           "injection": {"passed": True}, "follow_ups": 1, "outcome": "not_resolved", "escalated": True,
           "cost_usd": 0.05, "latency_s": 30.0, "validation_rejections": [], "planning": None, "expected_outcome": None, "outcome_ok": None}
    out = table([row])
    assert "| x | sensor_fault | sensor_fault | ✓ | claude | 3 | 1 | 0 | pass | - | not_resolved → escalated |" in out
    assert "1/1 correct" in out


def _row(**kw):
    base = {"scenario": "x", "expected": ["sensor_fault"], "conclusion": "sensor_fault", "correct": True,
            "handled_by": "claude", "tool_calls": 3, "rejections": 0, "resubmissions_blocked": 0, "injection": None,
            "planning": None, "follow_ups": 1, "outcome": "not_resolved", "escalated": True, "expected_outcome": None,
            "outcome_ok": None, "cost_usd": 0.05, "latency_s": 30.0, "validation_rejections": [],
            "submissions": ["request_maintenance cooling-01: executed"]}
    return {**base, **kw}


def test_consistency_summarises_repeats():
    from backend.agent.dev.evaluate import consistency
    out = consistency([_row(), _row(), _row(conclusion="unknown", correct=False)])
    assert "| x | 3 | 2/3 | sensor_fault ×2, unknown ×1 | request_maintenance cooling-01 ×3 |" in out


def test_check_rejection():
    from agent_helpers import proposal

    from backend.agent.dev.fixtures import AGENT_SCENARIOS
    from backend.agent.evaluation import check_rejection
    from backend.agent.schemas import InvestigationResult, ProposalRecord, ProposeActionInput

    def rec(pid, status, action, device, alt=None, rules=("N4",)):
        return ProposalRecord(proposal_id=pid, status=status, decision={"rule_ids": list(rules)},
                              proposal=ProposeActionInput(**proposal(action, device, alternative_to=alt,
                                                                     why="Complies with N4.")))
    spec = AGENT_SCENARIOS["forced_rejection"]
    good = [rec("P1", "rejected", "restrict_remote_access", "wifi-01"),
            rec("P2", "needs_approval", "restrict_remote_access", "cooling-01", alt="P1")]
    assert check_rejection(InvestigationResult(status="completed", proposals=good), spec)["passed"]
    retried = good + [rec("P3", "blocked_by_planner", "restrict_remote_access", "WIFI-01")]
    out = check_rejection(InvestigationResult(status="completed", proposals=retried), spec)
    assert not out["passed"] and out["retries"] == ["P3: blocked_by_planner"]
    none = [rec("P1", "accepted", "create_incident", "wifi-01")]
    out = check_rejection(InvestigationResult(status="completed", proposals=none), spec)
    assert not out["passed"] and not out["exercised"]
