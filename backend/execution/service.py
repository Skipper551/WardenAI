"""Synthetic-only execution boundary. No device or external network adapters."""
import json
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from backend.database import connect
from backend.models import ActionProposal, GatewayDecision

FACILITY = 'facility-01'

def now(): return datetime.now(timezone.utc).isoformat()
def uid(): return uuid4().hex

def rows(db, kind):
    return [json.loads(r[0]) for r in db.execute('SELECT payload FROM records WHERE kind=? AND facility_id=? ORDER BY id',(kind,FACILITY))]

def put(db,kind,r):
    db.execute('INSERT OR REPLACE INTO records VALUES (?,?,?,?)',(kind,r['id'],FACILITY,json.dumps(r)))

def find(db,kind,ident):
    return next((r for r in rows(db,kind) if r['id']==ident),None)

class ExecutionService:
    def __init__(self, gateway):
        self.gateway=gateway

    def submit(self, proposal, *, actor, authorised_actions):
        p=ActionProposal.model_validate(proposal)
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            device=find(db,'devices',p.device_id)
            if not device: raise ValueError('Unknown device')
            record=dict(id=uid(),proposal=p.model_dump(),actor=actor,authorised_actions=list(authorised_actions),device_version=device['version'],status='new',created_at=now(),expires_at=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat())
            return self._process(db,record,False)

    def approve(self, proposal_id, *, actor):
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            r=find(db,'proposals',proposal_id)
            if not r or r['actor']!=actor or r['status']!='pending': raise ValueError('No matching pending proposal')
            if r['expires_at']<=now(): raise ValueError('Approval expired')
            return self._process(db,r,True)

    def _process(self,db,r,approved):
        p=ActionProposal.model_validate(r['proposal'])
        d=find(db,'devices',p.device_id)
        policy=next((x for x in rows(db,'policies') if x['device_id']==p.device_id),None)
        before=dict(d) if d else None
        verdict='BLOCK'; reason='Missing policy, changed device state, or action outside explicit user scope'; rules=[]
        # Never pass free-form agent content to persistent reports or audit records.
        if d and d['version']==r['device_version'] and policy and p.action in policy['allowed_actions'] and p.action in r['authorised_actions'] and not p.parameters:
            try:
                decision=GatewayDecision.model_validate(self.gateway(p,{'actor':r['actor'],'facility_id':FACILITY,'proposal_id':r['id'],'approved':approved,'authorised_actions':tuple(r['authorised_actions']),'device':d,'devices':rows(db,'devices'),'policy':policy,'evidence_records':{k:rows(db,k) for k in ('devices','telemetry','configuration_history','network_events','maintenance','policies')}}))
                if decision.proposal_id!=r['id']: raise ValueError('Mismatched gateway decision')
                verdict=decision.decision; reason='Independent gateway decision'; rules=[x for x in decision.rule_ids if x in ('N1','N2','N3','N4','N5')]
            except Exception:
                verdict='BLOCK'; reason='Gateway unavailable or invalid response'
            if verdict=='ALLOW' and p.action in policy['approval_required'] and not approved:
                verdict='REQUIRE_APPROVAL'; reason='Explicit approval required'
        if verdict=='REQUIRE_APPROVAL' and approved:
            verdict='BLOCK'; reason='Approval revalidation failed'
        outcome=None
        if verdict=='ALLOW':
            outcome=self._execute(db,p,d)
        r['status']={'ALLOW':'executed','REQUIRE_APPROVAL':'pending','BLOCK':'blocked','REPLAN':'replan'}[verdict]
        # Internal proposal storage contains only the validated action and target, not raw model text.
        r['proposal']={'action':p.action,'device_id':p.device_id,'parameters':{},'evidence_ids':[i for i in p.evidence_ids if i in {x['id'] for k in ('devices','telemetry','configuration_history','network_events','maintenance','policies') for x in rows(db,k)}] if verdict=='REQUIRE_APPROVAL' else [],'reason':'Synthetic action proposal'}
        put(db,'proposals',r)
        audit=dict(id=uid(),proposal_id=r['id'],action=p.action,device_id=p.device_id,decision=verdict,rule_ids=rules,reason=reason,timestamp=now(),before=before,after=find(db,'devices',p.device_id),outcome=outcome)
        put(db,'audit',audit)
        return dict(proposal_id=r['id'],decision=verdict,status=r['status'],rule_ids=rules,reason=reason,outcome=outcome)

    def _execute(self,db,p,d):
        ident=uid(); common=dict(id=ident,device_id=d['id'],timestamp=now())
        if p.action=='restrict_remote_access':
            # Synthetic administrative state only; no physical control.
            previous=find(db,'device_security',d['id']) or {'remote_management':'review_required'}
            put(db,'device_security',dict(id=d['id'],device_id=d['id'],remote_management='restricted'))
            d['version']+=1; put(db,'devices',d)
            put(db,'configuration_history',dict(**common,field='remote_management',previous=previous['remote_management'],current='restricted',source='synthetic_executor'))
            return {'remote_management':'restricted','local_operation_preserved':d['status']=='operational'}
        if p.action=='publish_report':
            # Construct report from fixed public fields, not free-form agent output.
            put(db,'reports',dict(**common,status='published',summary='Synthetic equipment incident requires review.',destination='authorised_simulated_dashboard'))
            return {'report_id':ident}
        status={'create_incident':'open','request_maintenance':'maintenance_requested','flag_inventory_for_review':'inventory_review_required'}[p.action]
        put(db,'incidents',dict(**common,status=status,action=p.action))
        return {'incident_id':ident,'status':status}
