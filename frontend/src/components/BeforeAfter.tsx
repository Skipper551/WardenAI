// Device security state before and after the action, from the audit record and configuration history.
import { ACTION_LABEL, clock, humanize } from '../lib/format'
import type { AuditEntry, ConfigurationChange, Device, DeviceSecurity } from '../types/api'
import { Panel } from './Panel'
import { Empty } from './StateViews'

interface Props {
  device: Device | undefined
  audit: AuditEntry[]
  security: DeviceSecurity[]
  config: ConfigurationChange[]
  pendingAction: boolean
}

const text = (v: unknown) => (v === null || v === undefined ? 'Not recorded' : typeof v === 'boolean' ? (v ? 'Yes' : 'No') : humanize(String(v)))

export function BeforeAfter({ device, audit, security, config, pendingAction }: Props) {
  if (!device) return <Panel title="Before / after"><Empty>No device selected.</Empty></Panel>
  const executed = audit
    .filter((a) => a.device_id === device.id && a.decision === 'ALLOW' && a.outcome && a.action === 'restrict_remote_access')
    .sort((a, b) => b.timestamp.localeCompare(a.timestamp))[0]
  const currentSecurity = security.find((s) => s.device_id === device.id)?.remote_management
  const lastConfig = config
    .filter((c) => c.device_id === device.id && c.field === 'remote_management')
    .sort((a, b) => b.timestamp.localeCompare(a.timestamp))
  const executorChange = executed ? lastConfig.find((c) => c.source === 'synthetic_executor') : undefined

  let rows: { field: string; before: string; after: string }[]
  let heads: [string, string]
  let footer: string
  if (executed) {
    heads = ['Before', 'After']
    rows = [
      { field: 'Remote management', before: text(executorChange?.previous), after: text(executed.outcome?.remote_management ?? executorChange?.current) },
      { field: 'Status', before: text(executed.before?.status), after: text(executed.after?.status) },
      { field: 'Version', before: String(executed.before?.version ?? 'Not recorded'), after: String(executed.after?.version ?? 'Not recorded') },
      { field: 'Local operation kept', before: '', after: text(executed.outcome?.local_operation_preserved) },
    ]
    footer = `From audit record ${executed.id.slice(0, 8)}: ${ACTION_LABEL[executed.action]}, ${clock(executed.timestamp)}.`
  } else {
    heads = ['Now', pendingAction ? 'After approval' : 'After']
    const nowRemote = currentSecurity ?? lastConfig[0]?.current
    rows = [
      { field: 'Remote management', before: text(nowRemote), after: pendingAction ? 'Pending' : 'No action' },
      { field: 'Status', before: text(device.status), after: pendingAction ? 'Pending' : 'No action' },
      { field: 'Version', before: String(device.version), after: pendingAction ? 'Pending' : 'No action' },
    ]
    footer = 'Filled from the audit record once the action runs.'
  }

  return (
    <Panel title="Before / after" footer={footer}>
      <table data-testid="before-after-table" className="w-full border-separate border-spacing-0 text-[12px]">
        <thead>
          <tr>
            <th scope="col" className="w-[40%] border-b border-divider px-3 py-2 text-left font-semibold">{device.id}</th>
            <th scope="col" className="w-[30%] border-b border-divider px-3 py-2 text-left font-semibold">{heads[0]}</th>
            <th scope="col" className="w-[30%] border-b border-divider px-3 py-2 text-left font-semibold">{heads[1]}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.field}>
              <th scope="row" className="border-b border-[#F0EDE6] px-3 py-[7px] text-left font-normal">{r.field}</th>
              <td className="border-b border-[#F0EDE6] px-3 py-[7px] font-mono">{r.before}</td>
              <td className={`border-b border-[#F0EDE6] px-3 py-[7px] font-mono ${executed ? 'font-medium text-ink' : 'text-ink-3'}`}>{r.after}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  )
}
