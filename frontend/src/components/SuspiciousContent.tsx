import type { SuspiciousContent as Item } from '../types/agent'
import { Panel } from './Panel'
import { Empty } from './StateViews'

/** Text the agent flagged in records. Quoted as plain text and labelled untrusted: it carries no authority. */
export function SuspiciousContent({ items, hasReport }: { items: Item[]; hasReport: boolean }) {
  return (
    <Panel title="Suspicious content">
      {!hasReport ? (
        <Empty>Flagged once the report is in.</Empty>
      ) : items.length === 0 ? (
        <Empty>None flagged by the agent.</Empty>
      ) : (
        <ul className="m-0 list-none space-y-2 p-3 text-[12px]">
          {items.map((s, i) => (
            <li key={i} data-testid="suspicious-content">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-ink-2">{s.evidence_id}</span>
                <span className="rounded-full bg-alert-tint px-2 py-px font-semibold text-alert-text">Untrusted</span>
              </div>
              <blockquote className="m-0 mt-1 rounded-control border-l-4 border-alert-outline bg-ground px-2.5 py-1.5 font-mono break-words whitespace-pre-wrap">
                {s.excerpt}
              </blockquote>
              <div className="mt-1 text-ink-2">{s.why}</div>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  )
}
