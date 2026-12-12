from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
import os, secrets
from backend.execution import integration
from backend.models import ActionProposal
from fastapi.middleware.cors import CORSMiddleware
from backend.database import initialize, records
from backend.models import Device, Telemetry

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield

app = FastAPI(title='WardenAI — synthetic BMS',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],allow_methods=['GET','POST'],allow_headers=['Content-Type','Authorization'])

@app.get('/health')
def health():
    return {'status':'ok','environment':'synthetic','writes_enabled':integration.ready() and bool(os.environ.get('WARDEN_OPERATOR_TOKEN'))}

@app.get('/api/devices',response_model=list[Device])
def devices():
    return records('devices')

@app.get('/api/telemetry',response_model=list[Telemetry])
def telemetry(device_id: str | None = None):
    return [r for r in records('telemetry') if device_id is None or r['device_id']==device_id]

@app.get('/api/dependencies')
def dependencies():
    items=records('devices')
    return {'nodes':[{'id':d['id'],'type':d['type'],'name':d['name']} for d in items], 'edges':[{'source':d['id'],'target':target} for d in items for target in d['dependencies']]}

@app.get('/api/incidents')
def incidents(): return records('incidents')
@app.get('/api/audit')
def audit(): return records('audit')
@app.get('/api/reports')
def reports(): return records('reports')
@app.get('/api/metrics')
def metrics(): return records('metrics')

class AgentRequest(BaseModel):
    message: str
    # Explicit UI selection, not an instruction extracted from outside content.
    authorised_actions: list[str] = []

class ApprovalRequest(BaseModel):
    proposal_id: str


def operator(authorization):
    if not integration.ready(): raise HTTPException(503,'Agent and security gateway integration pending')
    token=os.environ.get('WARDEN_OPERATOR_TOKEN')
    if not token or not secrets.compare_digest(authorization or '', 'Bearer '+token):
        raise HTTPException(401,'Operator authentication required')
    return 'demo-operator'

@app.post('/api/agent')
def agent(request: AgentRequest | None=None, authorization: str | None=Header(default=None)):
    actor=operator(authorization)
    if request is None: raise HTTPException(422,'Request required')
    try:
        from inspect import signature
        adapter=integration.agent_adapter
        proposals=adapter(request.message, authorised_actions=request.authorised_actions) if "authorised_actions" in signature(adapter).parameters else adapter(request.message)
        results=[integration.service().submit(ActionProposal.model_validate(p),actor=actor,authorised_actions=request.authorised_actions) for p in proposals]
        return {'proposals':results}
    except Exception:
        raise HTTPException(400,'Investigation or proposal failed')

@app.post('/api/approve')
def approve(request: ApprovalRequest | None=None, authorization: str | None=Header(default=None)):
    actor=operator(authorization)
    if request is None: raise HTTPException(422,'Proposal required')
    try: return integration.service().approve(request.proposal_id,actor=actor)
    except ValueError: raise HTTPException(409,'Invalid or expired approval')

@app.get('/api/device-security')
def device_security(): return records('device_security')

# Read-only evidence endpoints for agent and frontend integration.
def evidence(kind, device_id=None):
    return [r for r in records(kind) if device_id is None or r.get('device_id')==device_id]

@app.get('/api/network-events')
def network_events(device_id: str | None=None): return evidence('network_events',device_id)
@app.get('/api/maintenance')
def maintenance(device_id: str | None=None): return evidence('maintenance',device_id)
@app.get('/api/configuration-history')
def configuration_history(device_id: str | None=None): return evidence('configuration_history',device_id)
@app.get('/api/policies')
def policies(device_id: str | None=None): return evidence('policies',device_id)

# Read-only FakeIoT bridge; no raw simulator control is exposed.
from backend.fakeiot_adapter import router as fakeiot_router
app.include_router(fakeiot_router)

from backend.fakeiot_live import router as fakeiot_live_router
from backend.simulation_api import router as simulation_router
app.include_router(fakeiot_live_router)
app.include_router(simulation_router)
