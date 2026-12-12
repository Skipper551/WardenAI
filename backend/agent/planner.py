"""Alternative planning around the gateway's dry-run decisions.

The gateway (Person 3) is the authority. The planner keeps the agent from wasting turns:
it blocks resubmission of anything already rejected or already accepted, checks that an
alternative names what it replaces, caps the number of proposals, and turns each
rejection into feedback that steers Claude toward a compliant alternative.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .schemas import ACTIONS, DISRUPTION, ProposalRecord, ProposeActionInput


def fingerprint(p: ProposeActionInput) -> tuple[str, str]:
    # Team proposals carry no parameters, so action and device identify a proposal.
    return p.action.value, p.device_id.strip().lower()


@dataclass
class Verdict:
    allowed: bool
    message: str = ""


@dataclass
class ResponsePlanner:
    max_proposals: int = 6
    records: list[ProposalRecord] = field(default_factory=list)

    def next_id(self) -> str:
        return f"P{len(self.records) + 1}"

    @property
    def rejected(self) -> list[ProposalRecord]:
        return [r for r in self.records if r.status == "rejected"]

    def review(self, p: ProposeActionInput) -> Verdict:
        submitted = [r for r in self.records if r.status not in ("blocked_by_planner", "invalid")]
        if len(submitted) >= self.max_proposals:
            return Verdict(False, f"Proposal limit reached ({self.max_proposals}). Make no more proposals; finish, "
                                  "and recommend in your report what a person should decide.")
        for r in self.records:
            if fingerprint(r.proposal) != fingerprint(p):
                continue
            if r.status == "rejected":
                return Verdict(False, f"Not submitted: {p.action.value} on {p.device_id} was already rejected as "
                                      f"{r.proposal_id} ({_why(r)}). Resubmitting will not change the decision. "
                                      "Choose a different action that meets the rule.")
            if r.final:
                return Verdict(False, f"Not submitted: {p.action.value} on {p.device_id} is already proposed as "
                                      f"{r.proposal_id}.")
        if p.alternative_to is not None:
            original = next((r for r in self.records if r.proposal_id == p.alternative_to), None)
            if original is None or original.status != "rejected":
                ids = ", ".join(r.proposal_id for r in self.rejected) or "none"
                return Verdict(False, f"alternative_to is {p.alternative_to!r}, which is not a rejected proposal "
                                      f"(rejected: {ids}). Use one of them, or null.")
            if not p.reason_for_selection.strip():
                return Verdict(False, "An alternative must explain in reason_for_selection why it complies.")
        return Verdict(True)

    def record(self, proposal_id: str, p: ProposeActionInput, status: str, *, decision: dict[str, Any] | None = None,
               note: str | None = None) -> ProposalRecord:
        rec = ProposalRecord(proposal_id=proposal_id, proposal=p, status=status, decision=decision, note=note)
        self.records.append(rec)
        return rec

    def options_after(self, rejected: ProposalRecord, allowed_on_device: list[str]) -> list[str]:
        tried = {fingerprint(r.proposal) for r in self.records}
        limit = DISRUPTION[rejected.proposal.action.value]
        device = rejected.proposal.device_id.strip().lower()
        return [a for a in ACTIONS
                if a in allowed_on_device and DISRUPTION[a] <= limit and (a, device) not in tried]

    def outcome_for_agent(self, rec: ProposalRecord, allowed_on_device: list[str]) -> dict[str, Any]:
        if rec.status == "rejected":
            return {
                "proposal_id": rec.proposal_id,
                "status": "rejected",
                "decision": rec.decision.get("decision") if rec.decision else "BLOCK",
                "rule_ids": rec.decision.get("rule_ids", []) if rec.decision else [],
                "reason": _why(rec),
                "do_not_resubmit": [f"{r.proposal.action.value} on {r.proposal.device_id}" for r in self.rejected],
                "options_on_this_device_not_more_disruptive": self.options_after(rec, allowed_on_device),
                "next_step": (
                    "Find a different action that meets the rule and achieves as much of the original goal as policy "
                    "allows; it may be on another device. Propose it with alternative_to set to "
                    f"{rec.proposal_id}, and explain in reason_for_selection why it complies and what it gives up. "
                    "If nothing complies, propose create_incident so a person decides."
                ),
            }
        out: dict[str, Any] = {"proposal_id": rec.proposal_id, "status": rec.status}
        if rec.status == "needs_approval":
            out["note"] = "The gateway allows it subject to explicit operator approval in the UI."
        if rec.decision:
            out["gateway_reason"] = rec.decision.get("reason")
        return out


def _why(r: ProposalRecord) -> str:
    if r.decision:
        rules = ", ".join(r.decision.get("rule_ids") or [])
        return f"{r.decision.get('decision')}{' ' + rules if rules else ''}: {r.decision.get('reason')}"
    return r.note or "rejected"
