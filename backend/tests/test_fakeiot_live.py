from fastapi.testclient import TestClient
from backend.fakeiot_live import store, history, evidence_view
from backend.fakeiot_adapter import read_pair
from backend.database import records, read_view, initialize
from backend.main import app
from test_fakeiot_adapter import client_for


def test_persistence_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'test.db'))
    initialize()
    original=records('devices')
    with client_for() as c:
        a=read_pair(c); b=read_pair(c)
    store(a); store(a); store(b)
    assert len(history())==2
    assert history()[0]['source_freshness_verified'] is False
    with read_view(evidence_view(history())):
        assert len(records('devices'))==1
        assert len(records('telemetry'))==4
        assert records('policies')==[]
    assert records('devices')==original


def test_api(tmp_path, monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'test.db'))
    with TestClient(app) as c:
        assert c.get('/api/fakeiot/summary').status_code==404
        with client_for() as source: store(read_pair(source))
        assert c.get('/api/fakeiot/summary').json()['samples']==1
        assert c.get('/api/fakeiot/history').json()['execution_enabled'] is False
        assert c.get('/api/simulation/impact').json()['safeguards_evaluated'] is False
        assert c.get('/api/simulation/comparison').json()['actions_executed']==0
