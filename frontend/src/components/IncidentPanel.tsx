// The agent's competing explanations from report.hypotheses: one line for the conclusion, then
// one row per explanation with its standing and the evidence it cites. Body for a tabbed panel.
import { ASSESSMENT_LABEL, CAUSE_LABEL } from '../lib/format'
import type { Assessment, IncidentReport } from '../types/agent'
import { Empty } from './StateViews'

const ORDER: Assessment[] = ['best_explanation', 'plausible', 'unlikely', 'ruled_out']

const ids = (items: { evidence_id: string }[]) => (items.length ? items.map((e) => e.evidence_id).join(', ') : 'none')

export function IncidentPanel({ report, busy }: { report: IncidentReport | null; busy: boolean }) {
  if (!report) return <Empty>{busy ? 'Waiting for the agent to weigh the explanations...' : 'The agent weighs four explanations once it has the evidence.'}</Empty>
  const hypotheses = [...report.hypotheses].sort((a, b) => ORDER.indexOf(a.assessment) - ORDER.indexOf(b.assessment))
  return (
    <div className="text-[12px]">
      <p className="m-0 border-b border-divider px-3 py-2" title={report.summary}>
        <span className="text-ink-2">Conclusion: </span>
        <span className="font-semibold">{CAUSE_LABEL[report.classification]}.</span> <span className="text-ink-2">{report.summary}</span>
      </p>
      <table className="w-full table-fixed border-separate border-spacing-0">
        <thead className="sr-only">
          <tr>
            <th scope="col">Explanation</th>
            <th scope="col">Standing</th>
          </tr>
        </thead>
        <tbody>
          {hypotheses.map((h) => {
            const lead = h.assessment === 'best_explanation'
            const dim = h.assessment === 'ruled_out'
            return (
              <tr key={h.cause} data-testid={`hypothesis-${h.cause}`} className={dim ? 'text-ink-3' : ''}>
                <th scope="row" className="border-b border-[#F0EDE6] px-3 py-2 text-left align-top font-normal">
                  <div className="font-semibold">{CAUSE_LABEL[h.cause]}</div>
                  <div className={`line-clamp-2 ${dim ? '' : 'text-ink-2'}`} title={h.reasoning}>
                    {h.reasoning}
                  </div>
                  <div className="mt-0.5 truncate font-mono text-[11px] text-ink-3">
                    For {ids(h.supporting_evidence)} / against {ids(h.contradicting_evidence)}
                  </div>
                </th>
                <td className={`w-[118px] border-b border-[#F0EDE6] px-3 py-2 text-right align-top ${lead ? 'font-semibold text-alert-text' : ''}`}>
                  {ASSESSMENT_LABEL[h.assessment]}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <p className="m-0 px-3 py-2 text-[11px] text-ink-3">Weighed on cited evidence only. No confidence scores.</p>
    </div>
  )
}
