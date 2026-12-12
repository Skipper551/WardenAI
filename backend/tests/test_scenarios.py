import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.simulator.telemetry import load_fixture
from backend.simulator.scenarios import SCENARIOS, fixture
from datetime import datetime, timezone

@pytest.mark.parametrize('scenario',SCENARIOS)
def test_fixture(scenario,tmp_path,monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'test.db'))
    with TestClient(app) as c:
        load_fixture(scenario)
        assert len(c.get('/api/devices').json())==6
        assert len(c.get('/api/policies').json())==6
        assert len(c.get('/api/telemetry?device_id=cooling-01').json())==12
        assert c.post('/api/agent').status_code==503
        assert c.get('/api/network-events').status_code==200
    with TestClient(app) as c:
        assert len(c.get('/api/telemetry?device_id=cooling-01').json())==12

def test_conflicting_readings():
    rows=fixture('conflicting_telemetry')['telemetry']
    c=[r for r in rows if r['device_id']=='cooling-01' and r['source_id'].endswith('-controller')]
    i=[r for r in rows if r['device_id']=='cooling-01' and r['source_id'].endswith('-independent')]
    assert c[-1]['value']==4 and i[-1]['value']==8

def test_reproducibility():
    now=datetime(2026,1,1,tzinfo=timezone.utc)
    assert fixture('maintenance',now)==fixture('maintenance',now)
