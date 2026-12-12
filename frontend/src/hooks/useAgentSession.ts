// One agent session, folded from its event stream. Drives the whole Incident detail screen.
import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { api } from '../services/api'
import { followSession } from '../services/agentStream'
import type {
  AgentEvent,
  IncidentReport,
  MetricsSummary,
  OutcomeReport,
  ProposalRecord,
  Step,
  Submission,
  TriageDecision,
} from '../types/agent'
import type { ActionName } from '../types/api'

export interface ToolEntry {
  id: string
  name: string
  input: Record<string, unknown>
  startedAt: number
  result?: { is_error: boolean; latency_ms: number; content: unknown; time: number }
}

export type LogEntry =
  | { kind: 'tool'; seq: number; tool: ToolEntry }
  | { kind: 'proposal'; seq: number; time: number; record: ProposalRecord }
  | { kind: 'submission'; seq: number; time: number; origin: string; submission: Submission }
  | { kind: 'follow_up'; seq: number; time: number; executed: number }
  | { kind: 'error'; seq: number; time: number; message: string }
  | { kind: 'operator'; seq: number; time: number; message: string }
  | { kind: 'agent'; seq: number; time: number; message: string }

export interface ReasoningTurn {
  thinking: string
  text: string
}

export interface SessionState {
  events: number
  busy: boolean
  step: Step | null
  started: boolean
  triage: TriageDecision | null
  log: LogEntry[]
  tools: Record<string, ToolEntry>
  reasoning: ReasoningTurn[]
  liveThinking: string
  liveText: string
  proposals: ProposalRecord[]
  submissions: Submission[]
  submissionTimes: Record<string, number>
  report: IncidentReport | null
  outcome: OutcomeReport | null
  escalation: { reason: string; verdict: string | null } | null
  followUps: number
  metrics: MetricsSummary | null
  lastError: string | null
  doneStatus: string | null
}

const initial: SessionState = {
  events: 0,
  busy: false,
  step: null,
  started: false,
  triage: null,
  log: [],
  tools: {},
  reasoning: [],
  liveThinking: '',
  liveText: '',
  proposals: [],
  submissions: [],
  submissionTimes: {},
  report: null,
  outcome: null,
  escalation: null,
  followUps: 0,
  metrics: null,
  lastError: null,
  doneStatus: null,
}

type Action = { type: 'event'; event: AgentEvent } | { type: 'reset' } | { type: 'operator'; message: string }

function upsertSubmission(list: Submission[], s: Submission): Submission[] {
  const i = list.findIndex((x) => x.proposal_id === s.proposal_id)
  if (i < 0) return [...list, s]
  const next = list.slice()
  next[i] = s
  return next
}

function reduce(state: SessionState, action: Action): SessionState {
  if (action.type === 'reset') return initial
  if (action.type === 'operator') {
    return {
      ...state,
      log: [...state.log, { kind: 'operator', seq: -1, time: Date.now() / 1000, message: action.message }],
    }
  }
  const e = action.event
  const s: SessionState = { ...state, events: Math.max(state.events, e.seq), started: true }
  switch (e.type) {
    case 'step_started':
      return { ...s, busy: true, step: e.step, lastError: null }
    case 'step_finished': {
      const next = { ...s, busy: false, step: e.step }
      for (const p of e.pending_approvals) next.submissions = upsertSubmission(next.submissions, p)
      if (e.error) {
        next.lastError = e.error
        next.log = [...next.log, { kind: 'error', seq: e.seq, time: e.time, message: e.error }]
      }
      return next
    }
    case 'triage':
      return { ...s, triage: e.triage }
    case 'thinking_delta':
      return { ...s, liveThinking: s.liveThinking + e.text }
    case 'text_delta':
      return { ...s, liveText: s.liveText + e.text }
    case 'thinking': {
      const last = s.reasoning[s.reasoning.length - 1]
      const reasoning =
        last && !last.text ? [...s.reasoning.slice(0, -1), { ...last, thinking: last.thinking + e.text }] : [...s.reasoning, { thinking: e.text, text: '' }]
      return { ...s, reasoning, liveThinking: '' }
    }
    case 'text': {
      const last = s.reasoning[s.reasoning.length - 1]
      const reasoning = last && !last.text ? [...s.reasoning.slice(0, -1), { ...last, text: e.text }] : [...s.reasoning, { thinking: '', text: e.text }]
      const log: LogEntry[] = e.text.trim() ? [...s.log, { kind: 'agent', seq: e.seq, time: e.time, message: e.text.trim() }] : s.log
      return { ...s, reasoning, log, liveText: '' }
    }
    case 'tool_call': {
      const tool: ToolEntry = { id: e.id, name: e.name, input: e.input, startedAt: e.time }
      return { ...s, tools: { ...s.tools, [e.id]: tool }, log: [...s.log, { kind: 'tool', seq: e.seq, tool }] }
    }
    case 'tool_result': {
      const prev = s.tools[e.id] ?? { id: e.id, name: e.name, input: {}, startedAt: e.time }
      const tool = { ...prev, result: { is_error: e.is_error, latency_ms: e.latency_ms, content: e.content, time: e.time } }
      return {
        ...s,
        tools: { ...s.tools, [e.id]: tool },
        log: s.log.map((l) => (l.kind === 'tool' && l.tool.id === e.id ? { ...l, tool } : l)),
      }
    }
    case 'proposal':
      return {
        ...s,
        proposals: [...s.proposals.filter((p) => p.proposal_id !== e.record.proposal_id), e.record],
        log: [...s.log, { kind: 'proposal', seq: e.seq, time: e.time, record: e.record }],
      }
    case 'submission':
      return {
        ...s,
        submissions: upsertSubmission(s.submissions, e.submission),
        submissionTimes: { [e.submission.proposal_id]: e.time, ...s.submissionTimes },
        log: [...s.log, { kind: 'submission', seq: e.seq, time: e.time, origin: e.origin, submission: e.submission }],
      }
    case 'report':
      return { ...s, report: e.report }
    case 'follow_up':
      return {
        ...s,
        followUps: s.followUps + 1,
        log: [
          ...s.log,
          { kind: 'follow_up', seq: e.seq, time: e.time, executed: e.executions.filter((x) => x.status === 'executed').length },
        ],
      }
    case 'outcome':
      return { ...s, outcome: e.outcome }
    case 'escalation':
      return { ...s, escalation: { reason: e.reason, verdict: e.verdict } }
    case 'done':
      return { ...s, metrics: e.metrics, doneStatus: e.status, lastError: e.error ?? s.lastError }
    default:
      return s
  }
}

