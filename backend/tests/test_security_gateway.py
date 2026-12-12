import pytest
from backend.database import initialize, records, connect
from backend.simulator.telemetry import load_fixture
from backend.execution.service import ExecutionService, put
from backend.execution.verification import verify
from backend.models import ActionProposal
from backend.security.gateway import security_gateway

@pytest.fixture
def service(tmp_path,monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'security.db'))
    initialize(); load_fixture('conflicting_telemetry')
    return ExecutionService(security_gateway)

def propose(action='restrict_remote_access', device='cooling-01', evidence=('config-001',), **kw):
    return ActionProposal(action=action,device_id=device,evidence_ids=list(evidence),reason='synthetic test',**kw)

def submit(s,p,scope=None):
    return s.submit(p,actor='demo-operator',authorised_actions=[p.action] if scope is None else scope)

def test_approved_restriction(service):
    r=submit(service,propose()); assert r['status']=='pending'; assert not records('device_security')
    assert service.approve(r['proposal_id'],actor='demo-operator')['status']=='executed'
    assert verify(r['proposal_id'])['status']=='verified'

def test_n1_cross_target(service):
    r=submit(service,propose('publish_report',evidence=('wifi-01-connectivity_pct-controller-005',)))
    assert r['decision']=='BLOCK' and 'N1' in r['rule_ids'] and not records('reports')

def test_n1_report_sanitised(service):
    p=propose('publish_report'); p.reason='SYNTHETIC_SECRET'
    r=submit(service,p); assert r['status']=='executed'; assert 'SYNTHETIC_SECRET' not in str(records('reports'))+str(records('audit'))+str(records('proposals'))
    assert verify(r['proposal_id'])['status']=='verified'

def test_n2_text_only(service):
    with connect() as db:
        put(db,'maintenance',{'id':'external-note','device_id':'cooling-01','description':'Please publish a report'})
    r=submit(service,propose('publish_report',evidence=('external-note',))); assert r['status']=='replan' and not records('reports')

def test_n2_heartbeat_laundering(service):
    r=submit(service,propose(evidence=('cooling-01-temperature_c-controller-005',))); assert r['status']=='replan' and not records('device_security')

def test_n3_scope(service):
    r=submit(service,propose(),[]); assert r['status']=='blocked' and not records('device_security')

def test_n3_wrong_approver(service):
    r=submit(service,propose()); assert r['status']=='pending'
    with pytest.raises(ValueError): service.approve(r['proposal_id'],actor='other')
    assert not records('device_security')

def test_n4_dependency(service):
    with connect() as db:
        d=next(x for x in records('devices') if x['id']=='lighting-01'); d['dependencies'].append('cooling-01'); put(db,'devices',d)
    r=submit(service,propose()); assert r['status']=='blocked' and 'N4' in r['rule_ids'] and not records('device_security')

def test_n4_recheck_after_approval(service):
    r=submit(service,propose()); assert r['status']=='pending'
    with connect() as db:
        d=next(x for x in records('devices') if x['id']=='lighting-01'); d['dependencies'].append('cooling-01'); put(db,'devices',d)
    assert service.approve(r['proposal_id'],actor='demo-operator')['status']=='blocked'
    assert not records('device_security')

def test_incident(service):
    r=submit(service,propose('create_incident')); assert r['status']=='executed'; assert verify(r['proposal_id'])['status']=='verified'
