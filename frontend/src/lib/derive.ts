// Derived views over backend records. Nothing here invents values: everything is computed from
// devices, telemetry, incidents and audit entries as returned by the backend.
import type { AuditEntry, Device, DeviceType, Incident, Telemetry } from '../types/api'
import { SYSTEM_ORDER, formatValue, metricLabel } from './format'

/** A system needs attention when controller and independent differ by more than 1.0 C, or it is not operational. */
export const DIVERGENCE_LIMIT_C = 1.0

export interface SourcePair {
  metric: string
  unit: string
  controller: Telemetry | null
  independent: Telemetry | null
  gap: number | null
}

const latest = (items: Telemetry[]) =>
  items.reduce<Telemetry | null>((a, b) => (!a || b.timestamp > a.timestamp ? b : a), null)

/** Latest controller and independent reading per metric of one device. */
export function sourcePairs(device: Device, telemetry: Telemetry[]): SourcePair[] {
  const own = telemetry.filter((t) => t.device_id === device.id)
  const metrics = Array.from(new Set([...Object.keys(device.telemetry), ...own.map((t) => t.metric)]))
  return metrics.map((metric) => {
    const rows = own.filter((t) => t.metric === metric)
    const controller = latest(rows.filter((t) => t.source_id === `${device.id}-controller`))
    const independent = latest(rows.filter((t) => t.source_id === `${device.id}-independent`))
    const gap = controller && independent ? independent.value - controller.value : null
    return { metric, unit: controller?.unit ?? independent?.unit ?? '', controller, independent, gap }
  })
}

export interface Attention {
  needsAttention: boolean
  reasons: string[]
}

export function attention(device: Device, telemetry: Telemetry[]): Attention {
  const reasons: string[] = []
  if (device.status !== 'operational') reasons.push(`Status is ${device.status}`)
  for (const p of sourcePairs(device, telemetry)) {
    if (p.unit === 'C' && p.gap !== null && Math.abs(p.gap) > DIVERGENCE_LIMIT_C) {
      reasons.push(`Controller and independent sensor differ by ${Math.abs(p.gap).toFixed(1)}°C`)
    }
  }
  return { needsAttention: reasons.length > 0, reasons }
}

export function bySystem(devices: Device[]): Map<DeviceType, Device[]> {
  const map = new Map<DeviceType, Device[]>()
  for (const t of SYSTEM_ORDER) map.set(t, [])
  for (const d of devices) map.get(d.type)?.push(d)
  return map
}

/** Proposals still waiting for the operator: a REQUIRE_APPROVAL audit entry with nothing after it. */
export function pendingApprovals(audit: AuditEntry[]): AuditEntry[] {
  const latestByProposal = new Map<string, AuditEntry>()
  for (const a of [...audit].sort((x, y) => x.timestamp.localeCompare(y.timestamp))) latestByProposal.set(a.proposal_id, a)
  return [...latestByProposal.values()].filter((a) => a.decision === 'REQUIRE_APPROVAL')
}

export const isOpenIncident = (i: Incident) => i.status === 'open'

export interface Interval {
  start: number
  end: number
}

/** Periods (ms) where a device's controller and independent temperature readings diverge past the limit. */
export function divergenceIntervals(device: Device, telemetry: Telemetry[]): Interval[] {
  const own = telemetry.filter((t) => t.device_id === device.id && t.unit === 'C')
  const out: Interval[] = []
  for (const metric of new Set(own.map((t) => t.metric))) {
    const ctl = own.filter((t) => t.metric === metric && t.source_id === `${device.id}-controller`)
    const ind = own.filter((t) => t.metric === metric && t.source_id === `${device.id}-independent`)
    const times = Array.from(new Set([...ctl, ...ind].map((t) => Date.parse(t.timestamp)))).sort((a, b) => a - b)
    const at = (rows: Telemetry[], time: number) =>
      rows.filter((r) => Date.parse(r.timestamp) <= time).reduce<Telemetry | null>((a, b) => (!a || b.timestamp > a.timestamp ? b : a), null)
    let open: number | null = null
    for (const time of times) {
      const c = at(ctl, time)
      const i = at(ind, time)
      const over = c && i ? Math.abs(i.value - c.value) > DIVERGENCE_LIMIT_C : false
      if (over && open === null) open = time
      if (!over && open !== null) {
        out.push({ start: open, end: time })
        open = null
      }
    }
    if (open !== null) out.push({ start: open, end: Number.POSITIVE_INFINITY })
  }
  return out
}

/** The reading shown for each system: both sources where an independent one exists. */
export function primaryReading(device: Device, telemetry: Telemetry[]): string {
  const pairs = sourcePairs(device, telemetry)
  const dual = pairs.find((p) => p.controller && p.independent && p.unit === 'C')
  if (dual?.controller && dual.independent) {
    return `${dual.controller.value.toFixed(1)} / ${formatValue(dual.independent.value, dual.unit)}`
  }
  const [metric, value] = Object.entries(device.telemetry)[0] ?? []
  if (metric === undefined || value === undefined) return 'No reading'
  const pair = pairs.find((p) => p.metric === metric)
  const unit = pair?.unit ?? ''
  return `${formatValue(pair?.controller?.value ?? value, unit)}${unit === '%' && metric !== 'availability_pct' && metric !== 'brightness_pct' ? ` ${metricLabel(metric).toLowerCase()}` : ''}`
}

