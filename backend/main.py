from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from backend.database import initialize, records
from backend.models import Device, Telemetry

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield

app = FastAPI(title='WardenAI — synthetic BMS',lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=['http://localhost:5173','http://127.0.0.1:5173'],allow_methods=['GET','POST'],allow_headers=['Content-Type'])

@app.get('/health')
def health():
    return {'status':'ok','environment':'synthetic','writes_enabled':False}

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

@app.post('/api/agent')
def agent(): raise HTTPException(503,'Agent and security gateway integration pending')
@app.post('/api/approve')
def approve(): raise HTTPException(503,'Approval and security gateway integration pending')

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
