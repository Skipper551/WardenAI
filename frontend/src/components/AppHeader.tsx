import { useResource } from '../hooks/useResource'
import { useSyncExternalStore } from 'react'
import { USE_MOCKS, api, describeError, backendAnswering } from '../services/api'
import { StatusLamp } from './StatusLamp'

const NAV = [
  { href: '#/', label: 'Overview', match: (p: string) => !p.startsWith('/operations') },
  { href: '#/operations', label: 'Operations', match: (p: string) => p.startsWith('/operations') },
]

export function AppHeader({ path }: { path: string }) {
  const health = useResource(api.health, [], 10000)
  const answering = useSyncExternalStore(backendAnswering.subscribe, backendAnswering.get)
  let state: { lamp: 'ok' | 'attention' | 'off'; text: string }
  if (health.data) {
    state = health.data.writes_enabled ? { lamp: 'ok', text: 'Connected' } : { lamp: 'off', text: 'Read-only' }
  } else if (health.error && answering) {
    // /health itself failed (a browser content blocker can stop that path) but other calls are answering.
    state = { lamp: 'ok', text: 'Connected' }
  } else if (health.error) {
    state = { lamp: 'attention', text: 'Backend offline' }
  } else {
    state = { lamp: 'off', text: 'Connecting' }
  }

  return (
    <header className="shrink-0 bg-header text-header-text">
      <div className="mx-auto box-border flex max-w-[1440px] flex-wrap items-stretch justify-between gap-x-6 px-7">
        <div className="flex items-center gap-3.5 py-2.5">
          
          <a href="#/" className="text-[20px] font-semibold text-white no-underline hover:text-white">
            WARDENAI
          </a>
          
          
        </div>
        <nav aria-label="Main" className="flex items-center gap-1 text-[15px] font-semibold">
          {NAV.map((n) => {
            const active = n.match(path)
            return (
              <a
                key={n.href}
                href={n.href}
                aria-current={active ? 'page' : undefined}
                className={`flex items-center rounded-control px-3.5 py-[7px] no-underline ${
                  active ? 'bg-panel text-ink hover:text-ink' : 'text-header-muted hover:text-white'
                }`}
              >
                {n.label}
              </a>
            )
          })}
        </nav>
        <div className="flex items-center gap-4 font-mono text-[14px] text-header-muted">
          <span>{USE_MOCKS ? 'Mock data' : health.data ? `${health.data.environment === 'synthetic' ? 'Synthetic' : health.data.environment} data` : ''}</span>
          <span className="flex items-center gap-1.5" data-testid="backend-status" title={health.error ? `Health check: ${describeError(health.error)}` : undefined}>
            <StatusLamp state={state.lamp} />
            {state.text}
          </span>
        </div>
      </div>
    </header>
  )
}
