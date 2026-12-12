import type { ReactNode } from 'react'

export interface RailStat {
  label: string
  value: ReactNode
  suffix?: ReactNode
  highlight?: boolean
}

/** Dark side rail of headline numbers. */
export function NumberRail({ title, lead, pairs, triple, tripleTitle, children }: {
  title: string
  lead?: RailStat
  pairs?: RailStat[]
  triple?: RailStat[]
  tripleTitle?: string
  children?: ReactNode
}) {
  return (
    <aside aria-label="Current numbers" className="max-w-full min-w-0 overflow-hidden rounded-panel border border-hairline bg-header text-header-text">
      <div className="border-b border-header-divider px-3.5 py-2.5 text-[15px] font-semibold">{title}</div>
      {lead && (
        <div className="border-b border-header-divider p-3.5">
          <div className="text-[14px] text-header-muted">{lead.label}</div>
          <div className="font-mono text-[44px] leading-[1.1]">
            {lead.value}
            {lead.suffix && <span className="text-[22px] text-header-muted">{lead.suffix}</span>}
          </div>
        </div>
      )}
      {pairs && (
        <div className="grid grid-cols-2 border-b border-header-divider">
          {pairs.map((p, i) => (
            <div key={p.label} className={`px-3.5 py-3 ${i === 0 ? 'border-r border-header-divider' : ''}`}>
              <div className="text-[14px] text-header-muted">{p.label}</div>
              <div className={`font-mono text-[26px] ${p.highlight ? 'text-[#F08A4B]' : ''}`}>{p.value}</div>
            </div>
          ))}
        </div>
      )}
      {triple && (
        <div className="border-b border-header-divider px-3.5 py-3">
          {tripleTitle && <div className="mb-1.5 text-[14px] text-header-muted">{tripleTitle}</div>}
          <div className="grid grid-cols-3 gap-2">
            {triple.map((t) => (
              <div key={t.label}>
                <div className={`font-mono text-[22px] ${t.highlight ? 'text-[#F08A4B]' : ''}`}>{t.value}</div>
                <div className="text-[14px] text-header-muted">{t.label}</div>
              </div>
            ))}
          </div>
        </div>
      )}
      {children}
    </aside>
  )
}
