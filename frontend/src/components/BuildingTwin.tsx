// "System health today": one lane per system. There is no history endpoint, so lanes are built only
// from what the backend records: timestamped telemetry (controller vs independent divergence),
// open incidents and current state. Fixed height whatever the width, so it never pushes the page.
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
  const { start, end, lanes, markers } = useMemo(() => {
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
    const markers = incidents
      .map((i) => ({ id: i.id, t: Date.parse(i.timestamp), open: isOpenIncident(i) }))
      .filter((m) => Number.isFinite(m.t) && m.t >= start)
    return { start, end, lanes, markers }
  }, [devices, telemetry, incidents, audit, now])

  const span = Math.max(end - start, 1)
  const frac = (t: number) => ((Math.min(Math.max(t, start), end) - start) / span) * 100
  const ticks = Array.from({ length: 4 }, (_, i) => start + (span * i) / 4)
  const attentionNames = lanes.filter((l) => l.current).map((l) => SYSTEM_LABEL[l.type])
  const description = `${lanes.length - attentionNames.length} of ${lanes.length} systems normal now${
    attentionNames.length ? `; needs attention: ${attentionNames.join(', ')}` : ''
  }. ${markers.length} incident${markers.length === 1 ? '' : 's'} since ${clock(start / 1000, false)}.`

  return (
    <div role="img" aria-label={description} className="flex gap-3 px-3 pt-1.5 pb-2 text-[14px]">
      <div className="w-[104px] shrink-0 pt-4">
        {lanes.map((l) => (
          <div key={l.type} className={`flex h-[26px] items-center truncate font-semibold ${l.current ? 'text-alert-text' : ''}`}>
            {SYSTEM_LABEL[l.type]}
          </div>
        ))}
      </div>
      <div className="relative min-w-0 flex-1">
        <div className="relative h-4 font-mono text-[13px]">
          {markers.map((m) => (
            <span key={m.id} className={`absolute -translate-x-1/2 ${m.open ? 'font-medium text-alert-text' : 'text-ink-3'}`} style={{ left: `${frac(m.t)}%` }}>
              {shortId(m.id)}
            </span>
          ))}
        </div>
        {lanes.map((l) => (
          <div key={l.type} className="flex h-[26px] items-center">
            <div className="relative h-2.5 w-full rounded-full bg-lane">
              {l.segments.map((s, j) => (
                <div
                  key={j}
                  className="absolute inset-y-0 min-w-1.5 rounded-full bg-alert"
                  style={{ left: `${frac(s.start)}%`, width: `${frac(s.end) - frac(s.start)}%` }}
                />
              ))}
            </div>
          </div>
        ))}
        <div aria-hidden className="pointer-events-none absolute inset-x-0 top-4" style={{ height: lanes.length * 26 }}>
          {markers.map((m) => (
            <div key={m.id} className="absolute inset-y-0 border-l border-dashed border-ink" style={{ left: `${frac(m.t)}%` }} />
          ))}
        </div>
        <div className="relative mt-1 h-5 border-t border-ink font-mono text-[13px] text-ink-2">
          {ticks.map((t, i) => (
            <span key={t} className={`absolute top-1 ${i === 0 ? '' : '-translate-x-1/2'}`} style={{ left: `${frac(t)}%` }}>
              {clock(t / 1000, span < 30 * 60 * 1000)}
            </span>
          ))}
          <span className="absolute top-1 right-0 font-sans font-semibold text-alert-text">Now</span>
        </div>
      </div>
    </div>
  )
}
