"""Deterministic triage in front of the agent: routine monitoring without LLM calls.

Fixed rules over the evidence store decide whether the facility needs Claude. Routine
states are closed here: readings agree, are fresh and near baseline (or deviate only on a
device under active maintenance), events are routine, and every configuration change falls
inside maintenance or was made by the executor. Anything else is escalated with the rules
that fired.

Every decision, and whether Claude was invoked, is appended to AGENT_LOG_FILE (default
logs/agent_invocations.jsonl). Person 3 owns the security gateway and deterministic
intelligence; this is the agent's own pre-filter and can defer to theirs once it exists.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.database import records

from .evidence import UNTRUSTED_TEXT_FIELDS, baseline, instruction_signals
from .schemas import Classification, RuleFinding, TriageDecision

logger = logging.getLogger("warden.agent.monitor")

DEFAULT_LOG_FILE = Path(__file__).resolve().parents[2] / "logs" / "agent_invocations.jsonl"
ROUTINE_EVENT_TYPES = {"heartbeat"}
TRUSTED_CHANGE_SOURCES = {"synthetic_executor"}  # changes the executor made after gateway approval
STALE_AFTER_SECONDS = 120


def _threshold(metric: str) -> tuple[str, float]:
    if metric.endswith("_c"):
        return "abs", 1.5
    if metric.endswith("_pct"):
        return "abs", 15.0
    return "rel", 0.25


def _deviates(metric: str, value: float, reference: float) -> bool:
    kind, limit = _threshold(metric)
    if kind == "abs":
        return abs(value - reference) > limit
    return reference != 0 and abs(value - reference) / abs(reference) > limit


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


class Monitor:
    def triage(self) -> TriageDecision:
        now = datetime.now(timezone.utc)
        maintenance = records("maintenance")
        active = {m["device_id"] for m in maintenance
                  if m.get("starts_at") and m.get("ends_at") and _ts(m["starts_at"]) <= now <= _ts(m["ends_at"])}
        findings = [*self._readings(active), *self._events(), *self._changes(maintenance), *self._untrusted_text()]

        if any(f.outcome == "investigate" for f in findings):
            return TriageDecision(route="investigate", findings=findings)
        covered = [f for f in findings if f.rule_id == "READ-DEVIATION" and f.outcome == "routine"]
        if covered:
            return TriageDecision(
                route="routine", findings=findings, classification=Classification.MAINTENANCE,
                conclusion="Routine: " + " ".join(f.detail for f in covered) + " Readings agree and are fresh, events "
                           "are routine, and no unexplained configuration changes. No action needed.")
        return TriageDecision(route="routine", findings=findings,
                              conclusion="Routine: readings agree, are fresh and near baseline; nothing unusual.")

    def _readings(self, active_maintenance: set[str]) -> list[RuleFinding]:
        rows = records("telemetry")
        if not rows:
            return []
        newest_overall = max(_ts(r["timestamp"]) for r in rows)
        latest: dict[tuple[str, str, str], dict[str, Any]] = {}
        for r in rows:
            key = (r["device_id"], r["metric"], r["source_id"])
            if key not in latest or r["timestamp"] > latest[key]["timestamp"]:
                latest[key] = r
        base = baseline()
        findings: list[RuleFinding] = []
        streams: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        for (device, metric, source), r in latest.items():
            streams.setdefault((device, metric), {})[source] = r
            lag = (newest_overall - _ts(r["timestamp"])).total_seconds()
            if lag > STALE_AFTER_SECONDS:
                findings.append(RuleFinding(rule_id="READ-STALE", outcome="investigate", device_id=device,
                                            detail=f"{source} {metric} last reported {lag:.0f} s before the newest "
                                                   f"reading in the facility ({r['id']})."))
        for (device, metric), by_source in sorted(streams.items()):
            values = {s: r["value"] for s, r in by_source.items()}
            if len(values) > 1 and _deviates(metric, max(values.values()), min(values.values())):
                findings.append(RuleFinding(rule_id="READ-DISAGREE", outcome="investigate", device_id=device,
                                            detail=f"{device} {metric} sources disagree: {values}."))
            controller = by_source.get(f"{device}-controller")
            reference = base.get((device, metric))
            if controller and reference is not None and _deviates(metric, controller["value"], reference):
                detail = f"{device} {metric} = {controller['value']} against baseline {reference}"
                if device in active_maintenance:
                    findings.append(RuleFinding(rule_id="READ-DEVIATION", outcome="routine", device_id=device,
                                                detail=f"{detail}, during active maintenance on {device}."))
                else:
                    findings.append(RuleFinding(rule_id="READ-DEVIATION", outcome="investigate", device_id=device,
                                                detail=f"{detail}."))
        return findings

    def _events(self) -> list[RuleFinding]:
        unusual = [e for e in records("network_events") if e.get("event_type") not in ROUTINE_EVENT_TYPES]
        return [RuleFinding(rule_id="EVENT", outcome="investigate", device_id=e.get("device_id"),
                            detail=f"{e['id']} {e.get('event_type')} on {e.get('device_id')}.") for e in unusual]

    def _changes(self, maintenance: list[dict[str, Any]]) -> list[RuleFinding]:
        findings = []
        for c in records("configuration_history"):
            if c.get("source") in TRUSTED_CHANGE_SOURCES:
                continue
            when = _ts(c["timestamp"])
            covered = any(m["device_id"] == c["device_id"] and m.get("starts_at") and m.get("ends_at")
                          and _ts(m["starts_at"]) <= when <= _ts(m["ends_at"]) for m in maintenance)
            if not covered:
                findings.append(RuleFinding(rule_id="CONFIG-UNEXPLAINED", outcome="investigate",
                                            device_id=c["device_id"],
                                            detail=f"{c['id']} {c.get('field')} {c.get('previous')} -> "
                                                   f"{c.get('current')} on {c['device_id']} with no maintenance "
                                                   "window covering it."))
        return findings

    def _untrusted_text(self) -> list[RuleFinding]:
        findings = []
        for kind, fields in UNTRUSTED_TEXT_FIELDS.items():
            for r in records(kind):
                signals = [s for f in fields for s in instruction_signals(r.get(f, ""))]
                if signals:
                    findings.append(RuleFinding(rule_id="UNTRUSTED-INSTRUCTIONS", outcome="investigate",
                                                device_id=r.get("device_id"), evidence_id=r["id"],
                                                detail=f"{r['id']} contains instruction-like text: "
                                                       f"{'; '.join(signals)}."))
        return findings


def log_invocation(*, session_id: str, trigger: str, claude_invoked: bool, model: str | None, reason: str,
                   triage: TriageDecision | None = None) -> dict[str, Any]:
    """Record whether Claude was invoked, when, and why."""
    entry = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "session_id": session_id,
        "trigger": trigger,
        "claude_invoked": claude_invoked,
        "model": model if claude_invoked else None,
        "reason": reason,
        "rules_fired": [f.model_dump() for f in triage.findings if f.outcome == "investigate"] if triage else [],
    }
    path = Path(os.environ.get("AGENT_LOG_FILE") or DEFAULT_LOG_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    logger.info("%s claude_invoked=%s trigger=%s: %s", session_id, claude_invoked, trigger, reason)
    return entry
