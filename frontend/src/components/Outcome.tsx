import { VERDICT } from '../lib/format'
import type { OutcomeReport } from '../types/agent'
import { Empty } from './StateViews'

/** The follow-up check after approved actions ran: did it fix the problem? Body for a tabbed panel. */
export function OutcomePanel({ outcome, followUps }: { outcome: OutcomeReport | null; followUps: number }) {
  if (!outcome) return <Empty>{followUps ? 'The agent is re-checking the device...' : 'Runs after an approved action executes.'}</Empty>
  return (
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
  )
}
