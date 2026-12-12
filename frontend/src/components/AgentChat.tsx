// Operator request. One form that keeps its size: before a session it starts one, after it sends
// follow-ups. authorised_actions come only from the boxes the operator ticks before starting.
import { Loader2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { describeError } from '../services/api'
import { ACTIONS, ACTION_LABEL } from '../lib/format'
import type { ActionName } from '../types/api'
import type { ReactNode } from 'react'
import { Panel, type PanelTab } from './Panel'

interface Props {
  started: boolean
  busy: boolean
  authorised: ActionName[]
  defaultRequest: string
  onStart: (message: string | undefined, actions: ActionName[]) => Promise<void>
  onSend: (message: string) => Promise<void>
  onNew: () => void
  tabs: PanelTab[]
  tab: string
  onTab: (id: string) => void
  /** The conversation: streamed tool calls or reasoning, scrolling above the input. */
  children: ReactNode
}

export function AgentChat({ started, busy, authorised, defaultRequest, onStart, onSend, onNew, tabs, tab, onTab, children }: Props) {
  const [text, setText] = useState('')
  const [ticked, setTicked] = useState<ActionName[]>([])
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const actions = started ? authorised : ticked

  const toggle = (a: ActionName) => setTicked((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (started && !text.trim()) return
    setPending(true)
    setError(null)
    try {
      if (started) await onSend(text.trim())
      else await onStart(text.trim() || undefined, ticked)
      setText('')
    } catch (err) {
      setError(err)
    } finally {
      setPending(false)
    }
  }

  const newInvestigation = () => {
    setTicked([])
    setText('')
    onNew()
  }

  return (
    <Panel
      fill
      tabs={tabs}
      tab={tab}
      onTab={onTab}
      action={
        started ? (
          <button type="button" onClick={newInvestigation} disabled={busy} className="text-[14px] font-semibold text-ink-2 underline hover:text-ink disabled:opacity-50">
            New investigation
          </button>
        ) : null
      }
      footer={
      <form onSubmit={submit} className="-mx-3 -my-2 border-t border-hairline bg-panel p-4 text-ink">
        
        {!started && (
          <div className="mb-4">
            <div className="mb-2 text-xs font-semibold text-ink-3">
              Quick investigations
            </div>

            <div className="flex flex-wrap gap-2">
              {[
                ['Sensor anomaly', 'Investigate conflicting sensor readings.'],
                ['Equipment fault', 'Investigate possible equipment failure.'],
                ['Cyber threat', 'Investigate suspicious network and configuration activity.'],
                ['Prompt injection', 'Inspect external records for suspicious instructions.']
              ].map(([label, prompt]) => (
                <button
                  key={label}
                  type="button"
                  disabled={pending || busy}
                  onClick={() => setText(prompt)}
                  className="rounded-lg border border-hairline bg-panel px-3 py-2 text-xs hover:bg-ground"
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        )}

        <label htmlFor="agent-input" className="sr-only">
          {started ? 'Ask the agent a follow-up' : 'What should the agent look into?'}
        </label>
        <div className="flex gap-2">
          <input
            id="agent-input"
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={started ? 'Ask a follow-up' : `${defaultRequest} (optional)`}
            className="min-w-0 flex-1 rounded-control border border-hairline bg-panel px-2.5 py-2 text-[15px] text-ink placeholder:text-ink-3 focus:outline-2 focus:outline-ink"
          />
          <button
            type="submit"
            disabled={pending || (started && (busy || !text.trim()))}
            className="flex shrink-0 items-center gap-2 rounded-control bg-ink px-3.5 text-[15px] font-semibold text-white hover:bg-[#33332f] disabled:opacity-50"
          >
            {pending && <Loader2 aria-hidden className="size-3.5 animate-spin" />}
            {started ? 'Send' : 'Run investigation'}
          </button>
        </div>
        <fieldset className="m-0 mt-2.5 border-0 p-0" disabled={started}>
          <legend className="mb-1 p-0 text-[14px] text-ink-2">{started ? 'Authorised for this investigation' : 'Authorised actions'}</legend>
          <div className="flex flex-wrap gap-x-4 gap-y-3 text-[14px]">
            {ACTIONS.map((a) => (
              <label key={a} className={`flex items-center gap-1.5 ${started && !actions.includes(a) ? 'text-ink-3' : ''}`}>
                <input
                  type="checkbox"
                  data-testid={`action-checkbox-${a}`}
                  checked={actions.includes(a)}
                  onChange={() => toggle(a)}
                  className="size-3.5 accent-ink"
                />
                {ACTION_LABEL[a]}
              </label>
            ))}
          </div>
        </fieldset>
        {error ? (
          <p role="alert" className="mt-2 mb-0 truncate text-[14px] text-alert-text">
            {describeError(error)}
          </p>
        ) : null}
      </form>
      }
    >
      {children}
    </Panel>
  )
}
