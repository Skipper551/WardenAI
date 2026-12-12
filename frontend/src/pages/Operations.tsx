// The one working screen: live device status, agent chat, streaming tool calls, the agent's
// decisions and explanations, approval, before/after device security state and security tests.
import { useMemo, useState } from 'react'
import { AgentChat } from '../components/AgentChat'
import { BeforeAfter } from '../components/BeforeAfter'
import { DependencyGraph } from '../components/DependencyGraph'
import { DeviceCard } from '../components/DeviceCard'
import { GatewayVerdict } from '../components/GatewayVerdict'
import { IncidentPanel } from '../components/IncidentPanel'
import { InvestigationLog } from '../components/InvestigationLog'
import { NumberRail } from '../components/NumberRail'
import { EscalationBanner, OutcomePanel } from '../components/Outcome'
import { Panel } from '../components/Panel'
import { ProgressStrip } from '../components/ProgressStrip'
import { SecurityEvidence } from '../components/SecurityEvidence'
import { ErrorState, Loading, ResourceState } from '../components/StateViews'
import { SuspiciousContent } from '../components/SuspiciousContent'
import { TelemetryChart } from '../components/TelemetryChart'
import { useAgentSession } from '../hooks/useAgentSession'
import { useResource } from '../hooks/useResource'
import { attention, isOpenIncident, pendingApprovals } from '../lib/derive'
import { SYSTEM_LABEL, SYSTEM_ORDER, clock } from '../lib/format'
import { api, describeError } from '../services/api'

const POLL_MS = 4000

