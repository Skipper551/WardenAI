import { useState } from 'react'
import {
  CartesianGrid, Line, LineChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis
} from 'recharts'
import { Maximize2, Minimize2 } from 'lucide-react'
import { DIVERGENCE_LIMIT_C } from '../lib/derive'
import { formatValue, metricLabel } from '../lib/format'
import type { Device, Telemetry } from '../types/api'
import { Empty } from './StateViews'

interface Point {
  t: number
  controller?: number
  independent?: number
}

export function TelemetryChart({
  device, telemetry, metric, height = 260
}: {
  device: Device
  telemetry: Telemetry[]
  metric?: string
  height?: number | string
}) {
  const [range, setRange] = useState(0)
  const [showController, setShowController] = useState(true)
  const [showIndependent, setShowIndependent] = useState(true)
  const [expanded, setExpanded] = useState(false)
  const [selectedMetric, setSelectedMetric] = useState('')

  const own = telemetry.filter(t => t.device_id === device.id)
  const metrics = [...new Set(own.map(t => t.metric))]

  const chosen =
    metric ??
    (metrics.includes(selectedMetric) ? selectedMetric : undefined) ??
    own.find(t => t.source_id.endsWith('-independent'))?.metric ??
    own[0]?.metric ??
    Object.keys(device.telemetry)[0]

  const rows = own.filter(t => t.metric === chosen)

  if (!chosen || !rows.length) {
    return <Empty>No recorded readings.</Empty>
  }

  const unit = rows[0].unit
  const byTime = new Map<number, Point>()

  for (const r of rows) {
    const t = Date.parse(r.timestamp)
    const p = byTime.get(t) ?? { t }

    if (r.source_id === `${device.id}-controller`) {
      p.controller = r.value
    } else if (r.source_id === `${device.id}-independent`) {
      p.independent = r.value
    }

    byTime.set(t, p)
  }

  const points = [...byTime.values()].sort((a, b) => a.t - b.t)
  const lastT = points[points.length - 1].t

  const data = points
    .filter(p => range === 0 || p.t >= lastT - range * 1000)
    .map(p => ({
      ...p,
      x: (p.t - lastT) / 1000
    }))

  const latestCtl = [...points].reverse()
    .find(p => p.controller !== undefined)?.controller

  const latestInd = [...points].reverse()
    .find(p => p.independent !== undefined)?.independent

  const gap = latestCtl !== undefined && latestInd !== undefined
    ? latestInd - latestCtl
    : null

  const diverged = gap !== null &&
    unit === 'C' &&
    Math.abs(gap) > DIVERGENCE_LIMIT_C

  const independentHistory = data.filter(
    p => p.independent !== undefined
  )

  const history = independentHistory.length >= 2
    ? independentHistory.map(p => p.independent!)
    : data.filter(p => p.controller !== undefined)
        .map(p => p.controller!)

  const change = history.length >= 2
    ? history[history.length - 1] - history[0]
    : null

  const trend = change === null
    ? 'Insufficient data'
    : change > 0
      ? 'Rising'
      : change < 0
        ? 'Falling'
        : 'Stable'

  return (
    <div className="space-y-4 p-4">

      <div className="flex flex-wrap items-center justify-between gap-3">
        {metrics.length > 1 && !metric ? (
          <select
            value={chosen}
            onChange={e => setSelectedMetric(e.target.value)}
            className="rounded-lg border border-hairline bg-white px-3 py-2 text-sm"
          >
            {metrics.map(m => (
              <option key={m} value={m}>
                {metricLabel(m)}
              </option>
            ))}
          </select>
        ) : (
          <span className="text-sm font-semibold">
            {metricLabel(chosen)}
          </span>
        )}

        <button
          aria-label={expanded ? 'Reduce chart' : 'Expand chart'}
          onClick={() => setExpanded(!expanded)}
          className="rounded-lg border border-hairline px-3 py-1"
        >
          {expanded
            ? <Minimize2 size={16} />
            : <Maximize2 size={16} />}
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <button
          aria-pressed={showController}
          onClick={() => setShowController(
            !showController || !showIndependent
          )}
          className={`rounded-xl border p-3 text-left ${
            showController
              ? 'border-[#141414] bg-[#141414] text-white'
              : 'border-hairline bg-ground text-ink'
          }`}
        >
          <div className="text-xs opacity-70">Controller</div>
          <div className="mt-1 text-2xl font-bold">
            {latestCtl !== undefined
              ? formatValue(latestCtl, unit)
              : '—'}
          </div>
        </button>

        {latestInd !== undefined && (
          <button
            aria-pressed={showIndependent}
            onClick={() => setShowIndependent(
              !showIndependent || !showController
            )}
            className={`rounded-xl border p-3 text-left ${
              showIndependent
                ? 'border-[#141414] bg-[#141414] text-white'
                : 'border-hairline bg-ground text-ink'
            }`}
          >
            <div className="text-xs opacity-70">
              Independent sensor
            </div>
            <div className="mt-1 text-2xl font-bold">
              {formatValue(latestInd, unit)}
            </div>
          </button>
        )}
      </div>

      <div className="grid grid-cols-2 gap-3 rounded-xl bg-ground p-3">
        <div>
          <div className="text-xs text-ink-3">Sensor difference</div>
          <div className={`text-lg font-bold ${
            diverged ? 'text-alert-text' : 'text-ink'
          }`}>
            {gap !== null
              ? formatValue(Math.abs(gap), unit)
              : '—'}
          </div>
        </div>

        <div>
          <div className="text-xs text-ink-3">Recorded trend</div>
          <div className="text-lg font-bold">
            {trend}
          </div>
          {change !== null && (
            <div className="text-xs text-ink-3">
              {change > 0 ? '+' : ''}
              {formatValue(change, unit)}
            </div>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs text-ink-3">Time range</span>

        <div className="flex gap-1 rounded-lg bg-ground p-1">
          {[30, 60, 300, 0].map(r => (
            <button
              key={r}
              aria-pressed={range === r}
              onClick={() => setRange(r)}
              className={`rounded-md px-3 py-1 text-xs ${
                range === r
                  ? 'bg-[#141414] text-white'
                  : 'text-ink-2'
              }`}
            >
              {r === 0 ? 'All' : r === 300 ? '5m' : `${r}s`}
            </button>
          ))}
        </div>
      </div>

      <div
        className={!expanded && typeof height === 'string'
          ? height : ''}
        style={{
          height: expanded ? 440 :
            typeof height === 'number' ? height : undefined
        }}
      >
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={data}
            margin={{ top: 10, right: 12, bottom: 4, left: 0 }}
          >
            <CartesianGrid
              stroke="#303030"
              strokeDasharray="3 5"
              vertical={false}
            />

            <XAxis
              dataKey="x"
              type="number"
              domain={['dataMin', 0]}
              tickFormatter={v => v === 0 ? 'Latest' : `${v}s`}
              tick={{ fontSize: 12, fill: '#747474' }}
              axisLine={false}
              tickLine={false}
            />

            <YAxis
              tickFormatter={v => formatValue(v, unit)}
              tick={{ fontSize: 12, fill: '#747474' }}
              domain={['auto', 'auto']}
              axisLine={false}
              tickLine={false}
              width={65}
            />

            <Tooltip
              formatter={(v, name) => [
                formatValue(Number(v), unit),
                name === 'controller'
                  ? 'Controller'
                  : 'Independent sensor'
              ]}
              labelFormatter={v =>
                new Date(lastT + Number(v) * 1000)
                  .toLocaleTimeString()
              }
              contentStyle={{
                background: '#242424',
                border: '1px solid #363636',
                borderRadius: 12,
                fontSize: 14
              }}
            />

            <Line
              dataKey="controller"
              stroke="#b8b8b8"
              strokeWidth={3}
              hide={!showController}
              dot={{ r: 3 }}
              activeDot={{ r: 6 }}
              isAnimationActive={false}
            />

            {latestInd !== undefined && (
              <Line
                dataKey="independent"
                stroke={diverged ? '#c58b60' : '#39ff88'}
                strokeWidth={2.5}
                strokeDasharray="7 4"
                hide={!showIndependent}
                dot={{ r: 3 }}
                activeDot={{ r: 6 }}
                isAnimationActive={false}
              />
            )}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="flex flex-wrap gap-4 text-xs text-ink-3">
        <span>━ Controller</span>
        {latestInd !== undefined && (
          <span style={{
            color: diverged ? '#bf4519' : '#39ff88'
          }}>
            ┄ Independent sensor
          </span>
        )}
      </div>

      <div className="flex justify-between gap-3 border-t border-hairline pt-3 text-xs text-ink-3">
        <span>{data.length} recorded timestamps</span>
        <span>
          Latest: {new Date(lastT).toLocaleTimeString()}
        </span>
      </div>
    </div>
  )
}
