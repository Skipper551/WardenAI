// Device security state before and after the action, from the audit record and configuration history.
// Always the same four rows, so the panel keeps its size from start to finish.
import { clock, humanize } from '../lib/format'
import type { AuditEntry, ConfigurationChange, Device, DeviceSecurity } from '../types/api'
import { Panel } from './Panel'

interface Props {
  device: Device | undefined
  audit: AuditEntry[]
  security: DeviceSecurity[]
  config: ConfigurationChange[]
  pendingAction: boolean
}

const text = (v: unknown) => (v === null || v === undefined ? 'Not recorded' : typeof v === 'boolean' ? (v ? 'Yes' : 'No') : humanize(String(v)))

export function BeforeAfter({ device, audit, security, config, pendingAction }: Props) {
  const executed = device
    ? audit
        .filter((a) => a.device_id === device.id && a.decision === 'ALLOW' && a.outcome && a.action === 'restrict_remote_access')
        .sort((a, b) => b.timestamp.localeCompare(a.timestamp))[0]
    : undefined
  const lastConfig = device
    ? config.filter((c) => c.device_id === device.id && c.field === 'remote_management').sort((a, b) => b.timestamp.localeCompare(a.timestamp))
    : []
  const executorChange = executed ? lastConfig.find((c) => c.source === 'synthetic_executor') : undefined
  const later = pendingAction ? 'Pending' : '-'

  let heads: [string, string]
  let rows: { field: string; before: string; after: string }[]
  if (executed) {
    heads = ['Before', 'After']
    rows = [
      { field: 'Remote access', before: text(executorChange?.previous), after: text(executed.outcome?.remote_management ?? executorChange?.current) },
      { field: 'Status', before: text(executed.before?.status), after: text(executed.after?.status) },
      { field: 'Version', before: String(executed.before?.version ?? 'Not recorded'), after: String(executed.after?.version ?? 'Not recorded') },
      { field: 'Runs locally', before: '-', after: text(executed.outcome?.local_operation_preserved) },
    ]
  } else {
    heads = ['Now', pendingAction ? 'After approval' : 'After']
    const nowRemote = device ? (security.find((s) => s.device_id === device.id)?.remote_management ?? lastConfig[0]?.current) : undefined
    rows = [
      { field: 'Remote access', before: device ? text(nowRemote) : '-', after: later },
      { field: 'Status', before: device ? text(device.status) : '-', after: later },
      { field: 'Version', before: device ? String(device.version) : '-', after: later },
      { field: 'Runs locally', before: '-', after: later },
    ]
  }


  const changed = executed
    ? rows.filter(r =>
        r.before !== r.after &&
        r.before !== '-' &&
        r.before !== 'Not recorded' &&
        r.after !== 'Not recorded'
      )
    : []

  return (
    <Panel title="Action impact">
      <div className="space-y-3 p-4">

        {!executed ? (
          <div className="rounded-xl border border-hairline bg-ground p-4">
            <div className="font-semibold">
              {pendingAction
                ? 'Awaiting approval'
                : 'No containment change recorded'}
            </div>
          </div>
        ) : (
          <>
            {changed.length === 0 && (
              <p className="text-sm text-ink-3">
                No comparable changes recorded.
              </p>
            )}

            {changed.map(r => (
              <div key={r.field}
                className="rounded-xl border border-hairline bg-ground p-4">

                <div className="mb-3 text-xs text-ink-3">
                  {r.field}
                </div>

                <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">

                  <div>
                    <div className="text-xs text-ink-3">Before</div>
                    <div className="mt-1 break-words font-semibold">
                      {r.before}
                    </div>
                  </div>

                  <span className="text-xl text-ink-3">→</span>

                  <div>
                    <div className="text-xs text-ink-3">After</div>
                    <div className="mt-1 break-words font-semibold">
                      {r.after}
                    </div>
                  </div>

                </div>
              </div>
            ))}

            {executed.outcome?.local_operation_preserved === true && (
              <div className="rounded-xl border border-[#28543b] bg-[#142b20] p-3 text-[#39ff88]">
                ✓ Local operation preserved
              </div>
            )}
          </>
        )}

        <details className="rounded-xl border border-hairline">
          <summary className="cursor-pointer px-4 py-3 text-sm font-medium">
            View device state
          </summary>

          <div className="border-t border-hairline p-3">
            <table data-testid="before-after-table"
              className="w-full text-sm">

              <thead>
                <tr className="text-ink-3">
                  <th className="text-left">Property</th>
                  <th className="text-left">{heads[0]}</th>
                  <th className="text-left">{heads[1]}</th>
                </tr>
              </thead>

              <tbody>
                {rows.map(r => (
                  <tr key={r.field} className="border-t border-hairline">
                    <td>{r.field}</td>
                    <td>{r.before}</td>
                    <td>{r.after}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            {executed && (
              <p className="mt-3 text-xs text-ink-3">
                Audit {executed.id.slice(0, 8)} ·
                {clock(executed.timestamp, false)}
              </p>
            )}
          </div>
        </details>

      </div>
    </Panel>
  )
}
