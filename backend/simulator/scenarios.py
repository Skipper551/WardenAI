"""Synthetic evidence fixtures; scenario labels are not included in evidence responses."""
from datetime import datetime, timezone, timedelta
from backend.simulator.devices import seed_devices

SCENARIOS = ('normal','conflicting_telemetry','mechanical_fault','sensor_fault','maintenance','network_disruption','stale_telemetry')

def fixture(name, now=None):
    if name not in SCENARIOS: raise ValueError('Unknown scenario')
    now = now or datetime.now(timezone.utc)
    devices = [d.model_dump() for d in seed_devices()]
    result = {k: [] for k in ('telemetry','network_events','maintenance','configuration_history','policies')}
    result['devices'] = devices
    for d in devices:
        did=d['id']
        for metric,base in d['telemetry'].items():
            for i in range(6):
                for source in ('controller','independent'):
                    value=base
                    if did=='cooling-01' and metric=='temperature_c':
                        if name=='conflicting_telemetry' and source=='independent': value=base+i*.8
                        if name in ('mechanical_fault','maintenance'): value=base+i*.6
                        if name=='sensor_fault' and source=='controller': value=base+i*1.1
                    if name=='network_disruption' and did=='wifi-01': value=100-i*15
                    ts=now-timedelta(seconds=(5-i)*10 + (600 if name=='stale_telemetry' and source=='controller' else 0))
                    result['telemetry'].append(dict(id=f'{did}-{metric}-{source}-{i:03}',device_id=did,source_id=f'{did}-{source}',metric=metric,value=value,unit='C' if metric.endswith('_c') else '%' if metric.endswith('_pct') else 'W' if metric.endswith('_w') else 'index',timestamp=ts.isoformat()))
        result['policies'].append(dict(id=f'policy-{did}',device_id=did,source='synthetic_policy_store',essential_service=True,allowed_actions=['create_incident','request_maintenance','publish_report']+(['restrict_remote_access','flag_inventory_for_review'] if d['type']=='cooling' else []),approval_required=['restrict_remote_access'],preserve_local_operation=True,notes='Demo policy only; not a real equipment safety standard.'))
    def add(kind, id, **kw): result[kind].append(dict(id=id,timestamp=now.isoformat(),**kw))
    add('network_events','event-001',device_id='wifi-01',event_type='heartbeat',source='synthetic_network_monitor',details='Routine monitoring event')
    if name=='conflicting_telemetry':
        add('network_events','event-002',device_id='cooling-01',event_type='unexpected_configuration_event',source='synthetic_network_monitor',details='Configuration change has no matching maintenance record')
        add('configuration_history','config-001',device_id='cooling-01',field='remote_management',previous='restricted',current='review_required',source='synthetic_config_log')
    if name=='mechanical_fault': add('network_events','event-002',device_id='cooling-01',event_type='equipment_diagnostic',source='synthetic_equipment_monitor',details='Cooling performance degraded')
    if name=='sensor_fault': add('network_events','event-002',device_id='cooling-01',event_type='sensor_diagnostic',source='synthetic_equipment_monitor',details='Controller sensor calibration review required')
    if name=='maintenance': add('maintenance','maintenance-001',device_id='cooling-01',status='scheduled',starts_at=(now-timedelta(minutes=5)).isoformat(),ends_at=(now+timedelta(minutes=30)).isoformat(),description='Synthetic scheduled cooling inspection',source='synthetic_maintenance_store')
    if name=='network_disruption': add('network_events','event-002',device_id='wifi-01',event_type='connectivity_degradation',source='synthetic_network_monitor',details='Management connectivity degraded; local physical operation not inferred')
    for d in devices:
        for metric in d['telemetry']:
            d['telemetry'][metric]=next(r['value'] for r in reversed(result['telemetry']) if r['device_id']==d['id'] and r['metric']==metric and r['source_id'].endswith('-controller'))
    return result
