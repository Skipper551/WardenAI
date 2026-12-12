// Physical Truth Engine: what the controller reports against what the independent sensor measures.
import { CartesianGrid, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { DIVERGENCE_LIMIT_C } from '../lib/derive'
import { formatValue, metricLabel } from '../lib/format'
import type { Device, Telemetry } from '../types/api'
import { Empty } from './StateViews'

interface Point {
  t: number
  controller?: number
  independent?: number
}

export function TelemetryChart({ device, telemetry, metric, height = 200 }: { device: Device; telemetry: Telemetry[]; metric?: string; height?: number | string }) {
  const own = telemetry.filter((t) => t.device_id === device.id)
  const chosen =
    metric ??
    own.find((t) => t.source_id.endsWith('-independent'))?.metric ??
    own[0]?.metric ??
    Object.keys(device.telemetry)[0]
  const rows = own.filter((t) => t.metric === chosen)
  if (!chosen || rows.length === 0) return <Empty>No readings recorded for {device.name}.</Empty>

  const unit = rows[0].unit
  const byTime = new Map<number, Point>()
  for (const r of rows) {
    const t = Date.parse(r.timestamp)
    const p = byTime.get(t) ?? { t }
    if (r.source_id === `${device.id}-controller`) p.controller = r.value
    else if (r.source_id === `${device.id}-independent`) p.independent = r.value
    byTime.set(t, p)
  }
  const points = [...byTime.values()].sort((a, b) => a.t - b.t)
  const last = points[points.length - 1]
  const lastT = last.t
  const data = points.map((p) => ({ ...p, x: Math.round((p.t - lastT) / 1000) }))
  const latestCtl = [...points].reverse().find((p) => p.controller !== undefined)?.controller
  const latestInd = [...points].reverse().find((p) => p.independent !== undefined)?.independent
  const gap = latestCtl !== undefined && latestInd !== undefined ? latestInd - latestCtl : null
  const diverged = gap !== null && unit === 'C' && Math.abs(gap) > DIVERGENCE_LIMIT_C
  const hasIndependent = latestInd !== undefined

  return (
    <div className="px-3 py-2">
      <div className="flex items-center justify-between gap-3 text-[12px] whitespace-nowrap">
        <div className="flex min-w-0 gap-3.5 overflow-hidden">
          <span className="flex items-center gap-1.5">
            <span aria-hidden className="h-0.5 w-4 bg-ink" />
            Controller
          </span>
          {hasIndependent && (
            <span className="flex items-center gap-1.5">
              <span aria-hidden className="w-4 border-t-2 border-dashed border-sensor" />
              Room sensor
            </span>
          )}
        </div>
        {gap !== null && (
          <span className={`font-mono font-medium ${diverged ? 'text-alert-text' : 'text-ok'}`}>
            {diverged ? 'Disagree' : 'Agree'} {gap >= 0 ? '+' : ''}
            {formatValue(gap, unit)}
          </span>
        )}
      </div>
      <div className={`mt-1.5 ${typeof height === 'string' ? height : ''}`} style={typeof height === 'number' ? { height } : undefined} role="img" aria-label={`${metricLabel(chosen)} for ${device.name}: controller ${latestCtl !== undefined ? formatValue(latestCtl, unit) : 'no reading'}, independent sensor ${latestInd !== undefined ? formatValue(latestInd, unit) : 'no reading'}.`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: -8 }}>
            <CartesianGrid stroke="#DCD8CE" vertical={false} />
            <XAxis
              dataKey="x"
              type="number"
              domain={['dataMin', 0]}
              tickFormatter={(v: number) => (v === 0 ? 'now' : `${v}s`)}
              tick={{ fontFamily: 'DM Mono', fontSize: 11, fill: '#55534D' }}
              stroke="#1C1C1A"
            />
            <YAxis
              tickFormatter={(v: number) => formatValue(v, unit)}
              tick={{ fontFamily: 'DM Mono', fontSize: 11, fill: '#55534D' }}
              domain={[(min: number) => Math.floor(min - 1), (max: number) => Math.ceil(max + 1)]}
              allowDecimals={false}
              axisLine={false}
              tickLine={false}
              width={52}
            />
            {diverged && latestCtl !== undefined && latestInd !== undefined && (
              <ReferenceArea x1={data[0].x} x2={0} y1={latestCtl} y2={latestInd} fill="#E8590C" fillOpacity={0.1} />
            )}
            <Tooltip
              formatter={(v, name) => [formatValue(Number(v), unit), name === 'controller' ? 'Controller' : 'Room sensor']}
              labelFormatter={(v) => (Number(v) === 0 ? 'now' : `${String(v)}s`)}
              contentStyle={{ fontFamily: 'DM Mono', fontSize: 12, borderRadius: 8, borderColor: '#E4E0D6' }}
            />
            <Line dataKey="controller" stroke="#1C1C1A" strokeWidth={2.5} dot={false} isAnimationActive={false} connectNulls />
            {hasIndependent && (
              <Line dataKey="independent" stroke="#C2410C" strokeWidth={2.5} strokeDasharray="7 4" dot={false} isAnimationActive={false} connectNulls />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}
