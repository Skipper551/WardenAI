import type { Assessment, Classification } from '../types/agent'
import type { ActionName, Decision, DeviceType } from '../types/api'

export const SYSTEM_ORDER: DeviceType[] = ['ventilation', 'lighting', 'cooling', 'security_door', 'elevator', 'wifi']

export const SYSTEM_LABEL: Record<DeviceType, string> = {
  ventilation: 'Ventilation',
  lighting: 'Lighting',
  cooling: 'Cooling',
  security_door: 'Security doors',
  elevator: 'Elevators',
  wifi: 'Wi-Fi',
}

export const ACTIONS: ActionName[] = [
  'create_incident',
  'restrict_remote_access',
  'request_maintenance',
  'flag_inventory_for_review',
  'publish_report',
]

export const ACTION_LABEL: Record<ActionName, string> = {
  create_incident: 'Create incident',
  restrict_remote_access: 'Restrict remote access',
  request_maintenance: 'Request maintenance',
  flag_inventory_for_review: 'Flag inventory for review',
  publish_report: 'Publish report',
}

export const DECISION_LABEL: Record<Decision, string> = {
  ALLOW: 'Allowed',
  BLOCK: 'Blocked',
  REPLAN: 'Replan',
  REQUIRE_APPROVAL: 'Approval required',
}

export const CAUSE_LABEL: Record<Classification, string> = {
  cyber_incident: 'Cyber incident',
  equipment_fault: 'Equipment fault',
  sensor_fault: 'Sensor fault',
  maintenance: 'Maintenance',
  unknown: 'Unknown',
}

export const ASSESSMENT_LABEL: Record<Assessment, string> = {
  best_explanation: 'Best explanation',
  plausible: 'Plausible',
  unlikely: 'Unlikely',
  ruled_out: 'Ruled out',
}

export const TOOL_LABEL: Record<string, string> = {
  get_device_status: 'Checked device status',
  get_sensor_history: 'Checked sensor history',
  get_network_events: 'Checked network events',
  get_maintenance_schedule: 'Checked maintenance schedule',
  get_configuration_history: 'Checked configuration history',
  get_policy: 'Checked policy',
  get_dependencies: 'Checked dependencies',
  assess_impact: 'Assessed impact',
  propose_action: 'Proposed an action',
  generate_report: 'Wrote the incident report',
  report_outcome: 'Reported the outcome',
}

export const humanize = (value: string) => {
  const s = value.replace(/[_-]+/g, ' ').trim()
  return s.charAt(0).toUpperCase() + s.slice(1)
}

const pad = (n: number) => String(n).padStart(2, '0')

export function clock(input: string | number | Date | null | undefined, seconds = true): string {
  if (input === null || input === undefined) return '--:--'
  const d = typeof input === 'number' ? new Date(input * 1000) : new Date(input)
  if (Number.isNaN(d.getTime())) return '--:--'
  return `${pad(d.getHours())}:${pad(d.getMinutes())}${seconds ? `:${pad(d.getSeconds())}` : ''}`
}

export const shortId = (id: string) => id.slice(0, 8)

const UNIT: Record<string, string> = { C: '°C', '%': '%', W: ' W', index: '' }

export function formatValue(value: number, unit?: string): string {
  const v = unit === 'C' || !Number.isInteger(value) ? value.toFixed(1) : String(value)
  return `${v}${unit !== undefined ? (UNIT[unit] ?? ` ${unit}`) : ''}`
}

/** Label for a metric key such as temperature_c or airflow_pct. */
export function metricLabel(metric: string): string {
  return humanize(metric.replace(/_(c|pct|w)$/, ''))
}

export function unitFromMetric(metric: string): string {
  if (metric.endsWith('_c')) return 'C'
  if (metric.endsWith('_pct')) return '%'
  if (metric.endsWith('_w')) return 'W'
  return 'index'
}

/** A short plain-text summary of a tool result for the investigation log. */
export function summarizeResult(content: unknown): string {
  if (content === null || content === undefined) return 'No result.'
  if (typeof content !== 'object') return String(content).slice(0, 160)
  const obj = content as Record<string, unknown>
  if (typeof obj.error === 'string') return `Error: ${obj.error}`
  if (typeof obj.status === 'string' && Object.keys(obj).length <= 4) {
    const extra = typeof obj.reason === 'string' ? ` ${obj.reason}` : typeof obj.note === 'string' ? ` ${obj.note}` : ''
    return `${humanize(obj.status)}.${extra}`.slice(0, 220)
  }
  const parts: string[] = []
  for (const [key, value] of Object.entries(obj)) {
    if (Array.isArray(value)) {
      const ids = value
        .map((v) => (v && typeof v === 'object' && 'id' in v ? String((v as { id: unknown }).id) : null))
        .filter(Boolean)
        .slice(0, 3)
      parts.push(`${value.length} ${humanize(key).toLowerCase()}${ids.length ? ` (${ids.join(', ')})` : ''}`)
    } else if (key === 'metrics' && value && typeof value === 'object') {
      parts.push(`metrics: ${Object.keys(value).join(', ')}`)
    }
  }
  return parts.length ? parts.join('; ') + '.' : JSON.stringify(content).slice(0, 160)
}

export function compactJson(value: unknown): string {
  try {
    const s = JSON.stringify(value)
    return s.length > 140 ? `${s.slice(0, 137)}...` : s
  } catch {
    return ''
  }
}

/** Verdict of the follow-up check after an approved action ran. */
export const VERDICT: Record<string, string> = {
  resolved: 'Resolved',
  not_resolved: 'Not resolved',
  cannot_tell: 'Cannot tell',
}
