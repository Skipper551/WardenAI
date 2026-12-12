export type LampState = 'ok' | 'attention' | 'off'

const COLOR: Record<LampState, string> = { ok: 'bg-ok-live', attention: 'bg-alert', off: 'bg-ink-3' }

/** Round status lamp. Always paired with visible text by its caller; the lamp alone is decorative. */
export function StatusLamp({ state, className = '' }: { state: LampState; className?: string }) {
  return <span aria-hidden className={`inline-block size-2 shrink-0 rounded-full ${COLOR[state]} ${className}`} />
}
