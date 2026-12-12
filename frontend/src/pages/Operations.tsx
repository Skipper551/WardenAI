// The working screen. On a wide screen it fills the window exactly and every panel has a fixed place:
// new content scrolls inside its panel or lands in a tab, so nothing pushes anything else around.
// Left: the device the incident is about, live, with the agent's explanations and test evidence.
// Centre: the conversation with the agent. Right: the decision to approve and its before/after state.
import { useMemo, useState } from 'react'
import { AgentChat } from '../components/AgentChat'
import { BeforeAfter } from '../components/BeforeAfter'
import { GatewayVerdict } from '../components/GatewayVerdict'
import { IncidentPanel } from '../components/IncidentPanel'
import { InvestigationLog, ReasoningView } from '../components/InvestigationLog'
import { OutcomePanel } from '../components/Outcome'
import { Panel, type PanelTab } from '../components/Panel'
import { ProgressStrip } from '../components/ProgressStrip'
import { SecurityEvidence } from '../components/SecurityEvidence'
import { ErrorState, Loading } from '../components/StateViews'
import { StatusLamp } from '../components/StatusLamp'
import { SuspiciousContent } from '../components/SuspiciousContent'
import { TelemetryChart } from '../components/TelemetryChart'
import { useAgentSession } from '../hooks/useAgentSession'
import { useResource } from '../hooks/useResource'
import { attention, primaryReading } from '../lib/derive'
import { SYSTEM_LABEL, VERDICT, clock } from '../lib/format'
import { api, describeError } from '../services/api'

const POLL_MS = 4000

/** Tabs that flag new content until they are opened. `sig` changes whenever a tab's content does. */
function useTabs(ids: string[], sig: Record<string, string>) {
  const [tab, setTab] = useState(ids[0])
  const [seen, setSeen] = useState<Record<string, string>>({})
  const select = (id: string) => {
    setSeen((s) => ({ ...s, [tab]: sig[tab], [id]: sig[id] }))
    setTab(id)
  }
  const flag = (id: string) => id !== tab && !!sig[id] && seen[id] !== sig[id]
  return { tab, select, flag }
}

