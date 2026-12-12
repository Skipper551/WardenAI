import { useState } from 'react'
import { useResource } from '../hooks/useResource'
import { api } from '../services/api'
import { attention, primaryReading } from '../lib/derive'

const symbols: Record<string, string> = {
  cooling: '❄',
  ventilation: '≋',
  lighting: '☼',
  security: '▣',
  elevator: '↕',
  network: '⌁',
}

export function FacilityDevices() {
  const devices = useResource(api.devices, [], 4000)
  const telemetry = useResource(() => api.telemetry(), [], 4000)
  const [selected, setSelected] = useState<string | null>(null)

  const list = devices.data ?? []
  const readings = telemetry.data ?? []
  const focus = list.find(d => d.id === selected)

  return (
    <section className="rounded-[20px] border border-hairline bg-white p-6">
      <h2 className="text-2xl font-bold">Connected infrastructure</h2>

      <p className="mb-5 text-sm text-ink-3">
        Select a system to inspect its current state.
      </p>

      {devices.error || telemetry.error ? (
        <p>Infrastructure data unavailable.</p>
      ) : !devices.data || !telemetry.data ? (
        <p>Loading devices...</p>
      ) : (
        <div className="grid grid-cols-2 gap-3 xl:grid-cols-3">
          {list.map(device => {
            const status = attention(device, readings)
            const active = selected === device.id

            return (
              <button
                key={device.id}
                onClick={() => setSelected(device.id)}
                className={`cursor-pointer rounded-2xl border p-5 text-left transition-all hover:-translate-y-0.5 hover:shadow-md ${
                  active
                    ? 'border-[#141414] bg-[#141414] text-white'
                    : 'border-hairline bg-ground'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-3xl">
                    {symbols[device.type] ?? '◇'}
                  </span>
                  <span
                    className="size-2.5 rounded-full"
                    style={{
                      background: status.needsAttention
                        ? '#e86b32'
                        : '#39ff88'
                    }}
                  />
                </div>

                <div className="mt-5 text-sm font-semibold">
                  {device.name}
                </div>

                <div className="mt-2 text-xl font-bold">
                  {primaryReading(device, readings)}
                </div>

                <div className="mt-2 text-xs opacity-70">
                  {status.needsAttention
                    ? 'Needs attention'
                    : 'Normal'}
                </div>
              </button>
            )
          })}
        </div>
      )}

      {focus && (
        <div className="mt-5 rounded-2xl border border-hairline p-5">
          <div className="flex justify-between gap-4">
            <h3 className="text-lg font-bold">{focus.name}</h3>
            <button
              onClick={() => setSelected(null)}
              className="cursor-pointer text-sm"
            >
              Close ×
            </button>
          </div>

          <p className="text-sm">Device ID: {focus.id}</p>
          <p className="text-sm">Status: {focus.status}</p>
          <p className="text-sm">
            Dependencies: {focus.dependencies.join(', ') || 'None'}
          </p>

          <a
            href="#/operations"
            className="mt-4 inline-block rounded-xl bg-[#141414] px-5 py-3 text-sm font-semibold !text-white no-underline"
          >
            Open investigation centre →
          </a>
        </div>
      )}
    </section>
  )
}
