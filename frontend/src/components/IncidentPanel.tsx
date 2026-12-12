import { ChevronDown, Search } from 'lucide-react'
import { ASSESSMENT_LABEL, CAUSE_LABEL } from '../lib/format'
import type { Assessment, IncidentReport } from '../types/agent'
import { Empty } from './StateViews'

const ORDER: Assessment[] = [
  'best_explanation',
  'plausible',
  'unlikely',
  'ruled_out'
]

const ids = (items: { evidence_id: string }[]) =>
  items.length
    ? items.map(e => e.evidence_id).join(', ')
    : 'None'

export function IncidentPanel({
  report, busy
}: {
  report: IncidentReport | null
  busy: boolean
}) {
  if (!report) {
    return (
      <Empty>
        {busy ? 'Evaluating evidence...' : 'Awaiting investigation.'}
      </Empty>
    )
  }

  const hypotheses = [...report.hypotheses].sort(
    (a, b) => ORDER.indexOf(a.assessment) -
              ORDER.indexOf(b.assessment)
  )

  return (
    <div className="space-y-4 p-4">

      <div className="rounded-2xl bg-[#141414] p-5 text-white">
        <div className="text-xs font-medium text-[#b5b5b5]">
          Primary diagnosis
        </div>

        <div className="mt-2 text-2xl font-bold">
          {CAUSE_LABEL[report.classification]}
        </div>

        <details className="mt-3">
          <summary className="cursor-pointer text-sm text-[#d0d0d0]">
            View findings
          </summary>
          <p className="mt-3 text-sm leading-relaxed">
            {report.summary}
          </p>
        </details>
      </div>

      <div className="flex items-center gap-2">
        <Search className="size-4 text-ink-3" />
        <span className="text-sm font-semibold">
          Possible causes
        </span>
      </div>

      {hypotheses.map(h => (
        <details
          key={h.cause}
          data-testid={`hypothesis-${h.cause}`}
          className="group rounded-xl border border-hairline bg-panel"
        >
          <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 p-4">

            <span className="flex-1 font-semibold">
              {CAUSE_LABEL[h.cause]}
            </span>

            <span className={`rounded-md px-2.5 py-1 text-xs ${
              h.assessment === 'best_explanation'
                ? 'bg-[#141414] text-white'
                : 'bg-ground text-ink-3'
            }`}>
              {h.assessment === 'best_explanation'
                ? 'Most likely'
                : ASSESSMENT_LABEL[h.assessment]}
            </span>

            <ChevronDown className="size-4 shrink-0 transition-transform group-open:rotate-180" />
          </summary>

          <div className="space-y-3 border-t border-hairline p-4">
            <p className="m-0 text-sm leading-relaxed">
              {h.reasoning}
            </p>

            <div className="rounded-lg bg-ground p-3 text-xs">
              <div className="font-semibold">Supporting evidence</div>
              <p className="break-words text-ink-2">
                {ids(h.supporting_evidence)}
              </p>

              <div className="mt-3 font-semibold">Contradicting evidence</div>
              <p className="break-words text-ink-2">
                {ids(h.contradicting_evidence)}
              </p>
            </div>
          </div>
        </details>
      ))}

      <div className="text-xs text-ink-3">
        Evidence-based assessment
      </div>
    </div>
  )
}
