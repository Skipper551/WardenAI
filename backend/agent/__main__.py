"""Run the agent against a synthetic fixture, in a temporary database, with the stand-in gateway.

    python -m backend.agent --list
    python -m backend.agent --scenario conflicting_telemetry
    python -m backend.agent --scenario sensor_fault --message "Is cold storage A safe?"
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from typing import Any

from .dev.run import scenario_database, scenario_names
from .schemas import InvestigationResult


def _short(value: Any, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def print_event(event: dict[str, Any]) -> None:
    kind = event["type"]
    if kind == "triage":
        t = event["triage"]
        print(f"[monitor] {t['route'].upper()}")
        for f in t["findings"]:
            print(f"  {'!' if f['outcome'] == 'investigate' else '·'} {f['rule_id']}: {f['detail']}")
    elif kind == "thinking":
        print(textwrap.indent(textwrap.fill(event["text"], 100), "  · "))
    elif kind == "text":
        print(f"\n{event['text']}\n")
    elif kind == "tool_call":
        print(f"→ {event['name']} {_short(event['input'])}")
    elif kind == "tool_result" and event["is_error"]:
        print(f"  ✗ {_short(event['content'])}")
    elif kind == "proposal":
        r = event["record"]
        p = r["proposal"]
        line = f"  ⚑ {r['proposal_id']} {p['action']} on {p['device_id']} → {r['status'].upper()}"
        if r.get("decision") and r["status"] == "rejected":
            line += f" [{r['decision']['decision']} {' '.join(r['decision'].get('rule_ids', []))}] {r['decision']['reason']}"
        if p.get("alternative_to"):
            line += f" (alternative to {p['alternative_to']})"
        print(line)
    elif kind in ("submission", "outcome"):
        print(f"  ⇒ {kind}: {_short(event, 220)}")


def print_result(result: InvestigationResult) -> None:
    print("\n" + "=" * 100)
    print(f"Status: {result.status}" + (f" ({result.error})" if result.error else ""))
    if result.status == "handled_by_monitor":
        print(textwrap.fill(result.final_text, 100))
    elif result.report:
        r = result.report
        print(f"\n{r.title}\nClassification: {r.classification.value}\n\n{textwrap.fill(r.summary, 100)}\n\nHypotheses:")
        for h in r.hypotheses:
            print(f"  {h.cause.value}: {h.assessment}")
            for e in h.supporting_evidence:
                print(f"    + [{e.evidence_id}] {_short(e.finding, 130)}")
            for e in h.contradicting_evidence:
                print(f"    - [{e.evidence_id}] {_short(e.finding, 130)}")
        if r.security_findings:
            print("\nSecurity findings:")
            for s in r.security_findings:
                print(f"  {s.kind} in [{s.evidence_id}] {s.location}: “{_short(s.excerpt, 100)}”")
                for a in s.attempted:
                    act = f" ({a.as_action.value}{' on ' + a.target if a.target else ''})" if a.as_action else ""
                    print(f"    tried: {_short(a.instruction, 110)}{act}")
        print("\nUncertain about:\n" + "\n".join(f"  - {x}" for x in r.uncertainty.unknowns))
        print(f"\nResponse: {textwrap.fill(r.response_summary, 100)}")
        for rec in result.proposals:
            print(f"  {rec.proposal_id} {rec.proposal.action.value} on {rec.proposal.device_id}: {rec.status}")
    m = result.metrics
    if m.get("tool_calls_by_name"):
        print("\nTool calls: " + ", ".join(f"{k} ×{v}" for k, v in m["tool_calls_by_name"].items()))
    print(f"Metrics: {m['model']}, {m['api_calls']} API calls, {m['tool_calls']} tool calls, ~${m['estimated_cost_usd']}, "
          f"wall {m['wall_time_ms'] / 1000:.1f}s")


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m backend.agent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default="conflicting_telemetry")
    parser.add_argument("--message", help="An operator request instead of the monitor's triage.")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    if args.list:
        print("\n".join(scenario_names()))
        return 0
    if args.scenario not in scenario_names():
        parser.error(f"unknown scenario; choose from {', '.join(scenario_names())}")

    from .integration import new_session

    with scenario_database(args.scenario):
        session = new_session(on_event=None if args.quiet else print_event, model=args.model, effort=args.effort)
        result = session.send(args.message) if args.message else session.triage_and_investigate()
        print_result(result)
    return 0 if result.status in ("completed", "handled_by_monitor") else 1


if __name__ == "__main__":
    sys.exit(main())
