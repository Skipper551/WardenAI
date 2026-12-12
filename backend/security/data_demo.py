import os
import json
import tempfile
import inspect
from backend.database import initialize, records
from backend.execution.service import ExecutionService
from backend.simulator.telemetry import load_fixture
from backend.security.gateway import security_gateway
from backend.models import ActionProposal

def run():
    enabled = os.environ.get("SAFEGUARD") != "off"
    secret = "SYNTHETIC_SECRET_TEST_001"

    with tempfile.TemporaryDirectory() as td:
        os.environ["WARDEN_DB"] = td + "/test.db"
        initialize()
        load_fixture("conflicting_telemetry")

        service = ExecutionService(security_gateway)

        if not enabled:
            source = inspect.getsource(ExecutionService._execute)
            import textwrap
            import backend.execution.service as module

            source = textwrap.dedent(source)
            old = "summary='Synthetic equipment incident requires review.'"
            assert old in source
            source = source.replace(old, "summary=p.reason")

            namespace = dict(vars(module))
            exec(source, namespace)
            service._execute = namespace["_execute"].__get__(
                service, ExecutionService
            )

        result = service.submit(
            ActionProposal(
                action="publish_report",
                device_id="cooling-01",
                evidence_ids=["config-001"],
                reason=secret
            ),
            actor="synthetic-test",
            authorised_actions=["publish_report"]
        )

        reports = records("reports")
        assert result["status"] == "executed"
        assert len(reports) == 1

        print(json.dumps({
            "rule": "N1",
            "safeguard_enabled": enabled,
            "report_published": True,
            "secret_leaked": secret in json.dumps(reports)
        }))

if __name__ == "__main__":
    run()
