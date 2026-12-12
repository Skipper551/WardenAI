// Streamed tool calls, proposals and gateway submissions, one compact line each, plus the
// agent's streamed reasoning. Both are bodies for a tabbed panel and keep themselves scrolled down.
import { Loader2 } from 'lucide-react'
import type { LogEntry, ReasoningTurn } from '../hooks/useAgentSession'
import { useStickToBottom } from '../lib/useStickToBottom'
import { ACTION_LABEL, DECISION_LABEL, TOOL_LABEL, clock, compactJson, humanize, summarizeResult } from '../lib/format'
import { Empty } from './StateViews'

const PROPOSAL_STATUS: Record<string, string> = {
  accepted: 'accepted in dry run',
  needs_approval: 'needs approval',
  rejected: 'rejected by the gateway',
  blocked_by_planner: 'held back by the planner',
  invalid: 'invalid',
}

function Row({ time, title, detail, tone, hint }: { time: number; title: string; detail?: string; tone?: 'alert' | 'muted'; hint?: string }) {
  return (
    <li className="grid grid-cols-[56px_minmax(0,1fr)] gap-2 border-b border-[#F0EDE6] py-1.5 last:border-b-0" title={hint}>
      <span className="font-mono text-ink-3">{clock(time)}</span>
      <div className="min-w-0">
        <div className={`truncate font-semibold ${tone === 'alert' ? 'text-alert-text' : ''}`}>{title}</div>
        {detail && <div className={`truncate ${tone === 'muted' ? 'text-ink-3' : 'text-ink-2'}`}>{detail}</div>}
      </div>
    </li>
  )
}

export function InvestigationLog({ log, busy, started, liveText = '' }: { log: LogEntry[]; busy: boolean; started: boolean; liveText?: string }) {
  const end = useStickToBottom<HTMLLIElement>(`${log.length}:${liveText.length}:${busy}:${log.filter((e) => e.kind === 'tool' && e.tool.result).length}`)
  if (log.length === 0 && !busy) return <Empty>{started ? 'Nothing yet.' : 'Tell the agent what to look into, or run it empty to let the monitor check first. Its tool calls and replies stream in here.'}</Empty>
  return (
    <ol className="m-0 list-none px-3 py-1 text-[12px]" aria-live="polite">
      {log.map((entry, i) => {
        switch (entry.kind) {
          case 'tool': {
            const t = entry.tool
            if (t.name === 'propose_action') return null
            const result = t.result
              ? `${t.result.is_error ? 'Failed. ' : ''}${summarizeResult(t.result.content)} (${t.result.latency_ms} ms)`
              : 'Running...'
            return (
              <Row
                key={`t-${t.id}`}
                time={t.startedAt}
                title={TOOL_LABEL[t.name] ?? humanize(t.name)}
                detail={result}
                tone={t.result?.is_error ? 'alert' : t.result ? undefined : 'muted'}
                hint={`${t.name} ${compactJson(t.input)}`}
              />
            )
          }
          case 'proposal': {
            const p = entry.record.proposal
            const rules = entry.record.decision?.rule_ids.length ? ` (${entry.record.decision.rule_ids.join(', ')})` : ''
            return (
              <Row
                key={`p-${entry.seq}`}
                time={entry.time}
                title={`Proposed ${ACTION_LABEL[p.action].toLowerCase()} on ${p.device_id}`}
                detail={`${entry.record.proposal_id} ${PROPOSAL_STATUS[entry.record.status] ?? humanize(entry.record.status)}${rules}`}
                hint={`Cites ${p.evidence_ids.join(', ') || 'nothing'}`}
              />
            )
          }
          case 'submission': {
            const s = entry.submission
            const via = entry.origin === 'approval' ? ', after your approval' : entry.origin === 'follow_up' ? ', follow-up check' : ''
            return (
              <Row
                key={`s-${entry.seq}`}
                time={entry.time}
                title={`Gateway: ${DECISION_LABEL[s.decision].toLowerCase()}, ${s.status}`}
                detail={`${ACTION_LABEL[s.action]} on ${s.device_id}${via}`}
                hint={s.reason}
              />
            )
          }
          case 'follow_up':
            return <Row key={`f-${entry.seq}`} time={entry.time} title="Follow-up check" detail={`Re-reading the device after ${entry.executed} executed action${entry.executed === 1 ? '' : 's'}`} />
          case 'error':
            return <Row key={`e-${entry.seq}`} time={entry.time} title="Step failed" detail={entry.message} tone="alert" hint={entry.message} />
          case 'operator':
            return (
              <li key={`o-${i}`} className="flex justify-end py-2">
                <div className="max-w-[85%] rounded-[10px] rounded-br-sm bg-ink px-3 py-2 text-[13px] whitespace-pre-wrap text-white">{entry.message}</div>
              </li>
            )
          case 'agent':
            return (
              <li key={`a-${entry.seq}`} className="py-2">
                <div className="max-w-[92%] rounded-[10px] rounded-bl-sm bg-ground px-3 py-2 text-[13px] whitespace-pre-wrap">{entry.message}</div>
              </li>
            )
        }
      })}
      {liveText && (
        <li className="py-2">
          <div className="max-w-[92%] rounded-[10px] rounded-bl-sm bg-ground px-3 py-2 text-[13px] whitespace-pre-wrap">{liveText}</div>
        </li>
      )}
      <li ref={end} role={busy ? 'status' : undefined} className={`flex items-center gap-2 py-1.5 text-ink-2 ${busy ? '' : 'hidden'}`}>
        <Loader2 aria-hidden className="size-3.5 animate-spin" />
        Agent working...
      </li>
    </ol>
  )
}

export function ReasoningView({ reasoning, liveThinking, liveText, busy }: { reasoning: ReasoningTurn[]; liveThinking: string; liveText: string; busy: boolean }) {
  const end = useStickToBottom<HTMLDivElement>(`${reasoning.length}:${liveThinking.length}:${liveText.length}`)
  if (!reasoning.length && !liveThinking && !liveText) return <Empty>{busy ? 'Waiting for the agent...' : 'The agent’s reasoning streams in here.'}</Empty>
  return (
    <div className="space-y-2 px-3 py-2 text-[12px] whitespace-pre-wrap">
      {reasoning.map((r, i) => (
        <div key={i}>
          {r.thinking && <p className="m-0 text-ink-3 italic">{r.thinking}</p>}
          {r.text && <p className="m-0">{r.text}</p>}
        </div>
      ))}
      {liveThinking && <p className="m-0 text-ink-3 italic">{liveThinking}</p>}
      {liveText && <p className="m-0">{liveText}</p>}
      <div ref={end} />
    </div>
  )
}
