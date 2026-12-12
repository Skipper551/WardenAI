// "System health today": one lane per system plus a systems-normal line. There is no history
// endpoint, so the lanes are built only from what the backend records: timestamped telemetry
// (controller vs independent divergence), incident timestamps, audit timestamps and current state.
import { useMemo } from 'react'
import { attention, bySystem, divergenceIntervals, isOpenIncident, type Interval } from '../lib/derive'
import { SYSTEM_LABEL, SYSTEM_ORDER, clock, shortId } from '../lib/format'
import type { AuditEntry, Device, Incident, Telemetry } from '../types/api'

interface Props {
  devices: Device[]
  telemetry: Telemetry[]
  incidents: Incident[]
  audit: AuditEntry[]
  now: number
}

const W = 900
const LEFT = 140
const RIGHT = 880
const LANE_TOP = 141
const LANE_STEP = 34
const MIN_SPAN_MS = 10 * 60 * 1000

function merge(intervals: Interval[]): Interval[] {
  const out: Interval[] = []
  for (const i of [...intervals].sort((a, b) => a.start - b.start)) {
    const last = out[out.length - 1]
    if (last && i.start <= last.end) last.end = Math.max(last.end, i.end)
    else out.push({ ...i })
  }
  return out
}

export function BuildingTwin({ devices, telemetry, incidents, audit, now }: Props) {
  const model = useMemo(() => {
    const systems = bySystem(devices)
    const deviceType = new Map(devices.map((d) => [d.id, d.type]))
    const stamps = [
      ...telemetry.map((t) => Date.parse(t.timestamp)),
      ...incidents.map((i) => Date.parse(i.timestamp)),
      ...audit.map((a) => Date.parse(a.timestamp)),
    ].filter(Number.isFinite)
    const earliest = stamps.length ? Math.min(...stamps) : now - MIN_SPAN_MS
    const start = Math.floor(Math.min(earliest, now - MIN_SPAN_MS) / 60000) * 60000
    const end = now

    const lanes = SYSTEM_ORDER.filter((t) => (systems.get(t)?.length ?? 0) > 0).map((type) => {
      const own = systems.get(type) ?? []
      const segments: Interval[] = []
      for (const d of own) {
        segments.push(...divergenceIntervals(d, telemetry).map((i) => ({ start: i.start, end: Math.min(i.end, end) })))
        // Current non-operational status has no recorded start, so it is shown at "now" only.
        if (d.status !== 'operational') segments.push({ start: end - 1, end })
      }
      for (const inc of incidents) {
        if (deviceType.get(inc.device_id) === type && isOpenIncident(inc)) segments.push({ start: Date.parse(inc.timestamp), end })
      }
      const current = own.some((d) => attention(d, telemetry).needsAttention)
      return { type, segments: merge(segments.filter((s) => Number.isFinite(s.start))), current }
    })

    const cuts = Array.from(new Set([start, end, ...lanes.flatMap((l) => l.segments.flatMap((s) => [s.start, s.end]))]))
      .filter((t) => t >= start && t <= end)
      .sort((a, b) => a - b)
    const normalAt = (t: number) => lanes.length - lanes.filter((l) => l.segments.some((s) => s.start <= t && t < s.end)).length
    const steps = cuts.map((t) => ({ t, n: normalAt(t) }))
    const nowNormal = lanes.filter((l) => !l.current).length
    const markers = incidents
      .map((i) => ({ id: i.id, t: Date.parse(i.timestamp), open: isOpenIncident(i) }))
      .filter((m) => Number.isFinite(m.t) && m.t >= start)
    const decisions = audit.map((a) => ({ id: a.id, t: Date.parse(a.timestamp) })).filter((a) => a.t >= start)
    return { start, end, lanes, steps, nowNormal, markers, decisions }
  }, [devices, telemetry, incidents, audit, now])

  const { start, end, lanes, steps, nowNormal, markers, decisions } = model
  const span = Math.max(end - start, 1)
  const x = (t: number) => LEFT + ((Math.min(Math.max(t, start), end) - start) / span) * (RIGHT - 40 - LEFT)
  const nowX = x(end)
  const total = lanes.length
  const floor = Math.max(total - 2, 0)
  const levels = [total, total - 1, total - 2].filter((n) => n >= 0)
  const yLevel = (n: number) => 50 + (total - Math.max(n, floor)) * 30
  const laneY = (i: number) => LANE_TOP + i * LANE_STEP
  const axisY = laneY(lanes.length) + 4
  const H = axisY + 34

  let path = ''
  steps.forEach((s, i) => {
    const px = x(s.t)
    path += i === 0 ? `M${px},${yLevel(s.n)}` : ` L${px},${yLevel(steps[i - 1].n)} L${px},${yLevel(s.n)}`
  })
  if (steps.length) path += ` L${nowX},${yLevel(steps[steps.length - 1].n)}`

  const ticks = Array.from({ length: 5 }, (_, i) => start + (span * i) / 5)
  const attentionNames = lanes.filter((l) => l.current).map((l) => SYSTEM_LABEL[l.type])
  const description = `${nowNormal} of ${total} systems normal now${
    attentionNames.length ? `; needs attention: ${attentionNames.join(', ')}` : ''
  }. ${markers.length} incident${markers.length === 1 ? '' : 's'} recorded since ${clock(start / 1000, false)}.`

  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" className="box-border block px-1.5 pt-2 pb-1" role="img" aria-label={description}>
      <text x="0" y="24" className="fill-ink font-sans text-[14px] font-bold">Systems normal</text>
      <g className="fill-ink-2 font-mono text-[13px]">
        {levels.map((n) => (
          <text key={n} x="0" y={yLevel(n) + 4}>{n} of {total}</text>
        ))}
      </g>
      <g className="stroke-chart-grid" strokeWidth={1}>
        {levels.map((n) => (
          <line key={n} x1={LEFT} y1={yLevel(n)} x2={RIGHT} y2={yLevel(n)} />
        ))}
      </g>
      {path && (
        <>
          <path d={`${path} L${nowX},${yLevel(floor)} L${LEFT},${yLevel(floor)} Z`} className="fill-ink" fillOpacity={0.08} />
          <path d={path} fill="none" className="stroke-ink" strokeWidth={2.5} />
        </>
      )}
      <g className="font-sans text-[15px] font-semibold">
        {lanes.map((l, i) => (
          <text key={l.type} x="0" y={laneY(i) + 14} className={l.current ? 'fill-alert-text' : 'fill-ink'}>
            {SYSTEM_LABEL[l.type]}
          </text>
        ))}
      </g>
      <g className="fill-lane">
        {lanes.map((l, i) => (
          <rect key={l.type} rx={5} x={LEFT} y={laneY(i)} width={Math.max(nowX - LEFT, 0)} height={18} />
        ))}
      </g>
      <g className="fill-alert">
        {lanes.flatMap((l, i) =>
          l.segments.map((s, j) => (
            <rect key={`${l.type}-${j}`} rx={5} x={x(s.start)} y={laneY(i)} width={Math.max(x(s.end) - x(s.start), 6)} height={18} />
          )),
        )}
      </g>
      <g className="stroke-ink" strokeWidth={1} strokeDasharray="3 3">
        {markers.map((m) => (
          <line key={m.id} x1={x(m.t)} y1={34} x2={x(m.t)} y2={axisY - 5} />
        ))}
      </g>
      <g className="font-mono text-[12px]" textAnchor="middle">
        {markers.map((m) => (
          <text key={m.id} x={x(m.t)} y={28} className={m.open ? 'fill-alert-text font-medium' : 'fill-ink'}>{shortId(m.id)}</text>
        ))}
      </g>
      <g>
        {decisions.map((d) => (
          <line key={d.id} x1={x(d.t)} y1={axisY - 6} x2={x(d.t)} y2={axisY} className="stroke-ink-3" strokeWidth={1} />
        ))}
      </g>
      <line x1={nowX} y1={34} x2={nowX} y2={axisY - 5} className="stroke-alert" strokeWidth={2} />
      <text x={nowX + 6} y={axisY + 5} className="fill-alert-text font-sans text-[14px] font-bold">Now</text>
      <line x1={LEFT} y1={axisY} x2={RIGHT} y2={axisY} className="stroke-ink" strokeWidth={1} />
      <g className="fill-ink-2 font-mono text-[13px]">
        {ticks.map((t) => (
          <text key={t} x={x(t)} y={axisY + 24}>{clock(t / 1000, span < 30 * 60 * 1000)}</text>
        ))}
      </g>
    </svg>
  )
}
