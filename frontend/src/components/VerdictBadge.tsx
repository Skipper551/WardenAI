import { DECISION_LABEL } from '../lib/format'
import type { Decision } from '../types/api'

const STYLE: Record<Decision, string> = {
  REQUIRE_APPROVAL: 'bg-alert text-ink',
  BLOCK: 'bg-ink text-white',
  REPLAN: 'bg-alert-tint text-alert-text',
  ALLOW: 'bg-[#DCEBDF] text-ok',
}

/** Gateway decision as a pill with its name in words. */
export function VerdictBadge({ decision, ruleIds = [], testId = 'verdict-badge' }: { decision: Decision; ruleIds?: string[]; testId?: string }) {
  const rules = ruleIds.filter(Boolean)
  return (
    <span
      data-testid={testId}
      data-decision={decision}
      className={`inline-flex shrink-0 items-center rounded-full px-2 py-[3px] font-mono text-[12px] font-medium ${STYLE[decision]}`}
    >
      {DECISION_LABEL[decision]}
      {rules.length ? ` (${rules.join(', ')})` : ''}
    </span>
  )
}
