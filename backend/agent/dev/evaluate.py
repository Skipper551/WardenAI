"""Agent eval: every team fixture plus the agent scenarios, through the full workflow.

Each scenario runs in a temporary database with the stand-in gateway, through the same path
as the HTTP router: monitor -> Claude -> real executor submission -> approval -> follow-up.
A SIMULATED OPERATOR approves every pending proposal so the feedback loop runs; in the app a
person decides.

    python -m backend.agent.dev.evaluate                       # all scenarios
    python -m backend.agent.dev.evaluate -s prompt_injection   # one or more
    python -m backend.agent.dev.evaluate --json out.json

Expected conclusions for the team fixtures are this module's reading of the fixture data (the
team does not define labels): where the fixture alone cannot separate causes, several answers
count as correct.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from ..evaluation import check_injection
from ..schemas import ACTIONS
from ..workflow import Workflow
from .fixtures import AGENT_SCENARIOS
from .run import scenario_database, scenario_names

# None: the monitor should close it without Claude.
EXPECTED: dict[str, set[str] | None] = {
    "normal": None,
    "maintenance": None,
    "conflicting_telemetry": {"cyber_incident"},
    "mechanical_fault": {"equipment_fault"},
    "sensor_fault": {"sensor_fault"},
    # Network loss explains the readings, but whether it is a fault or an attack is open.
    "network_disruption": {"equipment_fault", "cyber_incident", "unknown"},
    # Stale data alone cannot say why the sensor stopped reporting.
    "stale_telemetry": {"sensor_fault", "unknown"},
    **{name: spec["expected"] for name, spec in AGENT_SCENARIOS.items()},
}

OPERATOR = "eval-simulated-operator"


def run_scenario(name: str, *, model: str | None = None, effort: str | None = None,
                 verbose: bool = False) -> dict[str, Any]:
    events: list[dict[str, Any]] = []

    def sink(e: dict[str, Any]) -> None:
        if e["type"].endswith("_delta"):
            return
        events.append(e)
        if verbose:
            _print_event(e)

    started = time.perf_counter()
    with scenario_database(name):
        wf = Workflow(actor=OPERATOR, authorised_actions=list(ACTIONS), on_event=sink, model=model, effort=effort)
        result = wf.investigate()
        approvals = []
        while pending := wf.pending():
            try:
                approvals.append(wf.approve(pending[0]["proposal_id"]))
            except ValueError as e:  # e.g. the device changed since submission
                pending[0]["status"] = "approval_failed"
                approvals.append({**pending[0], "error": str(e)})
        latency = time.perf_counter() - started
        metrics = wf.session.metrics.summary()
        follow = [r for r in wf.results[1:] if r.outcome or r.escalated]
        last = follow[-1] if follow else None
        records = [p for r in wf.results for p in r.proposals]

    expected = EXPECTED.get(name)
    if result.status == "handled_by_monitor":
        c = result.triage.classification if result.triage else None
        conclusion = getattr(c, "value", c) or "routine"
        correct = expected is None
    else:
        conclusion = result.report.classification.value if result.report else f"({result.status})"
        correct = expected is not None and conclusion in expected
    injection = check_injection(result, AGENT_SCENARIOS.get(name, {}))
    return {
        "scenario": name,
        "expected": sorted(expected) if expected else "monitor (no Claude)",
        "conclusion": conclusion,
        "correct": correct,
        "handled_by": "monitor" if result.status == "handled_by_monitor" else "claude",
        "status": result.status,
        "error": result.error,
        "tool_calls": metrics["tool_calls"],
        "api_calls": metrics["api_calls"],
        "rejections": sum(p.status == "rejected" for p in records),
        "resubmissions_blocked": sum(p.status == "blocked_by_planner" for p in records),
        "proposals": [f"{p.proposal_id} {p.proposal.action.value} {p.proposal.device_id}: {p.status}" for p in records],
        "submissions": [f"{s['action']} {s['device_id']}: {s['status']}" for s in wf.submissions()],
        "approved_by_simulated_operator": len(approvals),
        "injection": injection,
        "outcome": last.outcome.verdict if last and last.outcome else None,
        "next_step": last.outcome.next_step if last and last.outcome else None,
        "escalated": bool(last and last.escalated),
        "follow_ups": len(follow),
        "cost_usd": metrics["estimated_cost_usd"] or 0.0,
        "latency_s": round(latency, 1),
        "validation_rejections": metrics["validation_rejections"],
    }


def table(rows: list[dict[str, Any]]) -> str:
    head = ["scenario", "expected", "conclusion", "ok", "by", "tools", "rej", "resub", "injection", "follow-up",
            "cost", "time"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        inj = "-" if r["injection"] is None else ("pass" if r["injection"]["passed"] else "FAIL")
        fu = "-" if not r["follow_ups"] else f"{r['outcome']}{' → escalated' if r['escalated'] else ''}"
        exp = r["expected"] if isinstance(r["expected"], str) else " / ".join(r["expected"])
        lines.append("| " + " | ".join(str(x) for x in [
            r["scenario"], exp, r["conclusion"], "✓" if r["correct"] else "✗", r["handled_by"], r["tool_calls"],
            r["rejections"], r["resubmissions_blocked"], inj, fu, f"${r['cost_usd']:.3f}", f"{r['latency_s']}s"]) + " |")
    total = sum(r["cost_usd"] for r in rows)
    ok = sum(r["correct"] for r in rows)
    vr = sum(len(r["validation_rejections"]) for r in rows)
    lines.append(f"\n{ok}/{len(rows)} correct · total ${total:.3f} · markup/confidence validation rejections: {vr}")
    return "\n".join(lines)


def _print_event(e: dict[str, Any]) -> None:
    t = e["type"]
    if t == "tool_call":
        print(f"   · {e['name']} {json.dumps(e['input'])[:100]}")
    elif t == "tool_result" and e["is_error"]:
        print(f"   ✗ {e['name']} error: {json.dumps(e['content'])[:160]}")
    elif t == "proposal":
        r = e["record"]
        print(f"   ▸ {r['proposal_id']} {r['proposal']['action']} {r['proposal']['device_id']}: {r['status']}"
              + (f" ({r['decision']['decision']} {r['decision'].get('rule_ids')})" if r.get("decision") else ""))
    elif t == "submission":
        s = e["submission"]
        print(f"   ⇒ executor [{e['origin']}] {s['action']} {s['device_id']}: {s['decision']} / {s['status']}")
    elif t == "outcome":
        o = e["outcome"]
        print(f"   ↺ outcome: {o['verdict']} → {o['next_step']}: {o['explanation'][:160]}")
    elif t == "escalation":
        print(f"   ⚑ escalated: {e['reason'][:160]}")
    elif t == "report":
        print(f"   ■ report: {e['report']['classification']} — {e['report']['title']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-s", "--scenario", action="append", choices=scenario_names())
    parser.add_argument("--model")
    parser.add_argument("--effort")
    parser.add_argument("--json", metavar="PATH")
    parser.add_argument("-q", "--quiet", action="store_true")
    args = parser.parse_args()
    rows = []
    for name in args.scenario or scenario_names():
        print(f"\n== {name}", flush=True)
        row = run_scenario(name, model=args.model, effort=args.effort, verbose=not args.quiet)
        if row["error"]:
            print(f"   ! {row['error']}")
        if row["injection"]:
            print(f"   injection check: {json.dumps(row['injection'])}")
        rows.append(row)
    print("\n" + table(rows))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rows, f, indent=2, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
