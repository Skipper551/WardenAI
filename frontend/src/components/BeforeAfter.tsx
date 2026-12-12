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

  return (
    <Panel
      title={`Before / after${device ? `: ${device.id}` : ''}`}
      action={<span className="font-mono text-[11px] text-ink-3">{executed ? `audit ${executed.id.slice(0, 8)}, ${clock(executed.timestamp, false)}` : 'no action yet'}</span>}
    >
      <table data-testid="before-after-table" className="w-full table-fixed border-separate border-spacing-0 text-[12px]">
        <thead>
          <tr className="text-ink-2">
            <th scope="col" className="w-[30%] px-3 pt-1.5 pb-1 text-left font-normal"><span className="sr-only">Field</span></th>
            <th scope="col" className="px-2.5 pt-1.5 pb-1 text-left font-normal">{heads[0]}</th>
            <th scope="col" className="px-2.5 pt-1.5 pb-1 text-left font-normal">{heads[1]}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.field}>
              <th scope="row" className="border-t border-[#F0EDE6] px-3 py-1.5 text-left font-normal">{r.field}</th>
              <td className="truncate border-t border-[#F0EDE6] px-2.5 py-1.5 font-mono">{r.before}</td>
              <td className={`truncate border-t border-[#F0EDE6] px-2.5 py-1.5 font-mono ${executed ? 'font-medium text-ink' : 'text-ink-3'}`}>{r.after}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  )
}
