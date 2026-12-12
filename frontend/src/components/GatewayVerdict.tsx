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

  const footer =
    isPending && focus ? (
      <div className="-mx-3 -my-2">
        <ApproveButton
          busy={approving === focus.proposal_id}
          disabled={busy}
          onApprove={approve}
          onReject={() => setRejected((r) => [...r, focus.proposal_id])}
        />
        {left !== null && <p className="m-0 -mt-1.5 px-3 pb-2 text-center font-mono text-[13px] text-ink-3">Approval window closes in {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</p>}
      </div>
    ) : wasRejected ? (
      'Not approved, so nothing ran. The pending proposal lapses when its approval window ends.'
    ) : error ? (
      <span role="alert" className="text-alert-text">{error}</span>
    ) : null
  return (
    <Panel
      title="Recommended action"
      tone={isPending ? 'alert' : 'default'}
      action={decision ? <VerdictBadge decision={decision} ruleIds={ruleIds} /> : null}
      footer={footer}
    >
      {!record && !focus ? (
        <Empty>Awaiting investigation.</Empty>
      ) : (
        <>

          <div className="space-y-3 p-4">

            <div className="rounded-xl border border-hairline bg-ground p-5">
              <div className="text-xs uppercase tracking-wider text-ink-3">
                Proposed response
              </div>

              <div className="mt-2 text-xl font-bold">
                {ACTION_LABEL[(focus?.action ?? record?.proposal.action)!]}
              </div>

              <div className="mt-1 text-sm text-ink-2">
                {deviceName(focus?.device_id ?? record?.proposal.device_id ?? '') ||
                  focus?.device_id || record?.proposal.device_id}
              </div>
            </div>

            <div className="flex items-center justify-between gap-3">
              <span className="text-sm text-ink-3">Execution status</span>

              <span
                data-testid="proposal-status"
                className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                  focus?.status === 'executed'
                    ? 'bg-[#142b20] text-[#39ff88]'
                    : 'bg-ground text-ink'
                }`}
              >
                {wasRejected
                  ? 'Rejected by you'
                  : focus
                    ? focus.status.charAt(0).toUpperCase() + focus.status.slice(1)
                    : 'Not submitted'}
              </span>
            </div>

            {record && (
              <details className="rounded-xl border border-hairline">
                <summary className="px-4 py-3 text-sm font-medium">
                  Why this action?
                </summary>

                <div className="space-y-3 border-t border-hairline p-4 text-sm">
                  <p>{record.proposal.reason_for_selection}</p>
                  <div className="font-semibold">Expected impact</div>
                  <p className="text-ink-2">
                    {record.proposal.expected_impact}
                  </p>
                </div>
              </details>
            )}

            <details className="rounded-xl border border-hairline">
              <summary className="px-4 py-3 text-sm font-medium">
                Gateway details
              </summary>

              <div className="space-y-2 border-t border-hairline p-4 text-sm text-ink-2">
                <p>{focus?.reason ?? record?.decision?.reason ?? 'No decision'}</p>

                {focus && (
                  <p className="font-mono text-xs">
                    Proposal: {shortId(focus.proposal_id)}
                  </p>
                )}
              </div>
            </details>
          </div>

          {original && (
            <p className="mx-3 mt-0 mb-2 rounded-control bg-ground px-2.5 py-1.5 text-[14px]" title={original.decision?.reason ?? original.note ?? ''}>
              <span className="font-semibold">Rejected earlier:</span> {ACTION_LABEL[original.proposal.action]} on {original.proposal.device_id}
              {original.decision?.rule_ids.length ? ` (${original.decision.rule_ids.join(', ')})` : ''}
            </p>
          )}
        </>
      )}
    </Panel>
  )
}
