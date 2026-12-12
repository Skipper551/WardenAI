// VITE_USE_MOCKS fixtures. Every file in src/fixtures was captured from the backend's own endpoints
// (agent dev server, conflicting_telemetry scenario). The agent session was recorded from the real
// workflow, planner, stand-in gateway and executor with scripted Claude responses, so the event
// shapes are the backend's; the agent's wording is sample text, not a real investigation.
import type { AgentEvent, StartSessionResponse } from '../types/agent'
import type {
  AuditEntry,
  ConfigurationChange,
  Dependencies,
  Device,
  DeviceSecurity,
  Health,
  Incident,
  MaintenanceRecord,
  MetricRecord,
  NetworkEvent,
  Policy,
  Report,
  Telemetry,
} from '../types/api'
import sessionEvents from '../fixtures/agentSession.json'
import auditJson from '../fixtures/audit.json'
import configJson from '../fixtures/configuration-history.json'
import dependenciesJson from '../fixtures/dependencies.json'
import deviceSecurityJson from '../fixtures/device-security.json'
import devicesJson from '../fixtures/devices.json'
import healthJson from '../fixtures/health.json'
import incidentsJson from '../fixtures/incidents.json'
import maintenanceJson from '../fixtures/maintenance.json'
import metricsJson from '../fixtures/metrics.json'
import networkJson from '../fixtures/network-events.json'
import policiesJson from '../fixtures/policies.json'
import reportsJson from '../fixtures/reports.json'
import telemetryJson from '../fixtures/telemetry.json'

let mockSessions = 0

export const delay = <T>(value: T, ms = 150): Promise<T> => new Promise((r) => setTimeout(() => r(value), ms))

export const health = () => healthJson as unknown as Health
export const devices = () => devicesJson as unknown as Device[]
export const telemetry = (deviceId?: string) =>
  (telemetryJson as unknown as Telemetry[]).filter((t) => !deviceId || t.device_id === deviceId)
export const dependencies = () => dependenciesJson as unknown as Dependencies
export const incidents = () => incidentsJson as unknown as Incident[]
export const audit = () => auditJson as unknown as AuditEntry[]
export const reports = () => reportsJson as unknown as Report[]
export const metrics = () => metricsJson as unknown as MetricRecord[]
export const deviceSecurity = () => deviceSecurityJson as unknown as DeviceSecurity[]
export const networkEvents = () => networkJson as unknown as NetworkEvent[]
export const maintenance = () => maintenanceJson as unknown as MaintenanceRecord[]
export const configurationHistory = () => configJson as unknown as ConfigurationChange[]
export const policies = () => policiesJson as unknown as Policy[]
export const byDevice = <T extends { device_id: string }>(items: T[], deviceId?: string) =>
  items.filter((i) => !deviceId || i.device_id === deviceId)

// --- recorded agent session -----------------------------------------------------------------

const events = sessionEvents as unknown as AgentEvent[]
/** Index of the first event of the approval step: the recording is split there. */
const approvalStart = events.findIndex((e) => e.type === 'step_started' && e.step === 'approval')
let released = approvalStart < 0 ? events.length : approvalStart
const listeners = new Set<() => void>()

export function startSession(): Promise<StartSessionResponse> {
  released = approvalStart < 0 ? events.length : approvalStart
  listeners.forEach((l) => l())
  const id = `mock-session-${++mockSessions}`
  return delay({ session_id: id, events_url: `/api/agent/sessions/${id}/events`, status_url: `/api/agent/sessions/${id}` })
}

export function sendMessage(): Promise<{ session_id: string; accepted: boolean }> {
  return delay({ session_id: `mock-session-${mockSessions}`, accepted: true })
}

export function approve(proposalId: string): Promise<{ session_id: string; accepted: boolean }> {
  const pending = events
    .slice(0, released)
    .some((e) => e.type === 'submission' && e.submission.status === 'pending' && e.submission.proposal_id === proposalId)
  if (!pending) return Promise.reject(new Error('No matching pending proposal in this session (409)'))
  released = events.length
  listeners.forEach((l) => l())
  return delay({ session_id: `mock-session-${mockSessions}`, accepted: true })
}

/** Replays the recording with short gaps, then waits for more to be released (by an approval). */
export async function* replay(after: number, signal: AbortSignal): AsyncGenerator<AgentEvent> {
  let i = events.findIndex((e) => e.seq > after)
  if (i < 0) i = events.length
  while (!signal.aborted) {
    if (i < released) {
      const e = events[i++]
      await new Promise((r) => setTimeout(r, e.type.endsWith('_delta') ? 15 : 220))
      if (signal.aborted) return
      yield { ...e, time: Date.now() / 1000 }
    } else {
      await new Promise<void>((resolve) => {
        const wake = () => {
          listeners.delete(wake)
          resolve()
        }
        listeners.add(wake)
        signal.addEventListener('abort', wake, { once: true })
      })
    }
  }
}
