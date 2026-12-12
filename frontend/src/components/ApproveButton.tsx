import { Loader2 } from 'lucide-react'

/** Approve and reject pair for one pending proposal. Approval only ever follows this click. */
export function ApproveButton({ onApprove, onReject, busy, disabled }: {
  onApprove: () => void
  onReject: () => void
  busy?: boolean
  disabled?: boolean
}) {
  return (
    <div className="grid grid-cols-2 gap-2 p-3">
      <button
        type="button"
        data-testid="approve-button"
        onClick={onApprove}
        disabled={disabled || busy}
        className="flex items-center justify-center gap-2 rounded-control bg-ink p-[13px] text-[16px] font-semibold text-white hover:bg-[#33332f] disabled:cursor-not-allowed disabled:opacity-50"
      >
        {busy && <Loader2 aria-hidden className="size-4 animate-spin" />}
        Approve this action
      </button>
      <button
        type="button"
        data-testid="reject-button"
        onClick={onReject}
        disabled={disabled || busy}
        className="rounded-control border border-hairline bg-panel p-[13px] text-[16px] font-semibold text-ink hover:bg-ground disabled:cursor-not-allowed disabled:opacity-50"
      >
        Reject
      </button>
    </div>
  )
}
