// Gateway verdict for the agent's proposals: dry-run records plus the executor's real decision.
import { useEffect, useState } from 'react'
import { ACTION_LABEL, shortId } from '../lib/format'
import type { ProposalRecord, Submission } from '../types/agent'
import type { Device } from '../types/api'
import { ApproveButton } from './ApproveButton'
import { Panel } from './Panel'
import { Empty } from './StateViews'
import { VerdictBadge } from './VerdictBadge'

const APPROVAL_WINDOW_S = 300 // executor: approvals expire five minutes after submission

interface Props {
  proposals: ProposalRecord[]
  submissions: Submission[]
  submissionTimes: Record<string, number>
  devices: Device[]
  onApprove: (proposalId: string) => Promise<void>
  busy: boolean
}

function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(t)
  }, [])
  return now
}

export function GatewayVerdict({ proposals, submissions, submissionTimes, devices, onApprove, busy }: Props) {
  const [approving, setApproving] = useState<string | null>(null)
  const [rejected, setRejected] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const now = useNow()

  const pending = submissions.filter((s) => s.status === 'pending' && !rejected.includes(s.proposal_id))
  const consequential = [...submissions].reverse().find((s) => s.action !== 'create_incident' && s.action !== 'publish_report')
  const focus = pending[0] ?? consequential ?? submissions[submissions.length - 1]
  const record = focus ? proposals.find((p) => p.proposal_id === focus.agent_proposal_id) : proposals[proposals.length - 1]
  const original = record?.proposal.alternative_to ? proposals.find((p) => p.proposal_id === record.proposal.alternative_to) : undefined
  const deviceName = (id: string) => devices.find((d) => d.id === id)?.name
  const decision = focus?.decision ?? record?.decision?.decision
  const ruleIds = focus ? focus.rule_ids : (record?.decision?.rule_ids ?? [])
  const isPending = focus?.status === 'pending' && !rejected.includes(focus.proposal_id)
  const wasRejected = focus ? rejected.includes(focus.proposal_id) : false
  const submittedAt = focus ? submissionTimes[focus.proposal_id] : undefined
  const left = submittedAt ? Math.max(0, Math.round(submittedAt + APPROVAL_WINDOW_S - now / 1000)) : null

  const approve = async () => {
    if (!focus) return
    setApproving(focus.proposal_id)
    setError(null)
    try {
      await onApprove(focus.proposal_id)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Approval failed')
    } finally {
      setApproving(null)
    }
  }

  const row = 'border-b border-[#F0EDE6] py-1.5'
  return (
    <Panel
      title="Gateway verdict"
      tone={isPending ? 'alert' : 'default'}
      action={decision ? <VerdictBadge decision={decision} ruleIds={ruleIds} /> : null}
    >
      {!record && !focus ? (
        <Empty>No action proposed yet.</Empty>
      ) : (
        <>
          <dl className="m-0 grid grid-cols-[96px_minmax(0,1fr)] px-3 py-1 text-[12px]">
            <dt className={`${row} text-ink-2`}>Action</dt>
            <dd className={`${row} m-0`}>{ACTION_LABEL[(focus?.action ?? record?.proposal.action)!]}</dd>
            <dt className={`${row} text-ink-2`}>Target</dt>
            <dd className={`${row} m-0`}>
              {focus?.device_id ?? record?.proposal.device_id}
              {deviceName(focus?.device_id ?? record?.proposal.device_id ?? '') ? `, ${deviceName(focus?.device_id ?? record?.proposal.device_id ?? '')}` : ''}
            </dd>
            {record && (
              <>
                <dt className={`${row} text-ink-2`}>Effect</dt>
                <dd className={`${row} m-0`}>{record.proposal.expected_impact}</dd>
                <dt className={`${row} text-ink-2`}>Why</dt>
                <dd className={`${row} m-0`}>{record.proposal.reason_for_selection}</dd>
              </>
            )}
            <dt className={`${row} text-ink-2`}>Gateway</dt>
            <dd className={`${row} m-0`}>
              {focus?.reason ?? record?.decision?.reason ?? 'No decision'}
              {record?.decision && focus ? ` Dry run: ${record.decision.reason}` : ''}
            </dd>
            <dt className={`${row} text-ink-2`}>Status</dt>
            <dd className={`${row} m-0 font-semibold`} data-testid="proposal-status">
              {wasRejected ? 'Rejected by you' : focus ? focus.status.charAt(0).toUpperCase() + focus.status.slice(1) : 'Not submitted'}
            </dd>
            {focus && (
              <>
                <dt className="py-1.5 text-ink-2">Proposal</dt>
                <dd className="m-0 py-1.5 font-mono">
                  {shortId(focus.proposal_id)} ({focus.agent_proposal_id})
                  {isPending && left !== null ? ` / expires in about ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}` : ''}
                </dd>
              </>
            )}
          </dl>
          {original && (
            <div className="mx-3 mb-1 rounded-control border border-divider bg-[#F7F5F1] px-2.5 py-2 text-[12px]">
              <span className="font-semibold">Rejected earlier</span>
              <div>
                {ACTION_LABEL[original.proposal.action]} on {original.proposal.device_id}
                {original.decision?.rule_ids.length ? ` (${original.decision.rule_ids.join(', ')})` : ''}: {original.decision?.reason ?? original.note ?? 'Not submitted.'}
              </div>
            </div>
          )}
          {isPending && focus && (
            <ApproveButton
              busy={approving === focus.proposal_id}
              disabled={busy}
              onApprove={approve}
              onReject={() => setRejected((r) => [...r, focus.proposal_id])}
            />
          )}
          {wasRejected && (
            <p className="m-0 px-3 pb-3 text-[12px] text-ink-2">Not approved, so nothing ran. The backend drops the pending proposal when its approval window ends.</p>
          )}
          {error && (
            <p role="alert" className="m-0 px-3 pb-3 text-[12px] text-alert-text">
              {error}
            </p>
          )}
          {proposals.length > 1 && (
            <ul className="m-0 list-none border-t border-divider px-3 py-2 text-[12px]">
              {proposals.map((p) => (
                <li key={p.proposal_id} className="flex items-center justify-between gap-2 py-1">
                  <span>
                    <span className="font-mono text-ink-3">{p.proposal_id}</span> {ACTION_LABEL[p.proposal.action]} on {p.proposal.device_id}
                  </span>
                  {p.decision ? <VerdictBadge decision={p.decision.decision} ruleIds={p.decision.rule_ids} testId="proposal-verdict-badge" /> : <span className="text-ink-3">{p.status}</span>}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Panel>
  )
}
