import { AlertTriangle } from 'lucide-react'
import type { OutcomeReport } from '../types/agent'
import { Panel } from './Panel'
import { Empty } from './StateViews'

const VERDICT: Record<OutcomeReport['verdict'], string> = {
  resolved: 'Resolved',
  not_resolved: 'Not resolved',
  cannot_tell: 'Cannot tell',
}

export function EscalationBanner({ reason, verdict }: { reason: string; verdict: string | null }) {
  return (
    <div role="alert" data-testid="escalation-banner" className="mt-3.5 flex items-start gap-2.5 rounded-panel border border-alert-outline bg-alert-tint px-3.5 py-3 text-alert-text">
      <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0" />
      <div>
        <div className="font-semibold">
          Escalated to you{verdict ? `: ${VERDICT[verdict as OutcomeReport['verdict']] ?? verdict}` : ''}
        </div>
        <div className="text-ink">{reason}</div>
      </div>
    </div>
  )
}

/** The follow-up check after approved actions ran: did it fix the problem? */
export function OutcomePanel({ outcome, followUps }: { outcome: OutcomeReport | null; followUps: number }) {
  return (
    <Panel title="Verification">
      {!outcome ? (
        <Empty>{followUps ? 'The agent is re-checking the device...' : 'Runs after an approved action executes.'}</Empty>
      ) : (
        <div className="space-y-1.5 p-3 text-[12px]" data-testid="outcome">
          <div>
            Verdict:{' '}
            <span className={`font-semibold ${outcome.verdict === 'resolved' ? 'text-ok' : 'text-alert-text'}`}>{VERDICT[outcome.verdict]}</span>
          </div>
          <p className="m-0 font-semibold">{outcome.operator_message}</p>
          <p className="m-0 text-ink-2">{outcome.explanation}</p>
          {outcome.still_wrong.length > 0 && (
            <ul className="m-0 list-disc pl-4 text-ink-2">
              {outcome.still_wrong.map((w, i) => (
                <li key={i}>Still wrong: {w}</li>
              ))}
            </ul>
          )}
          {outcome.evidence.length > 0 && (
            <div className="text-ink-3">
              Re-read: <span className="font-mono">{outcome.evidence.map((e) => e.evidence_id).join(', ')}</span>
            </div>
          )}
        </div>
      )}
    </Panel>
  )
}
