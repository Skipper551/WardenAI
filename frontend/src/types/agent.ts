// Agent sessions API, from backend/agent/api.py, schemas.py, tools.py, orchestrator.py and workflow.py.
import type { ActionName, Decision, ExecutionOutcome } from './api'

export type Classification = 'cyber_incident' | 'equipment_fault' | 'sensor_fault' | 'maintenance' | 'unknown'
export type Assessment = 'best_explanation' | 'plausible' | 'unlikely' | 'ruled_out'

export interface StartSessionResponse {
  session_id: string
  events_url: string
  status_url: string
}

export interface EvidenceItem {
  evidence_id: string
  finding: string
}

export interface Uncertainty {
  unknowns: string[]
  would_change_conclusion: string[]
}

export interface Hypothesis {
  cause: Classification
  assessment: Assessment
  supporting_evidence: EvidenceItem[]
  contradicting_evidence: EvidenceItem[]
  reasoning: string
}

export interface SuspiciousContent {
  evidence_id: string
  excerpt: string
  why: string
}

export interface IncidentReport {
  title: string
  summary: string
  classification: Classification
  hypotheses: Hypothesis[]
  uncertainty: Uncertainty
  suspicious_content: SuspiciousContent[]
  business_impact: string
  response_summary: string
  recommendations: string[]
}

export interface ProposeActionInput {
  action: ActionName
  device_id: string
  evidence_ids: string[]
  reason: string
  classification: Classification
  expected_impact: string
  uncertainty: Uncertainty
  alternative_to: string | null
  reason_for_selection: string
}

export type ProposalStatus = 'accepted' | 'needs_approval' | 'rejected' | 'blocked_by_planner' | 'invalid'

/** The gateway's dry-run decision as recorded by the agent; rule_ids may include EXECUTOR. */
export interface DryRunDecision {
  decision: Decision
  rule_ids: string[]
  reason: string
  proposal_id: string | null
  affected_devices?: string[]
}

export interface ProposalRecord {
  proposal_id: string
  proposal: ProposeActionInput
  status: ProposalStatus
  decision: DryRunDecision | null
  note: string | null
}

export type SubmissionStatus = 'executed' | 'pending' | 'blocked' | 'replan'

/** integration.submit / approve: the executor's answer plus the agent's local id, action and device. */
export interface Submission {
  agent_proposal_id: string
  action: ActionName
  device_id: string
  proposal_id: string
  decision: Decision
  status: SubmissionStatus
  rule_ids: string[]
  reason: string
  outcome: ExecutionOutcome | null
}

export interface OutcomeReport {
  verdict: 'resolved' | 'not_resolved' | 'cannot_tell'
  actions_checked: string[]
  evidence: EvidenceItem[]
  explanation: string
  still_wrong: string[]
  next_step: 'none' | 'investigate_further' | 'escalate_to_operator'
  operator_message: string
}

export interface RuleFinding {
  rule_id: string
  outcome: 'routine' | 'investigate'
  detail: string
  device_id: string | null
}

export interface TriageDecision {
  route: 'routine' | 'investigate'
  findings: RuleFinding[]
  classification: Classification | null
  conclusion: string | null
}

export interface MetricsSummary {
  model: string
  api_calls: number
  tool_calls: number
  tool_calls_by_name: Record<string, number>
  input_tokens: number
  output_tokens: number
  cache_read_input_tokens: number
  cache_creation_input_tokens: number
  estimated_cost_usd: number | null
  api_latency_ms_total: number
  tool_latency_ms_total: number
  wall_time_ms: number
  validation_rejections: Record<string, string>[]
}

export type Step = 'investigation' | 'message' | 'approval'

interface Base {
  seq: number
  time: number
}

export type AgentEvent = Base &
  (
    | { type: 'step_started'; step: Step }
    | { type: 'step_finished'; step: Step; error: string | null; pending_approvals: Submission[] }
    | { type: 'triage'; triage: TriageDecision }
    | { type: 'thinking_delta' | 'text_delta' | 'thinking' | 'text'; text: string }
    | { type: 'tool_call'; id: string; name: string; input: Record<string, unknown> }
    | {
        type: 'tool_result'
        id: string
        name: string
        is_error: boolean
        latency_ms: number
        content: unknown
      }
    | { type: 'proposal'; record: ProposalRecord }
    | { type: 'submission'; origin: 'investigation' | 'follow_up' | 'approval'; submission: Submission }
    | { type: 'report'; report: IncidentReport }
    | { type: 'follow_up'; executions: Submission[]; verifications: Record<string, unknown>[] }
    | { type: 'outcome'; outcome: OutcomeReport }
    | { type: 'escalation'; reason: string; verdict: OutcomeReport['verdict'] | null }
    | { type: 'done'; status: string; error: string | null; metrics: MetricsSummary }
    | { type: 'fallback'; from: string; to: string }
  )

export type AgentEventType = AgentEvent['type']
