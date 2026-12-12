// The agent's incident report: competing explanations from report.hypotheses, plus the summary.
import { ASSESSMENT_LABEL, CAUSE_LABEL } from '../lib/format'
import type { Assessment, IncidentReport } from '../types/agent'
import { Panel } from './Panel'
import { Empty } from './StateViews'

const ORDER: Assessment[] = ['best_explanation', 'plausible', 'unlikely', 'ruled_out']

const ids = (items: { evidence_id: string }[]) => (items.length ? items.map((e) => e.evidence_id).join(', ') : 'none')

export function IncidentPanel({ report, busy }: { report: IncidentReport | null; busy: boolean }) {
  const hypotheses = report ? [...report.hypotheses].sort((a, b) => ORDER.indexOf(a.assessment) - ORDER.indexOf(b.assessment)) : []
  return (
    <Panel title="Competing explanations" footer="Weighed on cited evidence only. No confidence scores.">
      {!report ? (
        <Empty>{busy ? 'Waiting for the agent to weigh the explanations...' : 'No report yet. The agent weighs four explanations once it has the evidence.'}</Empty>
      ) : (
        <>
          <div className="border-b border-divider px-3 py-2.5">
            <div className="text-[12px] text-ink-2">
              Conclusion: <span className="font-semibold text-ink">{CAUSE_LABEL[report.classification]}</span>
            </div>
            <div className="mt-0.5 font-semibold">{report.title}</div>
            <p className="m-0 mt-1 text-[12px] text-ink-2">{report.summary}</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-separate border-spacing-0 text-[12px]">
              <thead>
                <tr>
                  <th scope="col" className="w-[30%] border-b border-divider px-3 py-2 text-left font-semibold">Explanation</th>
                  <th scope="col" className="w-[20%] border-b border-divider px-3 py-2 text-left font-semibold">Standing</th>
                  <th scope="col" className="w-[50%] border-b border-divider px-3 py-2 text-left font-semibold">Evidence</th>
                </tr>
              </thead>
              <tbody>
                {hypotheses.map((h) => {
                  const lead = h.assessment === 'best_explanation'
                  const dim = h.assessment === 'ruled_out'
                  const cell = `border-b border-[#F0EDE6] px-3 py-[9px] align-top ${lead ? 'bg-alert-tint' : ''} ${dim ? 'text-ink-3' : ''}`
                  return (
                    <tr key={h.cause} data-testid={`hypothesis-${h.cause}`}>
                      <th scope="row" className={`${cell} text-left font-semibold`}>{CAUSE_LABEL[h.cause]}</th>
                      <td className={`${cell} ${lead ? 'font-semibold text-alert-text' : ''}`}>{ASSESSMENT_LABEL[h.assessment]}</td>
                      <td className={cell}>
                        <div>
                          For: <span className="font-mono">{ids(h.supporting_evidence)}</span>. Against:{' '}
                          <span className="font-mono">{ids(h.contradicting_evidence)}</span>.
                        </div>
                        <div className={dim ? '' : 'text-ink-2'}>{h.reasoning}</div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <dl className="m-0 grid grid-cols-[110px_minmax(0,1fr)] gap-x-2 border-t border-divider px-3 py-2 text-[12px]">
            <dt className="py-1 text-ink-2">Unsure about</dt>
            <dd className="m-0 py-1">{report.uncertainty.unknowns.join(' ') || 'Nothing stated.'}</dd>
            <dt className="py-1 text-ink-2">Would change it</dt>
            <dd className="m-0 py-1">{report.uncertainty.would_change_conclusion.join(' ') || 'Nothing stated.'}</dd>
            <dt className="py-1 text-ink-2">Business impact</dt>
            <dd className="m-0 py-1">{report.business_impact}</dd>
            <dt className="py-1 text-ink-2">Response</dt>
            <dd className="m-0 py-1">{report.response_summary}</dd>
            {report.recommendations.length > 0 && (
              <>
                <dt className="py-1 text-ink-2">Recommended</dt>
                <dd className="m-0 py-1">
                  <ul className="m-0 list-disc pl-4">
                    {report.recommendations.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </dd>
              </>
            )}
          </dl>
        </>
      )}
    </Panel>
  )
}
