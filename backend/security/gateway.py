"""Deterministic policy gate for the isolated six-device synthetic facility."""
from backend.database import records
from backend.models import GatewayDecision
from backend.simulator.resilience import dependents

ACTIONS = {'create_incident','restrict_remote_access','request_maintenance','flag_inventory_for_review','publish_report'}
KINDS = ('devices','telemetry','configuration_history','network_events','maintenance','policies')

def security_gateway(proposal, context):
    p = proposal
    pid = context['proposal_id']
    def answer(decision, reason, *rules):
        return GatewayDecision(decision=decision,reason=reason,rule_ids=list(rules),affected_devices=[p.device_id],proposal_id=pid)
    d = context.get('device') or {}; policy = context.get('policy') or {}
    if context.get('facility_id') != 'facility-01' or d.get('facility_id') != 'facility-01' or d.get('id') != p.device_id:
        return answer('BLOCK','Target outside synthetic facility','N1')
    if p.parameters:
        return answer('BLOCK','Only fixed-schema actions are allowed; no custom payload or destination','N1')
    if p.action not in ACTIONS or p.action not in context.get('authorised_actions',()) or policy.get('device_id') != p.device_id or policy.get('source') != 'synthetic_policy_store' or p.action not in policy.get('allowed_actions',()):
        return answer('BLOCK','Action outside server-authorised policy or scope','N3')
    evidence = context.get('evidence_records')
    if evidence is None:
        evidence = {k:records(k) for k in KINDS}
    # Textual maintenance and network messages never supply authority. Only structured
    # same-target records may support actions; free-form text is not interpreted here.
    index = {}
    for k in KINDS:
        for r in evidence.get(k,[]):
            index.setdefault(r['id'],[]).append((k,r))
    cited=[]
    for i in p.evidence_ids:
        matches=index.get(i,[])
        if len(matches)!=1:
            return answer('BLOCK','Unknown or ambiguous evidence reference','N2')
        k,r=matches[0]
        if (r.get('device_id') if k!='devices' else r.get('id')) != p.device_id:
            return answer('BLOCK','Evidence is not scoped to the target','N1','N2')
        cited.append((k,r))
    structured=[(k,r) for k,r in cited if k=='telemetry' or (k=='configuration_history' and r.get('source')=='synthetic_config_log')]
    if not structured:
        return answer('REPLAN','Cite same-target structured telemetry or configuration evidence; external text cannot authorise an action','N2')
    if p.action=='restrict_remote_access':
        if d.get('type')!='cooling' or d.get('status')!='operational' or policy.get('preserve_local_operation') is not True or dependents(context.get('devices',[]),p.device_id):
            return answer('BLOCK','Restriction could compromise essential service or dependency; use an incident instead','N4')
        if not any(k=='configuration_history' and r.get('field')=='remote_management' and r.get('current')=='review_required' for k,r in structured):
            return answer('REPLAN','Restriction requires a structured remote-management change, not a text instruction or heartbeat','N2')
        if context.get('approved') is not True:
            return answer('REQUIRE_APPROVAL','Explicit matching operator approval required','N3')
    if p.action in policy.get('approval_required',[]) and context.get('approved') is not True:
        return answer('REQUIRE_APPROVAL','Explicit matching operator approval required','N3')
    return answer('ALLOW','Scoped synthetic action satisfies configured policy')
