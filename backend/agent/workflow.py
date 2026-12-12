"""The full loop around one AgentSession, shared by the HTTP router and the eval.

    investigate (monitor or operator message)
      -> submit accepted proposals through the team executor (gateway decides for real)
      -> operator approves pending ones (the HTTP client, or a simulated operator in the eval)
      -> once a batch has no pending proposals and something executed: follow-up check
      -> follow-up proposals are submitted as a new batch (approving them can trigger one more check)

Every step is reported through the session's event sink, so a client can show it live.
"""

from __future__ import annotations

import threading
from typing import Any

from . import integration
from .orchestrator import AgentSession
from .schemas import InvestigationResult
from .tools import EventSink


class Workflow:
    def __init__(self, *, actor: str, authorised_actions: list[str], on_event: EventSink,
                 max_follow_ups: int = 2, session: AgentSession | None = None, **session_kwargs: Any):
        self.actor = actor
        self.authorised_actions = list(authorised_actions)
        self.emit = on_event
        self.session = session or integration.new_session(authorised_actions=set(self.authorised_actions),
                                                          on_event=on_event, **session_kwargs)
        self.batches: list[list[dict[str, Any]]] = []
        self.results: list[InvestigationResult] = []
        self.follow_ups = 0
        self.max_follow_ups = max_follow_ups
        self.lock = threading.Lock()  # one step at a time per session

    # --- steps -------------------------------------------------------------------------

    def investigate(self, message: str | None = None) -> InvestigationResult:
        """No message: scheduled monitoring (rules first). Otherwise an operator message."""
        with self.lock:
            result = self.session.triage_and_investigate() if message is None else self.session.send(message)
            self.results.append(result)
            self._submit(result, origin="investigation")
            return result

    def approve(self, proposal_id: str) -> dict[str, Any]:
        """The operator approves a pending submission; runs the follow-up check when its batch settles."""
        with self.lock:
            batch, i = self._find(proposal_id)
            entry = integration.approve(batch[i], actor=self.actor)
            batch[i] = entry
            self.emit({"type": "submission", "origin": "approval", "submission": entry})
            self._maybe_follow_up(batch)
            return entry

    def pending(self) -> list[dict[str, Any]]:
        return [s for b in self.batches for s in b if s["status"] == "pending"]

    def submissions(self) -> list[dict[str, Any]]:
        return [s for b in self.batches for s in b]

    # --- internals ---------------------------------------------------------------------

    def _submit(self, result: InvestigationResult, *, origin: str) -> None:
        if result.status not in ("completed",) or not any(r.final for r in result.proposals):
            return
        batch = integration.submit(result, actor=self.actor, authorised_actions=self.authorised_actions)
        self.batches.append(batch)
        for entry in batch:
            self.emit({"type": "submission", "origin": origin, "submission": entry})
        self._maybe_follow_up(batch)

    def _maybe_follow_up(self, batch: list[dict[str, Any]]) -> None:
        if any(s["status"] == "pending" for s in batch) or not any(s["status"] == "executed" for s in batch):
            return
        if self.follow_ups >= self.max_follow_ups:
            self.emit({"type": "escalation", "verdict": None,
                       "reason": "Follow-up limit reached; the operator should review the remaining actions."})
            return
        self.follow_ups += 1
        result = self.session.follow_up(batch)
        self.results.append(result)
        self._submit(result, origin="follow_up")

    def _find(self, proposal_id: str) -> tuple[list[dict[str, Any]], int]:
        for batch in self.batches:
            for i, s in enumerate(batch):
                if s["proposal_id"] == proposal_id and s["status"] == "pending":
                    return batch, i
        raise ValueError("No matching pending proposal in this session.")
