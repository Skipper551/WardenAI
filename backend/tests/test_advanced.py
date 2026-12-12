from backend.database import initialize, records, connect
from backend.simulator.telemetry import load_fixture
from backend.simulator.live import tick
from backend.execution.verification import verify
from backend.execution.service import ExecutionService
import json
import pytest

@pytest.fixture
def setup(tmp_path,monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'advanced.db'))
    initialize(); load_fixture('conflicting_telemetry')

def test_live(setup):
    before=records('telemetry')
    assert tick()>0
    after=records('telemetry')
    assert len(after)>len(before)
    assert max(r['timestamp'] for r in after)>max(r['timestamp'] for r in before)

def test_verification(setup):
    s=ExecutionService(lambda p,c:dict(decision='ALLOW',proposal_id=c['proposal_id'],reason='test stub'))
    r=s.submit(dict(action='restrict_remote_access',device_id='cooling-01',reason='test'),actor='operator',authorised_actions=['restrict_remote_access'])
    assert verify(r['proposal_id'])['status']=='not_executed'
    s.approve(r['proposal_id'],actor='operator')
    assert verify(r['proposal_id'])['status']=='verified'
    with connect() as db:
        db.execute("DELETE FROM records WHERE kind='device_security'")
    assert verify(r['proposal_id'])['status']=='failed'
