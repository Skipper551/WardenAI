import type { ReactNode } from 'react'

interface PanelProps {
  title: ReactNode
  action?: ReactNode
  footer?: ReactNode
  children: ReactNode
  tone?: 'default' | 'alert'
  className?: string
  bodyClassName?: string
  headingLevel?: 'h2' | 'h3'
}

/** White card with a hairline border, a title row and an optional footer note. */
export function Panel({ title, action, footer, children, tone = 'default', className = '', bodyClassName = '', headingLevel = 'h2' }: PanelProps) {
  const Heading = headingLevel
  return (
    <section
      className={`min-w-0 overflow-hidden rounded-panel border bg-panel ${
        tone === 'alert' ? 'border-alert-outline shadow-[0_1px_2px_rgba(28,28,26,.06)]' : 'border-hairline'
      } ${className}`}
    >
      <div className="flex items-center justify-between gap-3 border-b border-divider px-3 py-2">
        <Heading className="m-0 text-[14px] font-semibold">{title}</Heading>
        {action}
      </div>
      <div className={bodyClassName}>{children}</div>
      {footer && <div className="border-t border-divider px-3 py-2 text-[12px] text-ink-2">{footer}</div>}
    </section>
  )
}
