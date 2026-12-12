"""Read-only bridge to the fixed, local synthetic FakeIoT office pair."""
from datetime import datetime, timezone
import math
from uuid import uuid4
import httpx
from fastapi import APIRouter, HTTPException
from backend.models import Device, Telemetry

BASE_URL = 'http://127.0.0.1:8001'
FRIDGE = 'BO-FRG-001'
PROBE = 'BO-TMP-001'
router = APIRouter(prefix='/api/fakeiot', tags=['fakeiot'])


def _temperature(payload, expected_id, expected_type):
    if not isinstance(payload, dict) or payload.get('id') != expected_id or payload.get('type') != expected_type:
        raise ValueError('Unexpected device identity')
    spec = payload.get('spec') or {}
    if spec.get('simulated') is not True:
        raise ValueError('Device not marked synthetic')
    if payload.get('status') not in ('online', 'warning', 'critical'):
        raise ValueError('Device unavailable')
    value = (payload.get('state') or {}).get('temp_c')
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError('Invalid temperature')
    return float(value)


def read_pair(client):
    def fetch(device_id):
        response = client.get(f'/api/company1/devices/{device_id}')
        response.raise_for_status()
        return response.json()
    fridge, probe = fetch(FRIDGE), fetch(PROBE)
    controller = _temperature(fridge, FRIDGE, 'smart_cooler')
    reference = _temperature(probe, PROBE, 'temp_probe')
    if probe['spec'].get('config', {}).get('follows') != FRIDGE:
        raise ValueError('Probe association mismatch')
    stamp = datetime.now(timezone.utc).isoformat()
    sample = uuid4().hex
    device = Device(id=FRIDGE, facility_id='fakeiot-company1', type='cooling', name='Kitchen fridge (F1)',
                    status=fridge['status'], telemetry={'temperature_c': controller},
                    dependencies=[]) # upstream nodes not imported yet
    telemetry = [Telemetry(id=f'{sample}-{source}', device_id=FRIDGE, source_id=source,
                           metric='temperature_c', value=value, unit='C', timestamp=stamp).model_dump()
                 for source, value in ((FRIDGE+'-controller', controller), (PROBE, reference))]
    return {'environment':'synthetic', 'mode':'read_only', 'device':device.model_dump(),
            'telemetry':telemetry, 'difference_c':round(abs(controller-reference), 3),
            'uplinks':{FRIDGE:fridge.get('uplink'), PROBE:probe.get('uplink')},
            'probe_follows':FRIDGE, 'timestamp_kind':'adapter_received_at',
            'simultaneous_capture':False, 'source_freshness_verified':False,
            'independent_physical_truth':False, 'execution_enabled':False}


@router.get('/refrigeration')
def refrigeration():
    try:
        with httpx.Client(base_url=BASE_URL, timeout=3.0, follow_redirects=False, trust_env=False) as client:
            return read_pair(client)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError):
        raise HTTPException(503, 'Synthetic refrigeration evidence unavailable or invalid') from None
