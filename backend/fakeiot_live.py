"""Bounded live collection and isolated, read-only Claude investigations."""
import argparse
import json
import time
from datetime import datetime, timezone
import httpx
from fastapi import APIRouter, HTTPException, Query
from backend.database import connect, read_view
from backend.fakeiot_adapter import BASE_URL, FRIDGE, read_pair

router = APIRouter(prefix='/api/fakeiot', tags=['fakeiot'])
MAX_SAMPLES = 300

def _table(db):
    db.execute('CREATE TABLE IF NOT EXISTS fakeiot_samples (id TEXT PRIMARY KEY, received_at TEXT NOT NULL, payload TEXT NOT NULL)')

def store(pair):
    # Full adapter envelope is retained, including all uncertainty flags.
    if pair['device']['id'] != FRIDGE or pair['execution_enabled'] is not False:
        raise ValueError('Unexpected evidence envelope')
    ident = pair['telemetry'][0]['id']
    stamp = pair['telemetry'][0]['timestamp']
    with connect() as db:
        _table(db)
        db.execute('INSERT OR IGNORE INTO fakeiot_samples VALUES (?,?,?)', (ident, stamp, json.dumps(pair, allow_nan=False)))
        db.execute('DELETE FROM fakeiot_samples WHERE id IN (SELECT id FROM fakeiot_samples ORDER BY received_at DESC,id DESC LIMIT -1 OFFSET ?)', (MAX_SAMPLES,))
    return pair

def collect():
    with httpx.Client(base_url=BASE_URL, timeout=3.0, follow_redirects=False, trust_env=False) as client:
        return store(read_pair(client))

def history(limit=30):
    if not 1 <= limit <= MAX_SAMPLES:
        raise ValueError('Invalid sample limit')
    with connect() as db:
        _table(db)
        rows = db.execute('SELECT payload FROM fakeiot_samples ORDER BY received_at DESC,id DESC LIMIT ?', (limit,)).fetchall()
    return [json.loads(row[0]) for row in reversed(rows)]

def evidence_view(samples):
    if not samples:
        raise ValueError('Collect samples first')
    last = samples[-1]
    return {'devices':[last['device']], 'telemetry':[r for s in samples for r in s['telemetry']],
            'network_events':[], 'maintenance':[], 'configuration_history':[], 'policies':[], 'device_security':[]}

def investigate(samples):
    from backend.agent.claude_client import ClaudeClient
    from backend.agent.orchestrator import AgentSession
    from backend.agent.__main__ import print_event, print_result
    view = evidence_view(samples)
    age = (datetime.now(timezone.utc)-datetime.fromisoformat(samples[-1]['telemetry'][0]['timestamp'])).total_seconds()
    if age > 120 or age < -5:
        raise ValueError('Latest collection is too old or invalid; collect again')
    # No gateway, empty authorisation and no submission path. No fixture contamination.
    with read_view(view):
        session = AgentSession(ClaudeClient(effort='low'), None, authorised_actions=set(), on_event=print_event, max_turns=8)
        result = session.send('Read-only investigation of BO-FRG-001 using collected FakeIoT evidence. '
            'The timestamps are adapter receipt times, not sensor measurement times. The probe follows the fridge '
            'with possible lag and noise, so it is not independent physical truth. Captures are sequential; '
            'source freshness is unverified. Network, maintenance and configuration evidence was not imported; '
            'empty lists mean unavailable, not absence of events. No actions are authorised. '
            'Assess temperature trends and uncertainty, do not claim a cyberattack or rule out causes without evidence. '
            'Do not propose any actions; finish with a structured report.')
        print_result(result)
    return result

@router.get('/history')
def history_api(limit: int=Query(30, ge=1, le=MAX_SAMPLES)):
    return {'mode':'read_only','samples':history(limit),'execution_enabled':False}

@router.get('/summary')
def summary_api():
    samples=history()
    if not samples: raise HTTPException(404,'Collect samples first')
    return {'samples':len(samples),'latest':samples[-1],'controller_change_c':round(samples[-1]['telemetry'][0]['value']-samples[0]['telemetry'][0]['value'],3),'probe_change_c':round(samples[-1]['telemetry'][1]['value']-samples[0]['telemetry'][1]['value'],3),'max_difference_c':max(s['difference_c'] for s in samples),'execution_enabled':False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--samples', type=int, default=5)
    p.add_argument('--interval', type=float, default=2)
    p.add_argument('--investigate', action='store_true')
    a=p.parse_args()
    if not 1<=a.samples<=100 or not 0.1<=a.interval<=60: p.error('samples 1–100, interval 0.1–60 seconds')
    try:
        for i in range(a.samples):
            sample=collect()
            print(f"sample {i+1}/{a.samples}: controller={sample['telemetry'][0]['value']} C probe={sample['telemetry'][1]['value']} C", flush=True)
            if i+1<a.samples: time.sleep(a.interval)
        if a.investigate:
            result=investigate(history(30))
            return 0 if result.status=='completed' else 1
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
        print(f'Collection/investigation failed: {type(e).__name__}', flush=True)
        return 1
    return 0

if __name__=='__main__': raise SystemExit(main())
