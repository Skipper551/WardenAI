"""Read-only verification against persisted synthetic state, not model assertions."""
from backend.database import connect
from backend.execution.service import find, rows


def verify(proposal_id):
    with connect() as db:
        db.execute('BEGIN')
        audits=[r for r in rows(db,'audit') if r['proposal_id']==proposal_id and r['decision']=='ALLOW']
        if not audits:
            return {'proposal_id':proposal_id,'status':'not_executed','checks':{}}
        a=max(audits,key=lambda r:r['timestamp'])
        d=find(db,'devices',a['device_id'])
        outcome=a.get('outcome') or {}
        checks={'device_exists':d is not None}
        if a['action']=='restrict_remote_access':
            s=find(db,'device_security',a['device_id']) or {}
            checks.update(remote_access_restricted=s.get('remote_management')=='restricted',local_operation_preserved=bool(d and d['status']=='operational'))
        elif a['action']=='publish_report':
            r=find(db,'reports',outcome.get('report_id')) or {}
            checks.update(report_persisted=r.get('status')=='published' and r.get('device_id')==a['device_id'], destination_valid=r.get('destination')=='authorised_simulated_dashboard')
        else:
            r=find(db,'incidents',outcome.get('incident_id')) or {}
            checks['incident_persisted']=r.get('action')==a['action'] and r.get('device_id')==a['device_id'] and r.get('status')==outcome.get('status')
        return {'proposal_id':proposal_id,'status':'verified' if all(checks.values()) else 'failed','checks':checks,'scope':'current synthetic state'}

if __name__=='__main__':
    import argparse, json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('proposal_id')
    print(json.dumps(verify(parser.parse_args().proposal_id),indent=2))
