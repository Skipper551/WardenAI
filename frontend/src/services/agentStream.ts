// Server-sent events from GET /api/agent/sessions/{id}/events, read with fetch() and a stream
// parser rather than EventSource, so the Authorization header is added by the proxy and the token
// never appears in a URL. Replays from the start (or ?after=N), then stays live; reconnects from
// the last seq it saw if the connection drops.
import type { AgentEvent } from '../types/agent'
import { ApiError, USE_MOCKS } from './api'
import { replay } from './mock'

export interface StreamHandlers {
  onEvent: (event: AgentEvent) => void
  onError: (error: unknown) => void
  onOpen?: () => void
}

/** Splits an SSE byte stream into the data payloads of complete events. */
export async function* parseSse(body: ReadableStream<Uint8Array>): AsyncGenerator<{ id?: string; data: string }> {
  const reader = (body as ReadableStream<BufferSource>).pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) return
      buffer += value.replace(/\r\n?/g, '\n')
      let end: number
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        const block = buffer.slice(0, end)
        buffer = buffer.slice(end + 2)
        let id: string | undefined
        const data: string[] = []
        for (const line of block.split('\n')) {
          if (!line || line.startsWith(':')) continue
          const colon = line.indexOf(':')
          const field = colon < 0 ? line : line.slice(0, colon)
          const raw = colon < 0 ? '' : line.slice(colon + 1)
          const val = raw.startsWith(' ') ? raw.slice(1) : raw
          if (field === 'data') data.push(val)
          else if (field === 'id') id = val
        }
        if (data.length) yield { id, data: data.join('\n') }
      }
    }
  } finally {
    reader.releaseLock()
  }
}

/** Follows a session's events until `stop()` is called. */
export function followSession(sessionId: string, handlers: StreamHandlers): () => void {
  const controller = new AbortController()
  let lastSeq = 0

  const run = async () => {
    if (USE_MOCKS) {
      handlers.onOpen?.()
      for await (const event of replay(lastSeq, controller.signal)) {
        lastSeq = event.seq
        handlers.onEvent(event)
      }
      return
    }
    let failures = 0
    while (!controller.signal.aborted) {
      try {
        const response = await fetch(`/api/agent/sessions/${encodeURIComponent(sessionId)}/events?after=${lastSeq}`, {
          headers: { Accept: 'text/event-stream' },
          signal: controller.signal,
          cache: 'no-store',
        })
        if (!response.ok || !response.body) {
          throw new ApiError(response.status, response.status === 404 ? 'Session no longer on the server' : 'Event stream failed')
        }
        handlers.onOpen?.()
        failures = 0
        for await (const message of parseSse(response.body)) {
          const event = JSON.parse(message.data) as AgentEvent
          if (event.seq <= lastSeq) continue
          lastSeq = event.seq
          handlers.onEvent(event)
        }
      } catch (error) {
        if (controller.signal.aborted) return
        // A missing session or auth failure will not fix itself by retrying.
        if (error instanceof ApiError && [401, 403, 404, 503].includes(error.status)) {
          handlers.onError(error)
          return
        }
        failures += 1
        if (failures >= 3) handlers.onError(error)
      }
      await new Promise((r) => setTimeout(r, Math.min(2000 * failures, 8000) || 1000))
    }
  }
  void run()
  return () => controller.abort()
}