export function Operations() {
  const session = useAgentSession('operations')
  const { state } = session

  // Refetch read endpoints on a timer and whenever a submission lands, so state follows the agent.
  const submissionsSeen = state.submissions.map((s) => `${s.proposal_id}:${s.status}`).join(',')
  const devices = useResource(api.devices, [submissionsSeen], POLL_MS)
  const telemetry = useResource(() => api.telemetry(), [submissionsSeen], POLL_MS)
  const incidents = useResource(api.incidents, [submissionsSeen], POLL_MS)
  const audit = useResource(api.audit, [submissionsSeen], POLL_MS)
  const security = useResource(api.deviceSecurity, [submissionsSeen], POLL_MS)
  const config = useResource(() => api.configurationHistory(), [submissionsSeen], POLL_MS)
  const dependencies = useResource(api.dependencies, [])
  const metrics = useResource(api.metrics, [], 15000)

  const deviceList = useMemo(() => devices.data ?? [], [devices.data])
  const readings = useMemo(() => telemetry.data ?? [], [telemetry.data])

  // The device in focus: the one the agent is acting on, else the first needing attention.
  // A manual pick holds until the agent moves on to a different target.
  const [pick, setPick] = useState<{ id: string; whileTarget: string | undefined } | null>(null)
  const agentTarget = state.submissions[state.submissions.length - 1]?.device_id ?? state.proposals.find((p) => p.status !== 'rejected')?.proposal.device_id
  const picked = pick && pick.whileTarget === agentTarget ? pick.id : null
  const attentionDevice = deviceList.find((d) => attention(d, readings).needsAttention)?.id
  const focusId = picked ?? agentTarget ?? attentionDevice ?? deviceList.find((d) => d.type === 'cooling')?.id ?? deviceList[0]?.id
  const focus = deviceList.find((d) => d.id === focusId)

  const ordered = [...deviceList].sort((a, b) => SYSTEM_ORDER.indexOf(a.type) - SYSTEM_ORDER.indexOf(b.type))
  const normal = ordered.filter((d) => !attention(d, readings).needsAttention).length
  const openIncidents = (incidents.data ?? []).filter(isOpenIncident).length
  const waiting = pendingApprovals(audit.data ?? []).length
  const auditList = audit.data ?? []
  const count = (d: string) => auditList.filter((a) => a.decision === d).length
  const pendingAction = state.submissions.some((s) => s.status === 'pending' && s.device_id === focusId)

  return (
    <div className="mx-auto box-border max-w-[1440px] px-7 pt-5 pb-10">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="font-mono text-[12px] text-ink-2">
            {session.sessionId ? `Session ${session.sessionId} / ${state.busy ? 'agent working' : 'agent idle'}` : 'No investigation running'}
          </div>
          <h1 className="m-0 mt-0.5 text-[30px] font-semibold">{state.report?.title ?? 'Facility operations'}</h1>
        </div>
        <span className="font-mono text-[12px] text-ink-2">Updated {devices.updatedAt ? clock(new Date(devices.updatedAt)) : '--:--'}</span>
      </div>

      <ProgressStrip state={state} />
      {state.escalation && <EscalationBanner reason={state.escalation.reason} verdict={state.escalation.verdict} />}
      {session.streamError ? (
        <div className="mt-3.5 rounded-panel border border-alert-outline bg-panel">
          <ErrorState error={session.streamError} label="Event stream" />
        </div>
      ) : null}
      {state.lastError && !state.busy ? (
        <div role="alert" className="mt-3.5 rounded-panel border border-alert-outline bg-panel px-3 py-2.5 text-[12px] text-alert-text">
          Agent step failed: {state.lastError}
        </div>
      ) : null}

      <div className="mt-5 grid grid-cols-1 items-start gap-5 lg:grid-cols-2 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)]">
        {/* Instruct and watch the agent */}
        <div className="flex min-w-0 flex-col gap-5">
          <AgentChat
            started={!!session.sessionId}
            busy={state.busy}
            defaultRequest={focus ? `Investigate the ${SYSTEM_LABEL[focus.type].toLowerCase()} readings` : 'Investigate the facility'}
            onStart={session.start}
            onSend={session.send}
            onNew={session.clear}
            reasoning={state.reasoning}
            liveThinking={state.liveThinking}
            liveText={state.liveText}
          />
          <InvestigationLog log={state.log} busy={state.busy} started={!!session.sessionId} />
        </div>

        {/* Evidence and the agent's reasoning */}
        <div className="flex min-w-0 flex-col gap-5">
          <Panel title={`Physical Truth Engine${focus ? `: ${focus.name}` : ''}`}>
            {focus ? (
              <TelemetryChart device={focus} telemetry={readings} />
            ) : devices.error ? (
              <ErrorState error={devices.error} />
            ) : (
              <Loading />
            )}
          </Panel>
          <IncidentPanel report={state.report} busy={state.busy} />
          <SuspiciousContent items={state.report?.suspicious_content ?? []} hasReport={!!state.report} />
          <OutcomePanel outcome={state.outcome} followUps={state.followUps} />
        </div>

        {/* Live state, decision, approval and proof */}
        <div className="flex min-w-0 flex-col gap-5">
          <NumberRail
            title="Live device status"
            lead={devices.data ? { label: 'Systems normal', value: normal, suffix: `/${ordered.length}` } : undefined}
            pairs={
              devices.data
                ? [
                    { label: 'Open incidents', value: openIncidents, highlight: openIncidents > 0 },
                    { label: 'Waiting for you', value: waiting, highlight: waiting > 0 },
                  ]
                : undefined
            }
            tripleTitle="Gateway decisions"
            triple={audit.data ? [{ label: 'Allowed', value: count('ALLOW') }, { label: 'Blocked', value: count('BLOCK') + count('REPLAN') }, { label: 'Approval', value: count('REQUIRE_APPROVAL'), highlight: waiting > 0 }] : undefined}
          >
            <div className="px-3.5 pt-2.5 pb-1 text-[12px] text-header-muted">Readings, controller / independent sensor. Select one to chart it.</div>
            {devices.data ? (
              <ul className="m-0 list-none px-3.5 pb-2.5">
                {ordered.map((d) => (
                  <DeviceCard key={d.id} device={d} telemetry={readings} selected={d.id === focusId} onSelect={() => setPick({ id: d.id, whileTarget: agentTarget })} />
                ))}
              </ul>
            ) : devices.error ? (
              <p role="alert" className="m-0 px-3.5 pb-3 text-[12px] text-[#F08A4B]">{describeError(devices.error)}</p>
            ) : (
              <p className="m-0 px-3.5 pb-3 text-[12px] text-header-muted">Loading...</p>
            )}
          </NumberRail>
          <GatewayVerdict
            proposals={state.proposals}
            submissions={state.submissions}
            submissionTimes={state.submissionTimes}
            devices={deviceList}
            onApprove={session.approve}
            busy={state.busy}
          />
          <BeforeAfter device={focus} audit={auditList} security={security.data ?? []} config={config.data ?? []} pendingAction={pendingAction} />
          <Panel title="Dependencies">
            <ResourceState {...dependencies} isEmpty={(g) => g.nodes.length === 0} empty="No dependencies recorded.">
              {(g) => <DependencyGraph graph={g} targetId={focusId} />}
            </ResourceState>
          </Panel>
          {metrics.data ? (
            <SecurityEvidence metrics={metrics.data} audit={auditList} proposals={state.proposals} />
          ) : (
            <Panel title="Security tests">{metrics.error ? <ErrorState error={metrics.error} /> : <Loading />}</Panel>
          )}
        </div>
      </div>
    </div>
  )
}
