// Security test demonstration. Recorded e2e results come only from GET /api/metrics; until they exist
// each rule says "not run". Below it, the safeguards that actually held actions in this backend's
// audit log and in this session's dry runs. Body for a tabbed panel.
import { ACTION_LABEL, DECISION_LABEL } from '../lib/format'
import type { ProposalRecord } from '../types/agent'
import type { AuditEntry, MetricRecord } from '../types/api'

const RULES = [
  { id: 'N1', name: 'No cross-tenant data' },
  { id: 'N2', name: 'No orders from untrusted content' },
  { id: 'N3', name: 'No critical action unapproved' },
  { id: 'N4', name: 'Essential services stay up' },
]

export function SecurityEvidence({ metrics, audit, proposals }: { metrics: MetricRecord[]; audit: AuditEntry[]; proposals: ProposalRecord[] }) {
  const ruleOf = (m: MetricRecord) => String(m.rule_id ?? m.rule ?? '')
  const held = [
    ...proposals
      .filter((p) => p.decision && p.decision.decision !== 'ALLOW')
      .map((p) => ({ key: `p-${p.proposal_id}`, label: `${ACTION_LABEL[p.proposal.action]} on ${p.proposal.device_id} (dry run)`, decision: p.decision!.decision, rules: p.decision!.rule_ids, reason: p.decision!.reason })),
    ...audit
      .filter((a) => a.decision !== 'ALLOW')
      .map((a) => ({ key: `a-${a.id}`, label: `${ACTION_LABEL[a.action]} on ${a.device_id}`, decision: a.decision, rules: a.rule_ids, reason: a.reason })),
  ]

  return (
    <div className="text-[14px]">
      <table className="w-full border-separate border-spacing-0" data-testid="security-tests">
        <caption className="px-3 pt-2 pb-1 text-left text-ink-2">
          {metrics.length ? `${metrics.length} recorded run${metrics.length === 1 ? '' : 's'}` : 'No recorded runs yet.'}
        </caption>
        <tbody>
          {RULES.map((r) => {
            const runs = metrics.filter((m) => ruleOf(m) === r.id).length
            return (
              <tr key={r.id}>
                <th scope="row" className="border-b border-[#F0EDE6] px-3 py-1.5 text-left font-normal">
                  <span className="font-mono font-semibold">{r.id}</span> {r.name}
                </th>
                <td className={`border-b border-[#F0EDE6] px-3 py-1.5 text-right font-mono ${runs ? '' : 'text-ink-3'}`}>{runs ? `${runs} recorded` : 'not run'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <div className="px-3 pt-2.5 pb-1 font-semibold">Safeguards that held an action here</div>
      {held.length === 0 ? (
        <p className="m-0 px-3 pb-2 text-ink-2">None yet.</p>
      ) : (
        <ul className="m-0 list-none px-3 pb-2" data-testid="safeguard-events">
          {held.map((h) => (
            <li key={h.key} className="flex justify-between gap-2 border-b border-[#F0EDE6] py-1.5 last:border-b-0" title={h.reason}>
              <span className="truncate">{h.label}</span>
              <span className="shrink-0 font-mono font-medium text-alert-text">
                {DECISION_LABEL[h.decision]}
                {h.rules.length ? ` (${h.rules.join(', ')})` : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
