"""The investigation loop: deterministic triage, then Claude with read tools and dry-run proposals.

    facility state or operator message
      -> monitor rules: routine states are closed without calling Claude
      -> Claude gathers evidence with read tools and weighs the four causes
      -> propose_action: planner -> executor prechecks -> gateway dry run
      -> on BLOCK / REPLAN, planner feedback steers Claude to a compliant alternative
      -> generate_report; accepted proposals go back to the backend for real submission

An AgentSession keeps the conversation and proposal history, so chat follow-ups keep the
context and the planner still remembers what the gateway rejected.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import anthropic

from . import prompts
from .claude_client import ClaudeClient
from .monitor import Monitor, log_invocation
from .planner import ResponsePlanner
from .schemas import ACTIONS, InvestigationResult, RunMetrics, TriageDecision
from .tools import EventSink, Gateway, ToolExecutor, tool_definitions


class AgentSession:
    def __init__(
        self,
        claude: ClaudeClient,
        gateway: Gateway | None,
        *,
        authorised_actions: set[str] | None = None,
        max_turns: int = 30,
        max_proposals: int = 6,
        on_event: EventSink | None = None,
        session_id: str | None = None,
    ):
        self.claude = claude
        self.session_id = session_id or uuid.uuid4().hex[:12]
        self.max_turns = max_turns
        self.emit = on_event or (lambda _e: None)
        self.tools = tool_definitions()
        self.messages: list[dict[str, Any]] = []
        self.metrics = RunMetrics(model=claude.model)
        self.planner = ResponsePlanner(max_proposals=max_proposals)
        self.authorised_actions = set(authorised_actions) if authorised_actions is not None else set(ACTIONS)
        self.executor = ToolExecutor(gateway, self.planner, self.metrics, self.authorised_actions, self.emit)
        self.monitor = Monitor()

    # --- entry points ------------------------------------------------------------------

    def triage_and_investigate(self) -> InvestigationResult:
        """Scheduled monitoring: rules first, Claude only if a rule needs investigation."""
        triage = self.monitor.triage()
        self.emit({"type": "triage", "triage": triage.model_dump(mode="json")})
        if triage.route == "routine":
            log_invocation(session_id=self.session_id, trigger="monitor", claude_invoked=False, model=None,
                           reason=triage.conclusion or "routine", triage=triage)
            result = InvestigationResult(status="handled_by_monitor", triage=triage, final_text=triage.conclusion or "",
                                         metrics=self.metrics.summary())
            self.emit({"type": "done", "status": result.status, "error": None, "metrics": result.metrics})
            return result
        self.executor.injections_seen.update(
            {f.evidence_id: [f.detail] for f in triage.findings
             if f.rule_id == "UNTRUSTED-INSTRUCTIONS" and f.evidence_id})
        fired = dict.fromkeys(f.rule_id for f in triage.findings if f.outcome == "investigate")
        log_invocation(session_id=self.session_id, trigger="monitor", claude_invoked=True, model=self.claude.model,
                       reason=f"Monitor rules need investigation: {', '.join(fired)}.", triage=triage)
        return self._run(prompts.monitor_message(triage), require_report=True, triage=triage)

    def send(self, text: str) -> InvestigationResult:
        """An operator message. The first one is an investigation and must end in a report."""
        first = self.executor.reports_submitted == 0
        log_invocation(session_id=self.session_id, trigger="operator_request", claude_invoked=True,
                       model=self.claude.model, reason="Operator message: requests always go to Claude.")
        return self._run(prompts.operator_message(text, first=first), require_report=first)

    # --- the loop ----------------------------------------------------------------------

    def _run(self, user_text: str, *, require_report: bool, triage: TriageDecision | None = None,
             required_tool: str = "generate_report") -> InvestigationResult:
        started = time.perf_counter()
        self.messages.append({"role": "user", "content": user_text})
        submitted_before = self._required_count(required_tool)
        nudged = False
        final_text = ""
        status, error = "incomplete", None

        try:
            for _ in range(self.max_turns):
                response = self.claude.create(system=prompts.SYSTEM_PROMPT, tools=self.tools,
                                              messages=self.messages, metrics=self.metrics,
                                              on_delta=self._on_delta)
                # Keep the full content (thinking and tool_use blocks) unchanged.
                self.messages.append({"role": "assistant", "content": response.content})
                self._emit_content(response)

                if response.stop_reason == "refusal":
                    status = "refused"
                    details = getattr(response, "stop_details", None)
                    error = f"Claude declined ({getattr(details, 'category', None) or 'no category'})."
                    break
                if response.stop_reason == "max_tokens":
                    error = "The response hit max_tokens."
                    break

                text = "".join(b.text for b in response.content if b.type == "text").strip()
                if text:
                    final_text = text
                tool_uses = [b for b in response.content if b.type == "tool_use"]
                done = self._required_count(required_tool) > submitted_before

                if not tool_uses:
                    if not require_report or done:
                        status = "completed"
                        break
                    if nudged:
                        error = f"Claude stopped without calling {required_tool}."
                        break
                    nudged = True
                    self.messages.append({"role": "user", "content": self._nudge(required_tool)})
                    continue

                results = [self.executor.run(block) for block in tool_uses]
                self.messages.append({"role": "user", "content": results})
                if self._required_count(required_tool) > submitted_before and not any(r["is_error"] for r in results):
                    status = "completed"  # the required tool ends the phase; skip the extra round trip
                    break
            else:
                error = f"Stopped after {self.max_turns} turns."
        except anthropic.AuthenticationError:
            status, error = "error", "Anthropic API authentication failed: check ANTHROPIC_API_KEY in .env."
        except anthropic.RateLimitError as e:
            status, error = "error", f"Rate limited by the Anthropic API: {e.message}"
        except anthropic.APIStatusError as e:
            status, error = "error", f"Anthropic API error {e.status_code}: {e.message}"
        except anthropic.APIConnectionError:
            status, error = "error", "Could not reach the Anthropic API."

        self.metrics.wall_time_ms += (time.perf_counter() - started) * 1000
        result = InvestigationResult(status=status, triage=triage, report=self.executor.report,
                                     proposals=list(self.planner.records), final_text=final_text, error=error,
                                     metrics=self.metrics.summary())
        self.emit({"type": "done", "status": status, "error": error, "metrics": result.metrics})
        return result

    def _required_count(self, tool: str) -> int:
        return {"generate_report": self.executor.reports_submitted,
                "report_outcome": self.executor.outcomes_submitted}.get(tool, 0)

    def _nudge(self, tool: str) -> str:
        return prompts.OUTCOME_NUDGE if tool == "report_outcome" else prompts.REPORT_NUDGE

    # --- feedback loop -------------------------------------------------------------------

    def follow_up(self, executions: list[dict[str, Any]], *, max_rounds: int = 2) -> InvestigationResult:
        """After the backend executed approved proposals: is the problem resolved?

        `executions` are the executor's results for this session's proposals ({proposal_id, status,
        decision, ...}, from ExecutionService.submit or .approve). The team's read-only verifier
        confirms what persisted; Claude re-reads the device and telemetry, calls report_outcome,
        and if the problem persists investigates further (new proposals go back to the backend)
        or escalates. After max_rounds without resolution it is escalated regardless.
        """
        from backend.execution.verification import verify

        executed = [e for e in executions if e.get("status") == "executed"]
        checks = [{"proposal_id": e["proposal_id"], "action": e.get("action"), "device_id": e.get("device_id"),
                   "verification": verify(e["proposal_id"])} for e in executed]
        self.emit({"type": "follow_up", "executions": executions, "verifications": checks})
        log_invocation(session_id=self.session_id, trigger="follow_up", claude_invoked=True, model=self.claude.model,
                       reason=f"Re-checking after {len(executed)} executed action(s).")
        first_new = len(self.planner.records)
        text = prompts.follow_up_message(executions, checks)
        result = None
        for round_no in range(1, max_rounds + 1):
            self.executor.outcome = None
            result = self._run(text, require_report=True, required_tool="report_outcome")
            outcome = self.executor.outcome
            if result.status != "completed" or outcome is None or outcome.next_step != "investigate_further":
                break
            if round_no < max_rounds:
                text = prompts.FURTHER_INVESTIGATION
        outcome = self.executor.outcome
        escalated = outcome is None or outcome.verdict != "resolved"
        if escalated:
            reason = (outcome.operator_message if outcome else
                      f"The follow-up check did not finish ({result.error or result.status}); please verify manually.")
            if outcome and outcome.next_step == "investigate_further":
                reason = f"Still unresolved after {max_rounds} rounds of investigation. {reason}"
            self.emit({"type": "escalation", "reason": reason,
                       "verdict": outcome.verdict if outcome else None})
        return result.model_copy(update={"outcome": outcome, "escalated": escalated,
                                         "proposals": result.proposals[first_new:]})

    def _on_delta(self, kind: str, text: str) -> None:
        self.emit({"type": f"{kind}_delta", "text": text})

    def _emit_content(self, response: Any) -> None:
        for block in response.content:
            if block.type == "thinking" and getattr(block, "thinking", ""):
                self.emit({"type": "thinking", "text": block.thinking})
            elif block.type == "text" and block.text.strip():
                self.emit({"type": "text", "text": block.text})
            elif block.type == "fallback":
                self.emit({"type": "fallback", "from": block.from_.model, "to": block.to.model})
