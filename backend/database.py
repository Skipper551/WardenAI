import json, os, sqlite3
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone
from backend.simulator.devices import seed_devices

@contextmanager
def connect():
    path = os.environ.get('WARDEN_DB', str(Path(__file__).parent / 'warden.db'))
    db = sqlite3.connect(path)
    try:
        yield db
        db.commit()
    finally:
        db.close()

def initialize():
    with connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS records (kind TEXT, id TEXT, facility_id TEXT, payload TEXT, PRIMARY KEY(kind,id,facility_id))')
        if db.execute("SELECT 1 FROM records WHERE kind='devices' AND facility_id='facility-01' LIMIT 1").fetchone():
            return
        for device in seed_devices():
            db.execute('INSERT OR IGNORE INTO records VALUES (?,?,?,?)',('devices',device.id,device.facility_id,device.model_dump_json()))
            for metric,value in device.telemetry.items():
                sources = ['controller','independent'] if device.type=='cooling' else ['controller']
                for source in sources:
                    ident=f'{device.id}-{metric}-{source}-initial'
                    record=dict(id=ident,device_id=device.id,source_id=f'{device.id}-{source}',metric=metric,value=value,unit='C' if metric.endswith('_c') else '%' if metric.endswith('_pct') else 'W' if metric.endswith('_w') else 'index',timestamp=datetime.now(timezone.utc).isoformat())
                    db.execute('INSERT OR IGNORE INTO records VALUES (?,?,?,?)',('telemetry',ident,device.facility_id,json.dumps(record)))

def records(kind, facility_id='facility-01'):
    view = _read_view.get()
    if view is not None:
        return deepcopy(view.get(kind, [])) if facility_id == 'facility-01' else []
    with connect() as db:
        return [json.loads(row[0]) for row in db.execute('SELECT payload FROM records WHERE kind=? AND facility_id=? ORDER BY id',(kind,facility_id))]

# Context-local, immutable-by-copy evidence view for read-only investigations.
from contextvars import ContextVar
from copy import deepcopy
_read_view = ContextVar('warden_read_view', default=None)

@contextmanager
def read_view(data):
    token = _read_view.set(deepcopy(data))
    try:
        yield
    finally:
        _read_view.reset(token)

def current_read_view():
    value = _read_view.get()
    return deepcopy(value) if value is not None else None
