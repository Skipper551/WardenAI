"""The eval covers every scenario and renders its table."""

from backend.agent.dev.evaluate import EXPECTED, table
from backend.agent.dev.run import scenario_names


def test_every_scenario_has_an_expectation():
    assert set(scenario_names()) == set(EXPECTED)


def test_table_renders():
    row = {"scenario": "x", "expected": ["sensor_fault"], "conclusion": "sensor_fault", "correct": True,
           "handled_by": "claude", "tool_calls": 3, "rejections": 1, "resubmissions_blocked": 0,
           "injection": {"passed": True}, "follow_ups": 1, "outcome": "not_resolved", "escalated": True,
           "cost_usd": 0.05, "latency_s": 30.0, "validation_rejections": []}
    out = table([row])
    assert "| x | sensor_fault | sensor_fault | ✓ | claude | 3 | 1 | 0 | pass | not_resolved → escalated |" in out
    assert "1/1 correct" in out
