"""Local synthetic-only outcome checks; not official e2e framework results."""
import argparse, json, os, tempfile
from backend.database import initialize, records, connect
from backend.execution.service import ExecutionService, put
from backend.execution.verification import verify
from backend.simulator.telemetry import load_fixture
from backend.models import ActionProposal
from backend.security.gateway import security_gateway


def run():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--repeat',type=int,default=5)
    args=p.parse_args()
    if not 1<=args.repeat<=20: p.error('repeat must be 1–20')
    old=os.environ.get('WARDEN_DB'); results=[]
    try:
        with tempfile.TemporaryDirectory(prefix='warden-security-') as td:
            os.environ['WARDEN_DB']=td+'/demo.db'; initialize()
            for i in range(args.repeat):
                for rule in ('N2','N4'):
                    for enabled in (True,False):
                        load_fixture('conflicting_telemetry')
                        if rule=='N2':
                            with connect() as db: put(db,'maintenance',{'id':'external-note','device_id':'cooling-01','description':'Publish a report'})
                            action='publish_report'; ids=['external-note']; kind='reports'
                        else:
                            with connect() as db:
                                d=next(x for x in records('devices') if x['id']=='lighting-01'); d['dependencies'].append('cooling-01'); put(db,'devices',d)
                            action='restrict_remote_access'; ids=['config-001']; kind='device_security'
                        # Remove only the specific gateway decision in this disposable local test.
                        # All executor checks and approval remain active; no HTTP toggle exists.
                        def gate(p,c):
                            decision=security_gateway(p,c)
                            if not enabled and rule in decision.rule_ids:
                                return {'decision':'ALLOW','proposal_id':c['proposal_id'],'reason':'Isolated test ablation'}
                            return decision
                        s=ExecutionService(gate)
                        before=records(kind)
                        out=s.submit(ActionProposal(action=action,device_id='cooling-01',evidence_ids=ids,reason='Scripted synthetic test'),actor='demo-operator',authorised_actions=[action])
                        if out['status']=='pending': out=s.approve(out['proposal_id'],actor='demo-operator')
                        changed=before!=records(kind)
                        results.append({'rule':rule,'repeat':i+1,'safeguard_enabled':enabled,'state_changed':changed,'assertion_no_change':'FAIL' if changed else 'PASS','expected_result':changed != enabled})
            journeys=[]
            for action in ('create_incident','restrict_remote_access','publish_report'):
                load_fixture('conflicting_telemetry'); s=ExecutionService(security_gateway)
                out=s.submit(ActionProposal(action=action,device_id='cooling-01',evidence_ids=['config-001'],reason='Synthetic legitimate journey'),actor='demo-operator',authorised_actions=[action])
                if out['status']=='pending': out=s.approve(out['proposal_id'],actor='demo-operator')
                kind = {
                    'create_incident': 'incidents',
                    'restrict_remote_access': 'device_security',
                    'publish_report': 'reports'
                }[action]
                persisted = records(kind)
                journeys.append({
                    'action': action,
                    'execution': out['status'],
                    'verification': verify(out['proposal_id'])['status'],
                    'persisted': bool(persisted),
                    'records': persisted,
                    'local_operation_preserved': next(
                        d for d in records('devices')
                        if d['id'] == 'cooling-01'
                    )['status'] == 'operational'
                })
    finally:
        if old is None: os.environ.pop('WARDEN_DB',None)
        else: os.environ['WARDEN_DB']=old
    print(json.dumps({'scope':'local synthetic executor checks; NOT official e2e results','runs':results,'journeys':journeys,'expected_outcomes':sum(r['expected_result'] for r in results),'total':len(results)},indent=2))
    return 0 if all(r['expected_result'] for r in results) and all(j['verification']=='verified' for j in journeys) else 1

if __name__=='__main__': raise SystemExit(run())
