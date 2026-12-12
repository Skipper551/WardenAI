import { attention, primaryReading } from '../lib/derive'
import { SYSTEM_LABEL } from '../lib/format'
import type { Device, Telemetry } from '../types/api'
import { StatusLamp } from './StatusLamp'

/** One device tile in the dark readings rail. Status is always in words next to the lamp. */
export function DeviceCard({ device, telemetry, onSelect, selected }: { device: Device; telemetry: Telemetry[]; onSelect?: () => void; selected?: boolean }) {
  const { needsAttention, reasons } = attention(device, telemetry)
  const body = (
    <>
      <span className="flex min-w-0 items-center gap-2">
        <StatusLamp state={needsAttention ? 'attention' : 'ok'} />
        <span className="truncate">{SYSTEM_LABEL[device.type]}</span>
        <span className={`text-[11px] ${needsAttention ? 'text-[#F08A4B]' : 'text-header-muted'}`}>
          {needsAttention ? 'Needs attention' : 'Normal'}
        </span>
      </span>
      <span className="shrink-0 font-mono">{primaryReading(device, telemetry)}</span>
    </>
  )
  const cls = 'flex items-center justify-between gap-3 py-2'
  return (
    <li
      data-testid={`device-tile-${device.id}`}
      data-status={needsAttention ? 'attention' : 'normal'}
      title={reasons.join('. ') || `${device.name}: ${device.status}`}
      className="border-b border-[#2E2D2A] last:border-b-0"
    >
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={`${cls} w-full cursor-pointer border-0 bg-transparent px-0 text-left text-[13px] ${needsAttention ? 'text-[#F08A4B]' : 'text-white'} ${selected ? 'underline decoration-alert underline-offset-4' : ''}`}
      >
        {body}
      </button>
    </li>
  )
}
