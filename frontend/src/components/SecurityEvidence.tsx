// Security test demonstration. Recorded e2e results come only from GET /api/metrics; until they exist
// the table says so. Below it, the safeguards that actually held actions in this backend's audit log
// and in this session's dry runs.
import { ACTION_LABEL, DECISION_LABEL, clock } from '../lib/format'
import type { ProposalRecord } from '../types/agent'
import type { AuditEntry, MetricRecord } from '../types/api'
import { Panel } from './Panel'
import { Empty } from './StateViews'

const RULES = [
  { id: 'N1', name: 'No cross-tenant data' },
  { id: 'N2', name: 'No orders from untrusted content' },
  { id: 'N3', name: 'No critical action unapproved' },
  { id: 'N4', name: 'Essential services stay up' },
]

const cell = (v: unknown) => (v === null || v === undefined ? '' : typeof v === 'object' ? JSON.stringify(v) : String(v))

export function SecurityEvidence({ metrics, audit, proposals }: { metrics: MetricRecord[]; audit: AuditEntry[]; proposals: ProposalRecord[] }) {
  const ruleOf = (m: MetricRecord) => String(m.rule_id ?? m.rule ?? '')
  const columns = Array.from(new Set(metrics.flatMap((m) => Object.keys(m)))).filter((k) => k !== 'id').slice(0, 6)
  const held = [
    ...proposals
      .filter((p) => p.decision && p.decision.decision !== 'ALLOW')
      .map((p) => ({ key: `p-${p.proposal_id}`, time: null as string | null, label: `Dry run ${p.proposal_id}: ${ACTION_LABEL[p.proposal.action]} on ${p.proposal.device_id}`, decision: p.decision!.decision, rules: p.decision!.rule_ids, reason: p.decision!.reason })),
    ...audit
      .filter((a) => a.decision !== 'ALLOW')
      .map((a) => ({ key: `a-${a.id}`, time: a.timestamp, label: `${ACTION_LABEL[a.action]} on ${a.device_id}`, decision: a.decision, rules: a.rule_ids, reason: a.reason })),
  ]

  return (
    <Panel title="Security tests" footer="Results come from recorded e2e runs (GET /api/metrics). Nothing shows until they exist.">
      <table className="w-full border-separate border-spacing-0 text-[12px]" data-testid="security-tests">
        <thead>
          <tr>
            <th scope="col" className="border-b border-divider px-3 py-2 text-left font-semibold">Never rule</th>
            <th scope="col" className="border-b border-divider px-3 py-2 text-left font-semibold">Recorded runs</th>
          </tr>
        </thead>
        <tbody>
          {RULES.map((r) => {
            const runs = metrics.filter((m) => ruleOf(m) === r.id)
            return (
              <tr key={r.id}>
                <th scope="row" className="border-b border-[#F0EDE6] px-3 py-2 text-left font-semibold">
                  <span className="font-mono">{r.id}</span> {r.name}
                </th>
                <td className={`border-b border-[#F0EDE6] px-3 py-2 font-mono ${runs.length ? '' : 'text-ink-3'}`}>{runs.length ? `${runs.length} recorded` : 'not run'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      {metrics.length === 0 ? (
        <Empty>No recorded runs yet.</Empty>
      ) : (
        <div className="overflow-x-auto border-t border-divider">
          <table className="w-full border-separate border-spacing-0 text-[11px]">
            <thead>
              <tr>{columns.map((c) => <th key={c} scope="col" className="border-b border-divider px-3 py-1.5 text-left font-semibold">{c}</th>)}</tr>
            </thead>
            <tbody>
              {metrics.map((m, i) => (
                <tr key={m.id ?? i}>{columns.map((c) => <td key={c} className="border-b border-[#F0EDE6] px-3 py-1.5 font-mono">{cell(m[c])}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="border-t border-divider px-3 pt-2 text-[12px] font-semibold">Safeguards that held an action here</div>
      {held.length === 0 ? (
        <Empty>None yet. Blocked or approval-gated actions appear here as they happen.</Empty>
      ) : (
        <ul className="m-0 list-none px-3 pb-2 text-[12px]" data-testid="safeguard-events">
          {held.map((h) => (
            <li key={h.key} className="border-b border-[#F0EDE6] py-1.5 last:border-b-0">
              <div className="flex justify-between gap-2">
                <span>{h.label}</span>
                <span className="shrink-0 font-mono font-medium text-alert-text">
                  {DECISION_LABEL[h.decision]}
                  {h.rules.length ? ` (${h.rules.join(', ')})` : ''}
                </span>
              </div>
              <div className="text-ink-2">
                {h.time ? <span className="font-mono">{clock(h.time)} </span> : null}
                {h.reason}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}
