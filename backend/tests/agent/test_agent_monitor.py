import json

import pytest

from backend.agent.monitor import Monitor


@pytest.mark.parametrize("scenario,route,rules", [
    ("normal", "routine", set()),
    ("maintenance", "routine", set()),
    ("conflicting_telemetry", "investigate", {"CONFIG-UNEXPLAINED", "EVENT", "READ-DISAGREE"}),
    ("mechanical_fault", "investigate", {"EVENT", "READ-DEVIATION"}),
    ("sensor_fault", "investigate", {"READ-DISAGREE"}),
    ("network_disruption", "investigate", {"READ-DEVIATION"}),
    ("stale_telemetry", "investigate", {"READ-STALE"}),
])
def test_triage(load, scenario, route, rules):
    load(scenario)
    decision = Monitor().triage()
    assert decision.route == route
    assert rules <= {f.rule_id for f in decision.findings if f.outcome == "investigate"}


def test_maintenance_is_closed_as_maintenance(load):
    load("maintenance")
    decision = Monitor().triage()
    assert decision.classification.value == "maintenance" and "during active maintenance" in decision.conclusion
