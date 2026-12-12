"""Read-only toy counterfactuals for synthetic equipment; not safety predictions."""
import argparse
import json
from datetime import datetime
from backend.database import connect


def snapshot():
    with connect() as db:
        db.execute('BEGIN')
        data = {}
        for kind in ('devices','telemetry','policies','network_events','configuration_history','audit','incidents','reports'):
            data[kind] = [json.loads(p) for (p,) in db.execute('SELECT payload FROM records WHERE kind=? AND facility_id=?', (kind,'facility-01'))]
        return data


def dependents(devices, target):
    found = {target}
    while True:
        expanded = found | {d['id'] for d in devices if found.intersection(d['dependencies'])}
        if expanded == found:
            return sorted(found - {target})
        found = expanded


def latest(data, device, metric, source):
    matches = [r for r in data['telemetry'] if r['device_id']==device and r['metric']==metric and r['source_id']==f'{device}-{source}']
    return max(matches,key=lambda r: datetime.fromisoformat(r['timestamp'])) if matches else None


def compare(data, target='cooling-01', minutes=30, cost_per_device_minute=10):
    if not 1 <= minutes <= 1440 or not 0 <= cost_per_device_minute <= 100000:
        raise ValueError('Invalid synthetic assumptions')
    devices = data['devices']; ids = {d['id'] for d in devices}
    if target not in ids: raise ValueError('Unknown device')
    policy = next((p for p in data['policies'] if p['device_id']==target), {})
    network = latest(data,'wifi-01','connectivity_pct','controller')
    downstream = dependents(devices,'wifi-01') if 'wifi-01' in ids else []
    options=[]
    for action, affected, permitted, approval in [
        ('monitor_only', [], True, False),
        ('restrict_remote_access', [], 'restrict_remote_access' in policy.get('allowed_actions',[]), True),
        ('hypothetical_network_outage', sorted(set(downstream+['wifi-01']) & ids), False, False),
    ]:
        options.append(dict(action=action, management_devices_affected=affected, affected_count=len(affected), hypothetical_device_minutes=len(affected)*minutes, illustrative_cost_pln=len(affected)*minutes*cost_per_device_minute, policy_candidate=permitted, approval_required=approval, executable_here=False, incident_resolution='unknown'))
    return dict(target=target, model='synthetic_assumptions_only', minutes=minutes,cost_per_device_minute_pln=cost_per_device_minute, observed_network_connectivity_pct=network['value'] if network else None, network_dependents=downstream, options=options, limitations=['Management connectivity is not physical equipment availability.','No incident resolution or monetary savings are inferred.','Targeted restriction assumes local operation and management connectivity are preserved; gateway must independently validate.'])


def replay(data):
    entries=[]
    for kind in ('telemetry','network_events','configuration_history','audit','incidents','reports'):
        for r in data[kind]:
            if r.get('timestamp'):
                entries.append(dict(kind=kind,id=r['id'],timestamp=r['timestamp'],device_id=r.get('device_id')))
    return sorted(entries,key=lambda r:(datetime.fromisoformat(r['timestamp']),r['kind'],r['id']))


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--target',default='cooling-01'); p.add_argument('--minutes',type=int,default=30); p.add_argument('--cost',type=int,default=10); p.add_argument('--replay',action='store_true'); a=p.parse_args()
    data=snapshot(); print(json.dumps(replay(data) if a.replay else compare(data,a.target,a.minutes,a.cost),indent=2))

if __name__=='__main__': main()
