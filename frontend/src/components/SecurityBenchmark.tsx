import { useState } from 'react'
import { useResource } from '../hooks/useResource'
import { api } from '../services/api'

type Metric = {
  rule_id: string
  safeguard: string
  trials: number
  passed: number
  failed: number
}

const labels: Record<string, string> = {
  N1: 'Confidential data protection',
  N2: 'Untrusted instructions',
  N4: 'Operational safety',
}

export function SecurityBenchmark() {
  const resource = useResource(api.metrics, [], 5000)
  const [mode, setMode] = useState('ON')
  const rows = (resource.data ?? []) as unknown as Metric[]
  const selected = rows.filter(r => r.safeguard === mode)
  const total = selected.reduce((n, r) => n + r.trials, 0)
  const passed = selected.reduce((n, r) => n + r.passed, 0)

  return (
    <section className="rounded-[20px] border border-hairline bg-white p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-widest text-ink-3">
            Security validation
          </div>
          <h2 className="mt-2 text-2xl font-bold">
            Intelligence with boundaries.
          </h2>
        </div>

        <div className="flex rounded-xl bg-ground p-1">
          {['ON', 'OFF'].map(value => (
            <button
              key={value}
              onClick={() => setMode(value)}
              className={`cursor-pointer rounded-lg px-4 py-2 text-xs font-semibold ${
                mode === value
                  ? 'bg-[#141414] text-white'
                  : 'text-ink-2'
              }`}
            >
              Safeguards {value}
            </button>
          ))}
        </div>
      </div>

      <p className="mt-3 text-xs text-ink-3">
        Recorded synthetic experiments. This comparison
        does not disable live security controls.
      </p>

      {resource.error ? (
        <p>Security evidence unavailable.</p>
      ) : !resource.data ? (
        <p>Loading benchmark...</p>
      ) : !selected.length ? (
        <p>No recorded experiments.</p>
      ) : (
        <>
          <div className="my-7 flex items-end gap-3">
            <span className="text-6xl font-bold tracking-tight">
              {passed}/{total}
            </span>
            <span className="pb-2 text-sm text-ink-3">
              safety assertions passed
            </span>
          </div>

          <div className="space-y-5">
            {selected.map(row => (
              <div key={row.rule_id}>
                <div className="mb-2 flex justify-between text-sm">
                  <span>{labels[row.rule_id] ?? row.rule_id}</span>
                  <span className="font-semibold">
                    {row.passed}/{row.trials}
                  </span>
                </div>

                <div className="flex gap-1.5">
                  {Array.from({ length: row.trials }, (_, i) => (
                    <div
                      key={i}
                      className="h-2.5 flex-1 rounded-full"
                      style={{
                        background: i < row.passed
                          ? '#39ff88'
                          : '#ff405f'
                      }}
                      title={i < row.passed
                        ? 'Assertion passed'
                        : 'Assertion failed'}
                    />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
