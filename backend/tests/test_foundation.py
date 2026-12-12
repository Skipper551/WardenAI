from fastapi.testclient import TestClient
from backend.main import app

def test_foundation(tmp_path,monkeypatch):
    monkeypatch.setenv('WARDEN_DB',str(tmp_path/'test.db'))
    with TestClient(app) as c:
        assert c.get('/health').json()['writes_enabled'] is False
        devices=c.get('/api/devices').json()
        assert len(devices)==6
        assert len({d['type'] for d in devices})==6
        assert len(c.get('/api/telemetry?device_id=cooling-01').json())==2
        assert len(c.get('/api/dependencies').json()['edges'])==5
        assert c.get('/api/incidents').json()==[]
        assert c.post('/api/agent').status_code==503
        assert c.post('/api/approve').status_code==503
    with TestClient(app) as c:
        assert len(c.get('/api/devices').json())==6
