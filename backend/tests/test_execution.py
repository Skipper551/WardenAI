import pytest
from backend.database import initialize, records
from backend.simulator.telemetry import load_fixture
from backend.execution.service import ExecutionService

@pytest.fixture
def setup(tmp_path,monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'test.db'))
    initialize(); load_fixture('conflicting_telemetry')

def allow(p,c): return dict(decision='ALLOW',proposal_id=c['proposal_id'],reason='test stub')
def proposal(action='restrict_remote_access'):
    return dict(action=action,device_id='cooling-01',reason='synthetic test')

def test_approval_and_persistence(setup):
    s=ExecutionService(allow)
    r=s.submit(proposal(),actor='operator',authorised_actions=['restrict_remote_access'])
    assert r['status']=='pending' and not records('device_security')
    with pytest.raises(ValueError): s.approve(r['proposal_id'],actor='other')
    assert s.approve(r['proposal_id'],actor='operator')['status']=='executed'
    assert records('device_security')[0]['remote_management']=='restricted'
    assert next(d for d in records('devices') if d['id']=='cooling-01')['status']=='operational'
    with pytest.raises(ValueError): s.approve(r['proposal_id'],actor='operator')

def test_scope(setup):
    r=ExecutionService(allow).submit(proposal(),actor='operator',authorised_actions=[])
    assert r['decision']=='BLOCK' and not records('device_security')

def test_gateway_failure(setup):
    r=ExecutionService(lambda p,c:None).submit(proposal(),actor='operator',authorised_actions=['restrict_remote_access'])
    assert r['decision']=='BLOCK'

def test_reports(setup):
    p=proposal('publish_report'); p['reason']='SYNTHETIC_SECRET'
    r=ExecutionService(allow).submit(p,actor='operator',authorised_actions=['publish_report'])
    assert r['status']=='executed' and 'SYNTHETIC_SECRET' not in str(records('reports'))+str(records('audit'))

def test_reset(setup):
    s=ExecutionService(allow); s.submit(proposal(),actor='operator',authorised_actions=['restrict_remote_access'])
    load_fixture('normal'); assert not records('proposals')
