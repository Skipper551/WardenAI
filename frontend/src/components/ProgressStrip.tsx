import { Check, LoaderCircle, ArrowRight } from 'lucide-react'
import type { SessionState } from '../hooks/useAgentSession'

export function ProgressStrip({ state }: { state: SessionState }) {
  const pending = state.submissions.some(
    s => s.status === 'pending'
  )

  const detected = state.started

  const investigated =
    detected &&
    Object.values(state.tools).some(t => t.result)

  const diagnosed =
    investigated && !!state.report

  const decided =
    diagnosed && state.proposals.length > 0

  const approved =
    decided &&
    state.submissions.length > 0 &&
    !pending

  const executed =
    approved &&
    state.submissions.some(s => s.status === 'executed')

  const verified = !!state.outcome

  const steps = [
    {
      label: 'Detect',
      description: 'Identifying the anomaly',
      done: detected
    },
    {
      label: 'Investigate',
      description: 'Collecting relevant evidence',
      done: investigated
    },
    {
      label: 'Diagnose',
      description: 'Evaluating possible causes',
      done: diagnosed
    },
    {
      label: 'Decide',
      description: 'Evaluating the proposed response',
      done: decided
    },
    {
      label: 'Approve',
      description: 'Reviewing action permissions',
      done: approved
    },
    {
      label: 'Execute',
      description: 'Applying the authorised action',
      done: executed
    },
    {
      label: 'Verify',
      description: 'Checking the final outcome',
      done: verified
    }
  ]

  const finished = verified && !pending && !state.busy

  const current = finished
    ? -1
    : pending && diagnosed && decided
      ? 4
      : steps.findIndex(s => !s.done)

  const active = steps[current]
  const completed = steps.filter(s => s.done).length

  return (
    <section
      aria-label="Investigation progress"
      className="rounded-[20px] border border-hairline bg-white p-5"
    >
      <div className="flex items-center justify-between gap-4">
        <div className="text-sm font-semibold text-ink">
          Investigation progress
        </div>

        <span className="text-sm text-ink-3">
          {completed} / 7 stages
        </span>
      </div>

      <ol className="my-5 grid list-none grid-cols-4 gap-3 p-0 lg:grid-cols-7">
        {steps.map((step, i) => {
          const selected = state.started && i === current

          return (
            <li
              key={step.label}
              aria-current={selected ? 'step' : undefined}
              className="flex flex-col items-center gap-2"
            >
              <div
                className={`flex size-10 items-center justify-center rounded-full text-sm font-bold transition-all duration-300 ${
                  selected
                    ? 'bg-[#141414] text-white'
                    : step.done
                      ? 'bg-[#142b20] text-[#39ff88]'
                      : 'bg-[#e8e9e5] text-[#858585]'
                }`}
              >
                {selected && state.busy && !pending
                  ? <LoaderCircle className="size-5 animate-spin" />
                  : step.done && !selected
                    ? <Check className="size-5" />
                    : String(i + 1).padStart(2, '0')
                }
              </div>

              <span className={`text-center text-sm ${
                selected
                  ? 'font-bold text-ink'
                  : step.done
                    ? 'font-medium text-ink'
                    : 'text-ink-3'
              }`}>
                {step.label}
              </span>
            </li>
          )
        })}
      </ol>

      <div className="h-1.5 overflow-hidden rounded-full bg-[#dedfdb]">
        <div
          className="h-full rounded-full bg-[#39ff88] transition-all duration-500"
          style={{ width: `${completed / 7 * 100}%` }}
        />
      </div>

      <div
        aria-live="polite"
        className="mt-4 flex items-center gap-3 rounded-xl bg-ground px-4 py-3"
      >
        <ArrowRight className="size-5 shrink-0 text-ink-2" />

        <div>
          <div className="font-semibold">
            {!state.started
              ? 'Ready to investigate'
              : pending
                ? 'Your approval is required'
                : finished
                  ? 'Investigation finished'
                  : active?.label ?? 'Processing'
            }
          </div>

          <div className="text-sm text-ink-2">
            {!state.started
              ? 'Start an investigation to begin.'
              : pending
                ? 'Review the proposed action before execution.'
                : finished
                  ? 'Review the verification outcome.'
                  : active?.description
            }
          </div>
        </div>
      </div>
    </section>
  )
}
