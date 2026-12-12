import type { ReactNode } from 'react'

export interface PanelTab {
  id: string
  label: string
  /** Shows a small marker when the tab has something new or important. */
  flag?: boolean
}

interface PanelProps {
  title?: ReactNode
  action?: ReactNode
  footer?: ReactNode
  children: ReactNode
  tone?: 'default' | 'alert'
  /** Take the remaining height of a flex column; the body scrolls inside, so content never pushes the layout. */
  fill?: boolean
  tabs?: PanelTab[]
  tab?: string
  onTab?: (id: string) => void
  className?: string
  bodyClassName?: string
}

/** White card with a hairline border, a title or tab row, and an optional footer note. */
export function Panel({ title, action, footer, children, tone = 'default', fill, tabs, tab, onTab, className = '', bodyClassName = '' }: PanelProps) {
  return (
    <section
      className={`flex min-w-0 flex-col overflow-hidden rounded-panel border bg-panel ${
        tone === 'alert' ? 'border-alert-outline' : 'border-hairline'
      } ${fill ? 'min-h-0 lg:flex-1' : 'shrink-0'} ${className}`}
    >
      <div className="flex h-10 shrink-0 items-center justify-between gap-3 border-b border-divider px-3">
        {tabs ? (
          <div role="tablist" className="-mb-px flex h-full min-w-0 items-stretch gap-3.5 overflow-x-auto">
            {tabs.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={tab === t.id}
                onClick={() => onTab?.(t.id)}
                className={`flex items-center gap-1.5 border-b-2 text-[16px] font-semibold whitespace-nowrap ${
                  tab === t.id ? 'border-ink text-ink' : 'border-transparent text-ink-3 hover:text-ink'
                }`}
              >
                {t.label}
                {t.flag && <span aria-label="new" className="size-1.5 rounded-full bg-alert" />}
              </button>
            ))}
          </div>
        ) : (
          <h2 className="m-0 truncate text-[16px] font-semibold">{title}</h2>
        )}
        {action}
      </div>
      <div data-scroll={fill || undefined} className={`${fill ? 'relative min-h-0 flex-1 overflow-y-auto max-lg:max-h-[440px]' : ''} ${bodyClassName}`}>{children}</div>
      {footer && <div className="shrink-0 border-t border-divider px-3 py-2 text-[14px] text-ink-2">{footer}</div>}
    </section>
  )
}
