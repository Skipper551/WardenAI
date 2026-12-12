// Operator request: what to investigate and which actions the agent may propose, then follow-up
// chat in the same session. authorised_actions come only from the boxes the operator ticks.
import { ChevronRight, Loader2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { ReasoningTurn } from '../hooks/useAgentSession'
import { describeError } from '../services/api'
import { ACTIONS, ACTION_LABEL } from '../lib/format'
import type { ActionName } from '../types/api'
import { Panel } from './Panel'

interface Props {
  started: boolean
  busy: boolean
  defaultRequest: string
  onStart: (message: string | undefined, actions: ActionName[]) => Promise<void>
  onSend: (message: string) => Promise<void>
  onNew: () => void
  reasoning: ReasoningTurn[]
  liveThinking: string
  liveText: string
}

const inputCls =
  'w-full box-border rounded-control border border-hairline bg-panel px-2.5 py-[9px] text-[13px] text-ink placeholder:text-ink-3 focus:outline-2 focus:outline-ink'

export function AgentChat({ started, busy, defaultRequest, onStart, onSend, onNew, reasoning, liveThinking, liveText }: Props) {
  const [request, setRequest] = useState('')
  const [actions, setActions] = useState<ActionName[]>([])
  const [followUp, setFollowUp] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const toggle = (a: ActionName) => setActions((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))

  const submitStart = async (e: FormEvent) => {
    e.preventDefault()
    setPending(true)
    setError(null)
    try {
      await onStart(request.trim() || undefined, actions)
    } catch (err) {
      setError(err)
    } finally {
      setPending(false)
    }
  }

  const submitFollowUp = async (e: FormEvent) => {
    e.preventDefault()
    if (!followUp.trim()) return
    setPending(true)
    setError(null)
    try {
      await onSend(followUp.trim())
      setFollowUp('')
    } catch (err) {
      setError(err)
    } finally {
      setPending(false)
    }
  }

  const hasReasoning = reasoning.length > 0 || liveThinking || liveText

  return (
    <Panel
      title="Operator request"
      action={
        started ? (
          <button type="button" onClick={onNew} disabled={busy} className="text-[12px] font-semibold text-ink underline disabled:opacity-50">
            New investigation
          </button>
        ) : null
      }
    >
      <div className="p-3">
        {!started ? (
          <form onSubmit={submitStart}>
            <label htmlFor="agent-request" className="mb-1 block text-[12px] text-ink-2">
              What should the agent look into?
            </label>
            <input
              id="agent-request"
              type="text"
              value={request}
              onChange={(e) => setRequest(e.target.value)}
              placeholder={defaultRequest}
              className={inputCls}
            />
            <p className="mt-1 mb-0 text-[12px] text-ink-3">Leave empty to let the monitor check the current state first.</p>
            <fieldset className="m-0 mt-3 border-0 p-0">
              <legend className="mb-1.5 p-0 text-[12px] text-ink-2">Actions it may propose. Anything unticked is blocked.</legend>
              <div className="grid grid-cols-1 gap-x-3 gap-y-1.5 sm:grid-cols-2">
                {ACTIONS.map((a) => (
                  <label key={a} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      data-testid={`action-checkbox-${a}`}
                      checked={actions.includes(a)}
                      onChange={() => toggle(a)}
                      className="size-4 accent-ink"
                    />
                    {ACTION_LABEL[a]}
                  </label>
                ))}
              </div>
            </fieldset>
            <button
              type="submit"
              disabled={pending}
              className="mt-3 flex w-full items-center justify-center gap-2 rounded-control bg-ink p-[11px] text-[14px] font-semibold text-white hover:bg-[#33332f] disabled:opacity-60"
            >
              {pending && <Loader2 aria-hidden className="size-4 animate-spin" />}
              Run investigation
            </button>
          </form>
        ) : (
          <form onSubmit={submitFollowUp}>
            <p className="mt-0 mb-2 text-[12px] text-ink-2">
              {actions.length
                ? `Authorised: ${actions.map((a) => ACTION_LABEL[a]).join(', ')}.`
                : 'Authorised actions were set when the investigation started.'}{' '}
              <span className="font-semibold text-ink">{busy ? 'Agent working.' : 'Agent idle.'}</span>
            </p>
            <label htmlFor="agent-followup" className="mb-1 block text-[12px] text-ink-2">
              Ask the agent a follow-up
            </label>
            <div className="flex gap-2">
              <input
                id="agent-followup"
                type="text"
                value={followUp}
                onChange={(e) => setFollowUp(e.target.value)}
                placeholder="Why not restrict the network instead?"
                className={inputCls}
              />
              <button
                type="submit"
                disabled={busy || pending || !followUp.trim()}
                className="shrink-0 rounded-control bg-ink px-4 text-[13px] font-semibold text-white disabled:opacity-50"
              >
                Send
              </button>
            </div>
          </form>
        )}
        {error ? (
          <p role="alert" className="mt-2 mb-0 text-[12px] text-alert-text">
            {describeError(error)}
          </p>
        ) : null}
      </div>
      {hasReasoning ? (
        <details className="group border-t border-divider">
          <summary className="flex cursor-pointer list-none items-center gap-1.5 px-3 py-2 text-[12px] font-semibold">
            <ChevronRight aria-hidden className="size-3.5 transition-transform group-open:rotate-90" />
            Agent reasoning, as streamed
          </summary>
          <div className="max-h-72 space-y-2 overflow-y-auto px-3 pb-3 text-[12px] whitespace-pre-wrap">
            {reasoning.map((r, i) => (
              <div key={i}>
                {r.thinking && <p className="m-0 text-ink-3 italic">{r.thinking}</p>}
                {r.text && <p className="m-0">{r.text}</p>}
              </div>
            ))}
            {liveThinking && <p className="m-0 text-ink-3 italic">{liveThinking}</p>}
            {liveText && <p className="m-0">{liveText}</p>}
          </div>
        </details>
      ) : null}
    </Panel>
  )
}
