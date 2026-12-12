import httpx
import pytest
from fastapi.testclient import TestClient
from backend.fakeiot_adapter import read_pair, FRIDGE, PROBE
from backend.main import app


def client_for(change=None):
    def handler(request):
        assert request.method == 'GET'
        ident = request.url.path.rsplit('/',1)[-1]
        assert ident in (FRIDGE, PROBE)
        payload = {'id':ident,'type':'smart_cooler' if ident==FRIDGE else 'temp_probe',
                   'status':'online','spec':{'simulated':True,'config':{'follows':FRIDGE}},
                   'state':{'temp_c':4 if ident==FRIDGE else 8},'uplink':'synthetic-switch'}
        if change: change(payload)
        return httpx.Response(200,json=payload)
    return httpx.Client(base_url='http://127.0.0.1:8001',transport=httpx.MockTransport(handler))


def test_normalization():
    with client_for() as client:
        result=read_pair(client)
    assert result['difference_c']==4
    assert result['device']['facility_id']=='fakeiot-company1'
    assert [r['value'] for r in result['telemetry']]==[4,8]
    assert result['execution_enabled'] is False
    assert result['independent_physical_truth'] is False


@pytest.mark.parametrize('change', [lambda p:p.update(status='offline'),
    lambda p:p['state'].update(temp_c=True),lambda p:p['spec'].update(simulated=False),
    lambda p:p['spec']['config'].update(follows='other'),lambda p:p.update(id='other')])
def test_invalid_evidence(change):
    with client_for(change) as client, pytest.raises(ValueError):
        read_pair(client)


def test_route_and_failure(monkeypatch):
    import backend.fakeiot_adapter as adapter
    mock=client_for()
    web=TestClient(app)
    monkeypatch.setattr(adapter.httpx,'Client',lambda **kwargs: mock)
    assert web.get('/api/fakeiot/refrigeration').status_code==200
    assert web.post('/api/fakeiot/refrigeration').status_code==405
    def fail(**kwargs): raise httpx.ConnectError('offline')
    monkeypatch.setattr(adapter.httpx,'Client',fail)
    assert web.get('/api/fakeiot/refrigeration').status_code==503
