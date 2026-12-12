import { AlertTriangle, Loader2 } from 'lucide-react'
import type { ReactNode } from 'react'
import { describeError } from '../services/api'

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-2 px-3 py-4 text-[12px] text-ink-2">
      <Loader2 aria-hidden className="size-4 animate-spin" />
      {label}...
    </div>
  )
}

export function ErrorState({ error, label }: { error: unknown; label?: string }) {
  return (
    <div role="alert" className="flex items-start gap-2 px-3 py-4 text-[12px] text-alert-text">
      <AlertTriangle aria-hidden className="mt-px size-4 shrink-0" />
      <span>
        {label ? `${label}: ` : ''}
        {describeError(error)}
      </span>
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="px-3 py-4 text-[12px] text-ink-2">{children}</div>
}

/** Renders loading, error or empty state for a resource, otherwise its children. */
export function ResourceState<T>({
  data,
  error,
  loading,
  empty,
  isEmpty,
  children,
  label,
}: {
  data: T | undefined
  error: unknown
  loading: boolean
  empty?: ReactNode
  isEmpty?: (data: T) => boolean
  label?: string
  children: (data: T) => ReactNode
}) {
  if (data === undefined) {
    if (error) return <ErrorState error={error} label={label} />
    if (loading) return <Loading />
    return <Empty>No data.</Empty>
  }
  return (
    <>
      {error ? <ErrorState error={error} label="Refresh failed, showing the last data" /> : null}
      {isEmpty?.(data) ? <Empty>{empty ?? 'Nothing yet.'}</Empty> : children(data)}
    </>
  )
}
