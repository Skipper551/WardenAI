import { DECISION_LABEL } from '../lib/format'
import type { Decision } from '../types/api'

const STYLE: Record<Decision, string> = {
  REQUIRE_APPROVAL: 'bg-[#292500] text-[#ffd600] border-[#665500]',
  BLOCK: 'bg-[#30151c] text-[#ff405f] border-[#66303b]',
  REPLAN: 'bg-[#252525] text-[#b5b5b5] border-[#454545]',
  ALLOW: 'bg-[#142b20] text-[#39ff88] border-[#28543b]',
}

export function VerdictBadge({
  decision,
  ruleIds = [],
  testId = 'verdict-badge'
}: {
  decision: Decision
  ruleIds?: string[]
  testId?: string
}) {
  const rules = ruleIds.filter(Boolean)

  return (
    <span
      data-testid={testId}
      data-decision={decision}
      title={rules.join(', ')}
      className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-[13px] font-semibold ${STYLE[decision]}`}
    >
      <span className="size-1.5 rounded-full bg-current" />
      {DECISION_LABEL[decision]}
      {rules.length > 0 && (
        <span className="opacity-70">
          {rules.join(', ')}
        </span>
      )}
    </span>
  )
}
