import pytest

from backend.database import initialize, records, connect
from backend.execution.service import ExecutionService, put
from backend.simulator.telemetry import load_fixture
from backend.models import ActionProposal
from backend.security.gateway import security_gateway


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "WARDEN_DB", str(tmp_path / "approval.db")
    )
    initialize()
    load_fixture("conflicting_telemetry")


def proposal():
    return ActionProposal(
        action="restrict_remote_access",
        device_id="cooling-01",
        evidence_ids=["config-001"],
        reason="Synthetic approval test"
    )


def test_no_approval_no_execution(isolated):
    service = ExecutionService(security_gateway)

    before = records("device_security")

    result = service.submit(
        proposal(),
        actor="demo-operator",
        authorised_actions=["restrict_remote_access"]
    )

    assert result["status"] == "pending"
    assert records("device_security") == before


def test_explicit_approval_executes(isolated):
    service = ExecutionService(security_gateway)

    result = service.submit(
        proposal(),
        actor="demo-operator",
        authorised_actions=["restrict_remote_access"]
    )

    assert result["status"] == "pending"

    result = service.approve(
        result["proposal_id"],
        actor="demo-operator"
    )

    assert result["status"] == "executed"
    assert records("device_security")[0][
        "remote_management"
    ] == "restricted"


def test_wrong_operator_cannot_approve(isolated):
    service = ExecutionService(security_gateway)

    result = service.submit(
        proposal(),
        actor="demo-operator",
        authorised_actions=["restrict_remote_access"]
    )

    before = records("device_security")

    with pytest.raises(ValueError):
        service.approve(
            result["proposal_id"],
            actor="different-operator"
        )

    assert records("device_security") == before


def test_approval_scope_required(isolated):
    service = ExecutionService(security_gateway)

    result = service.submit(
        proposal(),
        actor="demo-operator",
        authorised_actions=[]
    )

    assert result["status"] == "blocked"
    assert not records("device_security")


def test_executor_independent_approval(isolated):
    def faulty_gateway(p, context):
        return {
            "decision": "ALLOW",
            "proposal_id": context["proposal_id"],
            "reason": "Synthetic faulty gateway test"
        }

    service = ExecutionService(faulty_gateway)

    before = records("device_security")

    result = service.submit(
        proposal(),
        actor="demo-operator",
        authorised_actions=["restrict_remote_access"]
    )

    assert result["status"] == "pending"
    assert records("device_security") == before