const storageKey = (scope: string) => `wardenai:session:${scope}`

// sessionStorage can be missing or throw (sandboxed frames, private modes); the session then just isn't remembered.
const store = {
  get: (key: string) => {
    try {
      return sessionStorage.getItem(key)
    } catch {
      return null
    }
  },
  set: (key: string, value: string) => {
    try {
      sessionStorage.setItem(key, value)
    } catch {
      /* not remembered */
    }
  },
  remove: (key: string) => {
    try {
      sessionStorage.removeItem(key)
    } catch {
      /* nothing to remove */
    }
  },
}

/** `scope` keys the session in sessionStorage, so a reload replays the same session. */
export function useAgentSession(scope: string) {
  const [state, dispatch] = useReducer(reduce, initial)
  const [sessionId, setSessionId] = useState<string | null>(() => store.get(storageKey(scope)))
  const [streamError, setStreamError] = useState<unknown>(null)
  // What the operator ticked when this session started, kept so the form still shows it after a reload.
  const [authorised, setAuthorised] = useState<ActionName[]>(() => {
    try {
      return JSON.parse(store.get(`${storageKey(scope)}:actions`) ?? '[]') as ActionName[]
    } catch {
      return []
    }
  })
  const stopRef = useRef<(() => void) | null>(null)
  const firstMessage = useRef<string | null>(null)

  useEffect(() => {
    if (!sessionId) return
    if (firstMessage.current) dispatch({ type: 'operator', message: firstMessage.current })
    firstMessage.current = null
    const stop = followSession(sessionId, {
      onEvent: (event) => dispatch({ type: 'event', event }),
      onError: (error) => setStreamError(error),
      onOpen: () => setStreamError(null),
    })
    stopRef.current = stop
    return stop
  }, [sessionId])

  const start = useCallback(
    async (message: string | undefined, authorisedActions: ActionName[]) => {
      const res = await api.startSession({ message, authorised_actions: authorisedActions })
      store.set(storageKey(scope), res.session_id)
      store.set(`${storageKey(scope)}:actions`, JSON.stringify(authorisedActions))
      setAuthorised(authorisedActions)
      stopRef.current?.()
      dispatch({ type: 'reset' })
      setStreamError(null)
      firstMessage.current = message ?? null
      setSessionId(res.session_id)
    },
    [scope],
  )

  const send = useCallback(
    async (message: string) => {
      if (!sessionId) return
      await api.sendMessage(sessionId, message)
      dispatch({ type: 'operator', message })
    },
    [sessionId],
  )

  const approve = useCallback(
    async (proposalId: string) => {
      if (!sessionId) return
      await api.approve(sessionId, proposalId)
    },
    [sessionId],
  )

  const clear = useCallback(() => {
    stopRef.current?.()
    store.remove(storageKey(scope))
    store.remove(`${storageKey(scope)}:actions`)
    setAuthorised([])
    setSessionId(null)
    setStreamError(null)
    dispatch({ type: 'reset' })
  }, [scope])

  return { state, sessionId, streamError, authorised, start, send, approve, clear }
}
