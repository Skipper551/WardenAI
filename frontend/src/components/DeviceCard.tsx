import { attention, primaryReading } from '../lib/derive'
import { SYSTEM_LABEL } from '../lib/format'
import type { Device, Telemetry } from '../types/api'
import { StatusLamp } from './StatusLamp'

/** One device row. Status is always in words next to the lamp. `dark` sits in the number rail. */
export function DeviceCard({ device, telemetry, onSelect, selected, variant = 'dark' }: {
  device: Device
  telemetry: Telemetry[]
  onSelect?: () => void
  selected?: boolean
  variant?: 'dark' | 'light'
}) {
  const { needsAttention, reasons } = attention(device, telemetry)
  const dark = variant === 'dark'
  const tone = needsAttention ? (dark ? 'text-[#F08A4B]' : 'text-alert-text') : dark ? 'text-white' : 'text-ink'
  const muted = needsAttention ? '' : dark ? 'text-header-muted' : 'text-ink-3'
  return (
    <li
      data-testid={`device-tile-${device.id}`}
      data-status={needsAttention ? 'attention' : 'normal'}
      title={reasons.join('. ') || `${device.name}: ${device.status}`}
      className={`border-b last:border-b-0 ${dark ? 'border-[#2E2D2A]' : 'border-[#F0EDE6]'}`}
    >
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={`flex w-full cursor-pointer items-center justify-between gap-3 border-0 text-left text-[13px] ${tone} ${
          dark ? `bg-transparent px-0 py-2 ${selected ? 'underline decoration-alert underline-offset-4' : ''}` : `px-3 py-1.5 ${selected ? 'bg-ground' : 'bg-transparent hover:bg-[#FAF9F6]'}`
        }`}
      >
        <span className="flex min-w-0 items-center gap-2">
          <StatusLamp state={needsAttention ? 'attention' : 'ok'} />
          <span className={`truncate ${selected && !dark ? 'font-semibold' : ''}`}>{SYSTEM_LABEL[device.type]}</span>
          <span className={`text-[11px] ${muted}`}>{needsAttention ? 'Needs attention' : 'Normal'}</span>
        </span>
        <span className="shrink-0 font-mono">{primaryReading(device, telemetry)}</span>
      </button>
    </li>
  )
}