export function Operations() {
  const session = useAgentSession('operations')
  const { state } = session

  // Refetch read endpoints on a timer and whenever a submission lands, so state follows the agent.
  const submissionsSeen = state.submissions.map((s) => `${s.proposal_id}:${s.status}`).join(',')
  const devices = useResource(api.devices, [submissionsSeen], POLL_MS)
  const telemetry = useResource(() => api.telemetry(), [submissionsSeen], POLL_MS)
  const audit = useResource(api.audit, [submissionsSeen], POLL_MS)
  const security = useResource(api.deviceSecurity, [submissionsSeen], POLL_MS)
  const config = useResource(() => api.configurationHistory(), [submissionsSeen], POLL_MS)
  const metrics = useResource(api.metrics, [], 15000)

  const deviceList = useMemo(() => devices.data ?? [], [devices.data])
  const readings = useMemo(() => telemetry.data ?? [], [telemetry.data])
  const auditList = audit.data ?? []

  // The device this screen is about: the one the agent is acting on, else the first needing attention.
  const agentTarget = state.submissions[state.submissions.length - 1]?.device_id ?? state.proposals.find((p) => p.status !== 'rejected')?.proposal.device_id
  const attentionDevice = deviceList.find((d) => attention(d, readings).needsAttention)?.id
  const focusId = agentTarget ?? attentionDevice ?? deviceList.find((d) => d.type === 'cooling')?.id ?? deviceList[0]?.id
  const focus = deviceList.find((d) => d.id === focusId)
  const focusState = focus ? attention(focus, readings) : undefined

  const pendingAction = state.submissions.some((s) => s.status === 'pending' && s.device_id === focusId)
  const waiting = state.submissions.some((s) => s.status === 'pending')

  const chat = useTabs(['activity', 'reasoning'], {
    activity: String(state.log.length),
    reasoning: state.reasoning.length || state.liveThinking || state.liveText ? `${state.reasoning.length}:${state.liveText.length}` : '',
  })
  const chatTabs: PanelTab[] = [
    { id: 'activity', label: 'Conversation', flag: chat.flag('activity') },
    { id: 'reasoning', label: 'Thinking', flag: chat.flag('reasoning') },
  ]

  const suspicious = state.report?.suspicious_content ?? []
  const detail = useTabs(['explanations', 'untrusted', 'verification', 'tests'], {
    explanations: state.report ? 'report' : '',
    untrusted: suspicious.length ? String(suspicious.length) : '',
    verification: state.outcome ? 'outcome' : '',
    tests: '',
  })
  const detailTabs: PanelTab[] = [
    { id: 'explanations', label: 'Explanations', flag: detail.flag('explanations') },
    { id: 'untrusted', label: 'Untrusted', flag: detail.flag('untrusted') },
    { id: 'verification', label: 'Verification', flag: detail.flag('verification') },
    { id: 'tests', label: 'Tests' },
  ]

  // One status line instead of banners: the most important thing happening right now.
  let status: { text: string; tone: 'alert' | 'ok' | 'plain'; testId?: string }
  if (session.streamError) status = { text: `Event stream: ${describeError(session.streamError)}`, tone: 'alert' }
  else if (state.lastError && !state.busy) status = { text: `Agent step failed: ${state.lastError}`, tone: 'alert' }
  else if (state.escalation)
    status = {
      text: `Escalated to you${state.escalation.verdict ? ` (${VERDICT[state.escalation.verdict] ?? state.escalation.verdict})` : ''}: ${state.escalation.reason}`,
      tone: 'alert',
      testId: 'escalation-banner',
    }
  else if (state.outcome) status = { text: `${VERDICT[state.outcome.verdict]}: ${state.outcome.operator_message}`, tone: state.outcome.verdict === 'resolved' ? 'ok' : 'alert' }
  else if (waiting) status = { text: 'Waiting for your approval', tone: 'alert' }
  else if (session.sessionId) status = { text: state.busy ? 'Agent working' : 'Agent idle', tone: 'plain' }
  else status = { text: 'No investigation running', tone: 'plain' }

  return (
    <div className="mx-auto box-border flex max-w-[1440px] flex-col gap-3 px-5 pt-3 pb-4 lg:h-full">
      <div className="flex shrink-0 items-baseline gap-4">
        <h1 className="m-0 shrink-0 text-[20px] font-semibold">Operations</h1>
        <p
          role={status.tone === 'alert' ? 'alert' : 'status'}
          data-testid={status.testId}
          title={status.text}
          className={`m-0 min-w-0 flex-1 truncate text-[13px] ${status.tone === 'alert' ? 'font-semibold text-alert-text' : status.tone === 'ok' ? 'font-semibold text-ok' : 'text-ink-2'}`}
        >
          {status.text}
        </p>
        <span className="shrink-0 font-mono text-[12px] text-ink-3">Updated {devices.updatedAt ? clock(new Date(devices.updatedAt)) : '--:--'}</span>
      </div>

      <ProgressStrip state={state} />

      <div className="grid grid-cols-1 gap-3 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.45fr)_minmax(0,1fr)]">
        <div className="flex min-w-0 flex-col gap-3 lg:min-h-0">
          <Panel
            title={focus ? `${focus.name} (${focus.id})` : 'Device'}
            action={
              focus ? (
                <span
                  data-testid={`device-tile-${focus.id}`}
                  data-status={focusState?.needsAttention ? 'attention' : 'normal'}
                  title={focusState?.reasons.join('. ') || focus.status}
                  className={`flex shrink-0 items-center gap-1.5 text-[12px] font-semibold ${focusState?.needsAttention ? 'text-alert-text' : 'text-ok'}`}
                >
                  <StatusLamp state={focusState?.needsAttention ? 'attention' : 'ok'} />
                  {focusState?.needsAttention ? 'Needs attention' : 'Normal'}
                </span>
              ) : null
            }
          >
            {focus ? (
              <>
                <div className="flex justify-between gap-3 px-3 pt-2 text-[12px] text-ink-2">
                  <span>
                    {SYSTEM_LABEL[focus.type]}, {focus.status}
                  </span>
                  <span className="font-mono text-ink">{primaryReading(focus, readings)}</span>
                </div>
                <TelemetryChart device={focus} telemetry={readings} height="h-[140px] [@media(min-height:840px)]:h-[200px]" />
              </>
            ) : devices.error ? (
              <ErrorState error={devices.error} />
            ) : (
              <Loading />
            )}
          </Panel>
          <Panel fill tabs={detailTabs} tab={detail.tab} onTab={detail.select}>
            <div hidden={detail.tab !== 'explanations'}>
              <IncidentPanel report={state.report} busy={state.busy} />
            </div>
            <div hidden={detail.tab !== 'untrusted'}>
              <SuspiciousContent items={suspicious} hasReport={!!state.report} />
            </div>
            <div hidden={detail.tab !== 'verification'}>
              <OutcomePanel outcome={state.outcome} followUps={state.followUps} />
            </div>
            <div hidden={detail.tab !== 'tests'}>
              {metrics.data ? <SecurityEvidence metrics={metrics.data} audit={auditList} proposals={state.proposals} /> : metrics.error ? <ErrorState error={metrics.error} /> : <Loading />}
            </div>
          </Panel>
        </div>

        <div className="flex min-w-0 flex-col lg:min-h-0">
          <AgentChat
            started={!!session.sessionId}
            busy={state.busy}
            authorised={session.authorised}
            defaultRequest={focus ? `Investigate the ${SYSTEM_LABEL[focus.type].toLowerCase()} readings` : 'Investigate the facility'}
            onStart={session.start}
            onSend={session.send}
            onNew={session.clear}
            tabs={chatTabs}
            tab={chat.tab}
            onTab={chat.select}
          >
            <div hidden={chat.tab !== 'activity'}>
              <InvestigationLog log={state.log} busy={state.busy} started={!!session.sessionId} liveText={state.liveText} />
            </div>
            <div hidden={chat.tab !== 'reasoning'}>
              <ReasoningView reasoning={state.reasoning} liveThinking={state.liveThinking} liveText={state.liveText} busy={state.busy} />
            </div>
          </AgentChat>
        </div>

        <div className="flex min-w-0 flex-col gap-3 lg:min-h-0">
          <GatewayVerdict
            proposals={state.proposals}
            submissions={state.submissions}
            submissionTimes={state.submissionTimes}
            devices={deviceList}
            onApprove={session.approve}
            busy={state.busy}
          />
          <BeforeAfter device={focus} audit={auditList} security={security.data ?? []} config={config.data ?? []} pendingAction={pendingAction} />
        </div>
      </div>
    </div>
  )
}
