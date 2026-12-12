import pytest
from backend.database import initialize
from backend.simulator.telemetry import load_fixture
from backend.simulator.resilience import snapshot,compare,replay,dependents

@pytest.fixture
def data(tmp_path,monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'resilience.db'))
    initialize(); load_fixture('network_disruption'); return snapshot()

def test_impact(data):
    result=compare(data); assert result['observed_network_connectivity_pct']==25
    assert len(result['network_dependents'])==5
    broad=result['options'][2]; assert broad['affected_count']==6 and broad['illustrative_cost_pln']==1800
    assert not broad['policy_candidate'] and not broad['executable_here']
    assert result['options'][1]['approval_required']
    assert snapshot()==data

def test_replay(data):
    timeline=replay(data); assert len(timeline)==sum(len(data[k]) for k in ('telemetry','network_events','configuration_history','audit','incidents','reports'))
    assert [r['timestamp'] for r in timeline]==sorted(r['timestamp'] for r in timeline)

def test_transitive():
    assert dependents([{'id':'a','dependencies':['b']},{'id':'b','dependencies':['c']},{'id':'c','dependencies':['a']}],'c')==['a','b']

def test_invalid(data):
    with pytest.raises(ValueError): compare(data,minutes=-1)
    with pytest.raises(ValueError): compare(data,target='unknown')
    assert not compare(data,target='elevator-01')['options'][1]['policy_candidate']
