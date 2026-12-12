import { Check } from 'lucide-react'
import type { SessionState } from '../hooks/useAgentSession'

/** Progress of the current session, derived from step, report, proposal and submission events. */
export function ProgressStrip({ state }: { state: SessionState }) {
  const pending = state.submissions.some((s) => s.status === 'pending')
  const steps = [
    { label: 'Detected', done: state.started },
    { label: 'Investigated', done: Object.values(state.tools).some((t) => t.result) },
    { label: 'Explanations', done: !!state.report },
    { label: 'Proposed', done: state.proposals.length > 0 },
    { label: 'Approval', done: state.submissions.some((s) => s.status !== 'pending' && s.action === 'restrict_remote_access') || (state.submissions.length > 0 && !pending), active: pending },
    { label: 'Executed', done: state.submissions.some((s) => s.status === 'executed') && !pending },
    { label: 'Verified', done: !!state.outcome },
  ]
  const current = steps.findIndex((s) => s.active || !s.done)
  return (
    <ol aria-label="Incident progress" className="m-0 grid shrink-0 list-none grid-cols-2 gap-px overflow-hidden rounded-panel border border-hairline bg-hairline p-0 text-[12px] font-semibold sm:grid-cols-4 lg:grid-cols-7">
      {steps.map((s, i) => {
        const isCurrent = state.started && i === current
        const status = isCurrent ? (s.active ? 'Now' : state.busy ? 'In progress' : 'Next') : s.done ? 'Done' : 'Waiting'
        return (
          <li
            key={s.label}
            aria-current={isCurrent ? 'step' : undefined}
            className={`flex items-center justify-between gap-2 px-2.5 py-1.5 ${isCurrent ? 'bg-alert text-ink' : s.done ? 'bg-panel text-ink' : 'bg-panel text-ink-3'}`}
          >
            <span className="truncate whitespace-nowrap">
              <span className={`font-mono ${s.done && !isCurrent ? 'text-ok' : ''}`}>{String(i + 1).padStart(2, '0')}</span> {s.label}
            </span>
            <span className="flex shrink-0 items-center gap-1 font-mono text-[11px] font-normal">
              {s.done && !isCurrent && <Check aria-hidden className="size-3 text-ok" />}
              {status}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
