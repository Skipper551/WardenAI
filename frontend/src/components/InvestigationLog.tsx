import { Loader2 } from 'lucide-react'
import type { LogEntry } from '../hooks/useAgentSession'
import { ACTION_LABEL, DECISION_LABEL, TOOL_LABEL, clock, compactJson, humanize, shortId, summarizeResult } from '../lib/format'
import { Panel } from './Panel'
import { Empty } from './StateViews'

const PROPOSAL_STATUS: Record<string, string> = {
  accepted: 'Accepted in dry run',
  needs_approval: 'Needs approval',
  rejected: 'Rejected by the gateway',
  blocked_by_planner: 'Held back by the planner',
  invalid: 'Invalid',
}

function Row({ time, title, children, highlight }: { time: number; title: string; children?: React.ReactNode; highlight?: boolean }) {
  return (
    <li className="grid grid-cols-[64px_minmax(0,1fr)] gap-2.5 border-b border-[#F0EDE6] py-2 last:border-b-0">
      <span className={`font-mono ${highlight ? 'text-sensor' : 'text-ink-3'}`}>{clock(time)}</span>
      <div className="min-w-0">
        <div className="font-semibold">{title}</div>
        {children}
      </div>
    </li>
  )
}

export function InvestigationLog({ log, busy, started }: { log: LogEntry[]; busy: boolean; started: boolean }) {
  return (
    <Panel title="Investigation log">
      {log.length === 0 && !busy ? (
        <Empty>{started ? 'No tool calls yet.' : 'No investigation yet. Each evidence check the agent makes appears here.'}</Empty>
      ) : (
        <ol className="m-0 list-none px-3 pt-1 pb-2 text-[12px]" aria-live="polite">
          {log.map((entry, i) => {
            switch (entry.kind) {
              case 'tool': {
                const t = entry.tool
                if (t.name === 'propose_action') return null
                return (
                  <Row key={`t-${t.id}`} time={t.startedAt} title={TOOL_LABEL[t.name] ?? humanize(t.name)}>
                    <div className="font-mono text-[11px] break-all text-ink-3">
                      {t.name} {compactJson(t.input)}
                    </div>
                    {t.result ? (
                      <div className={t.result.is_error ? 'text-alert-text' : 'text-ink-2'}>
                        {t.result.is_error ? 'Failed. ' : ''}
                        {summarizeResult(t.result.content)}{' '}
                        <span className="font-mono text-ink-3">{t.result.latency_ms} ms</span>
                      </div>
                    ) : (
                      <div className="text-ink-3">Running...</div>
                    )}
                  </Row>
                )
              }
              case 'proposal': {
                const p = entry.record.proposal
                return (
                  <Row key={`p-${entry.seq}`} time={entry.time} title={`Proposed ${entry.record.proposal_id}: ${ACTION_LABEL[p.action].toLowerCase()} on ${p.device_id}`} highlight>
                    <div className="text-ink-2">
                      {PROPOSAL_STATUS[entry.record.status] ?? humanize(entry.record.status)}
                      {entry.record.decision?.rule_ids.length ? ` (${entry.record.decision.rule_ids.join(', ')})` : ''}. Cites{' '}
                      <span className="font-mono">{p.evidence_ids.join(', ') || 'nothing'}</span>.
                    </div>
                  </Row>
                )
              }
              case 'submission': {
                const s = entry.submission
                return (
                  <Row key={`s-${entry.seq}`} time={entry.time} title={`Gateway: ${DECISION_LABEL[s.decision].toLowerCase()}, ${s.status}`}>
                    <div className="text-ink-2">
                      {ACTION_LABEL[s.action]} on {s.device_id}. Proposal <span className="font-mono">{shortId(s.proposal_id)}</span>
                      {entry.origin === 'approval' ? ', after your approval' : entry.origin === 'follow_up' ? ', from the follow-up check' : ''}.
                    </div>
                  </Row>
                )
              }
              case 'follow_up':
                return (
                  <Row key={`f-${entry.seq}`} time={entry.time} title="Follow-up check started">
                    <div className="text-ink-2">Re-reading the device after {entry.executed} executed action{entry.executed === 1 ? '' : 's'}.</div>
                  </Row>
                )
              case 'error':
                return (
                  <Row key={`e-${entry.seq}`} time={entry.time} title="Step failed">
                    <div className="break-words text-alert-text">{entry.message}</div>
                  </Row>
                )
              case 'operator':
                return (
                  <Row key={`o-${i}`} time={entry.time} title="You asked">
                    <div className="text-ink-2">{entry.message}</div>
                  </Row>
                )
            }
          })}
          {busy && (
            <li role="status" className="flex items-center gap-2 py-2 text-ink-2">
              <Loader2 aria-hidden className="size-3.5 animate-spin" />
              Agent working...
            </li>
          )}
        </ol>
      )}
    </Panel>
  )
}
