// All backend access. Requests go to the same origin; the Vite dev server proxies /api and /health
// to the backend and adds the operator token there. With VITE_USE_MOCKS=true, recorded fixtures are
// served instead (captured from the backend's own endpoints; see src/fixtures).
import type { StartSessionResponse } from '../types/agent'
import type {
  ActionName,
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
import * as mock from './mock'

export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS === 'true'

export class ApiError extends Error {
  readonly status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** Plain words plus the status code, for every panel's error state. */
export function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 503) return `Agent not connected yet (503)`
    if (error.status === 401) return `Operator token missing or wrong on the dev server (401)`
    if (error.status === 409) return `The agent is busy or the proposal is no longer pending (409)`
    if (error.status === 404) return `Not found (404)`
    if (error.status === 0) return `Backend not reachable`
    return `${error.message} (${error.status})`
  }
  return error instanceof Error ? error.message : 'Something went wrong'
}

/** Whether the latest backend call got an answer, so the header does not hang its status on /health alone. */
// /health is left out: a browser content blocker can stop that one path while everything else works.
let answering = false
const listeners = new Set<() => void>()
const setAnswering = (path: string, ok: boolean) => {
  if (path === '/health' || answering === ok) return
  answering = ok
  listeners.forEach((cb) => cb())
}
export const backendAnswering = {
  subscribe: (cb: () => void) => {
    listeners.add(cb)
    return () => listeners.delete(cb)
  },
  get: () => answering,
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.body ? { 'Content-Type': 'application/json' } : {}) },
    })
  } catch {
    setAnswering(path, false)
    throw new ApiError(0, 'Backend not reachable')
  }
  if (!response.ok) {
    let detail = response.statusText || 'Request failed'
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      /* not JSON */
    }
    throw new ApiError(response.status, detail)
  }
  const body = (await response.json()) as T
  setAnswering(path, true)
  return body
}

const query = (deviceId?: string) => (deviceId ? `?device_id=${encodeURIComponent(deviceId)}` : '')

function read<T>(path: string, fixture: () => T): Promise<T> {
  return USE_MOCKS ? mock.delay(fixture()) : request<T>(path)
}

export const api = {
  health: () => read<Health>('/health', mock.health),
  devices: () => read<Device[]>('/api/devices', mock.devices),
  telemetry: (deviceId?: string) => read<Telemetry[]>(`/api/telemetry${query(deviceId)}`, () => mock.telemetry(deviceId)),
  dependencies: () => read<Dependencies>('/api/dependencies', mock.dependencies),
  incidents: () => read<Incident[]>('/api/incidents', mock.incidents),
  audit: () => read<AuditEntry[]>('/api/audit', mock.audit),
  reports: () => read<Report[]>('/api/reports', mock.reports),
  metrics: () => read<MetricRecord[]>('/api/metrics', mock.metrics),
  deviceSecurity: () => read<DeviceSecurity[]>('/api/device-security', mock.deviceSecurity),
  networkEvents: (deviceId?: string) =>
    read<NetworkEvent[]>(`/api/network-events${query(deviceId)}`, () => mock.byDevice(mock.networkEvents(), deviceId)),
  maintenance: (deviceId?: string) =>
    read<MaintenanceRecord[]>(`/api/maintenance${query(deviceId)}`, () => mock.byDevice(mock.maintenance(), deviceId)),
  configurationHistory: (deviceId?: string) =>
    read<ConfigurationChange[]>(`/api/configuration-history${query(deviceId)}`, () =>
      mock.byDevice(mock.configurationHistory(), deviceId),
    ),
  policies: (deviceId?: string) =>
    read<Policy[]>(`/api/policies${query(deviceId)}`, () => mock.byDevice(mock.policies(), deviceId)),

  // Agent sessions (backend/agent/api.py). The token is added by the dev server proxy.
  startSession: (body: { message?: string; authorised_actions: ActionName[] }) =>
    USE_MOCKS
      ? mock.startSession()
      : request<StartSessionResponse>('/api/agent/sessions', { method: 'POST', body: JSON.stringify(body) }),
  sendMessage: (sessionId: string, message: string) =>
    USE_MOCKS
      ? mock.sendMessage()
      : request<{ session_id: string; accepted: boolean }>(`/api/agent/sessions/${encodeURIComponent(sessionId)}/messages`, {
          method: 'POST',
          body: JSON.stringify({ message }),
        }),
  approve: (sessionId: string, proposalId: string) =>
    USE_MOCKS
      ? mock.approve(proposalId)
      : request<{ session_id: string; accepted: boolean }>(`/api/agent/sessions/${encodeURIComponent(sessionId)}/approvals`, {
          method: 'POST',
          body: JSON.stringify({ proposal_id: proposalId }),
        }),
}
