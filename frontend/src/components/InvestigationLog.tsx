// Streamed tool calls, proposals and gateway submissions, one compact line each, plus the
// agent's streamed reasoning. Both are bodies for a tabbed panel and keep themselves scrolled down.
import { Loader2, CheckCircle2, ChevronDown, Search } from 'lucide-react'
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
    <li className="grid grid-cols-[82px_minmax(0,1fr)] gap-3 border-b border-[#F0EDE6] py-1.5 last:border-b-0" title={hint}>
      <span className="font-mono text-ink-3">{clock(time)}</span>
      <div className="min-w-0">
        <div className={`break-words font-semibold ${tone === 'alert' ? 'text-alert-text' : ''}`}>{title}</div>
        {detail && <div className={`break-words ${tone === 'muted' ? 'text-ink-3' : 'text-ink-2'}`}>{detail}</div>}
      </div>
    </li>
  )
}


function groupActivity(log: LogEntry[]) {
  const groups: LogEntry[][] = []

  for (const entry of log) {
    if (entry.kind === 'tool' && entry.tool.name === 'propose_action') {
      continue
    }

    const last = groups[groups.length - 1]

    if (
      entry.kind === 'tool' &&
      !entry.tool.result?.is_error &&
      last?.every(e => e.kind === 'tool' && !e.tool.result?.is_error)
    ) {
      last.push(entry)
    } else {
      groups.push([entry])
    }
  }

  return groups
}

export function InvestigationLog({ log, busy, started, liveText = '' }: { log: LogEntry[]; busy: boolean; started: boolean; liveText?: string }) {
  const end = useStickToBottom<HTMLLIElement>(`${log.length}:${liveText.length}:${busy}:${log.filter((e) => e.kind === 'tool' && e.tool.result).length}`)
  if (log.length === 0 && !busy) return <Empty>{started ? 'Nothing yet.' : 'Start an investigation to explore an anomaly.'}</Empty>
  return (
    <ol className="m-0 list-none px-3 py-1 text-[14px]" aria-live="polite">
      {groupActivity(log).map((group, i) => {
        const entry = group[0]

        if (group.every(e => e.kind === 'tool' && !e.tool.result?.is_error)) {
          const tools = group.flatMap(e => e.kind === 'tool' ? [e.tool] : [])
          const completed = tools.filter(t => t.result).length

          return (
            <li key={`group-${tools[0].id}`} className="my-3">
              <details className="group rounded-xl border border-hairline bg-panel">
                <summary className="flex cursor-pointer list-none items-center gap-3 p-4">
                  <div className="flex size-10 shrink-0 items-center justify-center rounded-full bg-ground">
                    {completed === tools.length
                      ? <CheckCircle2 className="size-5 text-ok" />
                      : <Loader2 className="size-5 animate-spin" />}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="font-semibold text-ink">
                      {completed === tools.length
                        ? 'Evidence collected'
                        : 'Collecting evidence'}
                    </div>
                    <div className="text-sm text-ink-3">
                      {completed} of {tools.length} checks completed
                    </div>
                  </div>

                  <ChevronDown className="size-4 shrink-0 transition-transform group-open:rotate-180" />
                </summary>

                <div className="space-y-3 border-t border-hairline p-4">
                  {tools.map(t => (
                    <div key={t.id} className="flex items-start gap-3">
                      <Search className="mt-1 size-4 shrink-0 text-ink-3" />
                      <div className="min-w-0">
                        <div className="font-medium">
                          {TOOL_LABEL[t.name] ?? humanize(t.name)}
                        </div>
                        <div className="break-words text-sm text-ink-2">
                          {t.result
                            ? summarizeResult(t.result.content)
                            : 'Checking...'}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </details>
            </li>
          )
        }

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
                <div className="max-w-[85%] rounded-[10px] rounded-br-sm bg-ink px-3 py-2 text-[15px] whitespace-pre-wrap text-white">{entry.message}</div>
              </li>
            )
          case 'agent':
            return (
              <li key={`a-${entry.seq}`} className="py-2">
                <div className="max-w-[92%] rounded-[10px] rounded-bl-sm border border-hairline bg-ground px-5 py-4 text-[15px] leading-relaxed whitespace-pre-wrap">{entry.message}</div>
              </li>
            )
        }
      })}
      {liveText && (
        <li className="py-2">
          <div className="max-w-[92%] rounded-[10px] rounded-bl-sm border border-hairline bg-ground px-5 py-4 text-[15px] leading-relaxed whitespace-pre-wrap">{liveText}</div>
        </li>
      )}
      <li ref={end} role={busy ? 'status' : undefined} className={`flex items-center gap-2 py-1.5 text-ink-2 ${busy ? '' : 'hidden'}`}>
        <Loader2 aria-hidden className="size-3.5 animate-spin" />
        Analysing evidence...
      </li>
    </ol>
  )
}

export function ReasoningView({ reasoning, liveThinking, liveText, busy }: { reasoning: ReasoningTurn[]; liveThinking: string; liveText: string; busy: boolean }) {
  const end = useStickToBottom<HTMLDivElement>(`${reasoning.length}:${liveThinking.length}:${liveText.length}`)
  if (!reasoning.length && !liveThinking && !liveText) return <Empty>{busy ? 'Waiting for the agent...' : 'The agent’s reasoning streams in here.'}</Empty>
  return (
    <div className="space-y-2 px-3 py-2 text-[14px] whitespace-pre-wrap">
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
