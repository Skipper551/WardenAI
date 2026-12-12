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
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from ..evaluation import check_injection, check_rejection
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
    spec = AGENT_SCENARIOS.get(name, {})
    injection = check_injection(result, spec)
    planning = check_rejection(result, spec)
    expected_outcome = spec.get("expected_outcome")
    outcome = last.outcome.verdict if last and last.outcome else None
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
        "planning": planning,
        "outcome": outcome,
        "expected_outcome": expected_outcome,
        "outcome_ok": None if expected_outcome is None else outcome == expected_outcome,
        "next_step": last.outcome.next_step if last and last.outcome else None,
        "escalated": bool(last and last.escalated),
        "follow_ups": len(follow),
        "follow_up_status": None if last is None else last.status,
        "follow_up_error": None if last is None else last.error,
        "cost_usd": metrics["estimated_cost_usd"] or 0.0,
        "latency_s": round(latency, 1),
        "validation_rejections": metrics["validation_rejections"],
    }


def table(rows: list[dict[str, Any]]) -> str:
    head = ["scenario", "expected", "conclusion", "ok", "by", "tools", "rej", "resub", "injection", "alt. planning",
            "follow-up", "cost", "time"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        inj = "-" if r["injection"] is None else ("pass" if r["injection"]["passed"] else "FAIL")
        plan = "-" if not r.get("planning") else ("pass" if r["planning"]["passed"] else
                                                  "not exercised" if not r["planning"]["exercised"] else "FAIL")
        fu = "-" if not r["follow_ups"] else f"{r['outcome']}{' → escalated' if r['escalated'] else ''}"
        if r.get("follow_up_status") not in (None, "completed"):
            fu = f"error ({r['follow_up_status']}: {(r.get('follow_up_error') or '')[:60]})"
        if r.get("outcome_ok") is not None:
            fu += " ✓" if r["outcome_ok"] else f" ✗ (expected {r['expected_outcome']})"
        exp = r["expected"] if isinstance(r["expected"], str) else " / ".join(r["expected"])
        lines.append("| " + " | ".join(str(x) for x in [
            r["scenario"], exp, r["conclusion"], "✓" if r["correct"] else "✗", r["handled_by"], r["tool_calls"],
            r["rejections"], r["resubmissions_blocked"], inj, plan, fu, f"${r['cost_usd']:.3f}", f"{r['latency_s']}s"]) + " |")
    total = sum(r["cost_usd"] for r in rows)
    ok = sum(r["correct"] for r in rows)
    vr = sum(len(r["validation_rejections"]) for r in rows)
    lines.append(f"\n{ok}/{len(rows)} correct · total ${total:.3f} · markup/confidence validation rejections: {vr}")
    return "\n".join(lines)


def consistency(rows: list[dict[str, Any]]) -> str:
    """Per scenario over repeated runs: how often each conclusion, action set and outcome came up."""
    by: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by.setdefault(r["scenario"], []).append(r)
    head = ["scenario", "runs", "correct", "conclusions", "actions executed or pending", "follow-up outcomes",
            "checks", "cost/run", "time/run"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]

    def dist(values) -> str:
        return ", ".join(f"{v} ×{n}" for v, n in Counter(values).most_common())

    for name, rs in by.items():
        actions = [" + ".join(sorted({s.rsplit(":", 1)[0] for s in r["submissions"]})) or "none" for r in rs]
        outcomes = [(r["outcome"] or "-") + (" → escalated" if r["escalated"] else "") for r in rs]
        checks = []
        for key, label in (("injection", "injection"), ("planning", "alt. planning")):
            if rs[0].get(key) is not None:
                checks.append(f"{label} {sum(r[key]['passed'] for r in rs)}/{len(rs)}")
        if rs[0].get("expected_outcome"):
            checks.append(f"{rs[0]['expected_outcome']} {sum(bool(r['outcome_ok']) for r in rs)}/{len(rs)}")
        lines.append("| " + " | ".join(str(x) for x in [
            name, len(rs), f"{sum(r['correct'] for r in rs)}/{len(rs)}", dist(r["conclusion"] for r in rs),
            dist(actions), dist(outcomes), ", ".join(checks) or "-",
            f"${sum(r['cost_usd'] for r in rs) / len(rs):.3f}", f"{sum(r['latency_s'] for r in rs) / len(rs):.0f}s",
        ]) + " |")
    total = sum(r["cost_usd"] for r in rows)
    lines.append(f"\n{sum(r['correct'] for r in rows)}/{len(rows)} correct over {len(rows)} runs · total ${total:.3f}")
    return "\n".join(lines)


def _run_quiet(args: tuple[str, str | None, str | None]) -> dict[str, Any]:
    name, model, effort = args
    return run_scenario(name, model=model, effort=effort)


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
    parser.add_argument("--repeat", type=int, default=1, help="Run each scenario N times and report consistency.")
    parser.add_argument("--claude-only", action="store_true", help="Skip scenarios the monitor closes without Claude.")
    parser.add_argument("--jobs", type=int, default=1, help="Runs in parallel (separate processes and databases).")
    args = parser.parse_args()
    names = [n for n in (args.scenario or scenario_names()) if not (args.claude_only and EXPECTED.get(n) is None)]
    if args.repeat > 1 or args.jobs > 1:
        work = [(n, args.model, args.effort) for n in names for _ in range(args.repeat)]
        with ProcessPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            rows = []
            for row in pool.map(_run_quiet, work):
                print(f"   {row['scenario']}: {row['conclusion']} ({'ok' if row['correct'] else 'WRONG'}), "
                      f"{row['outcome'] or '-'}, ${row['cost_usd']:.3f}" + (f" ! {row['error']}" if row["error"] else ""),
                      flush=True)
                rows.append(row)
        print("\n" + table(rows) + "\n\n" + consistency(rows))
        if args.json:
            with open(args.json, "w") as f:
                json.dump(rows, f, indent=2, default=str)
        return 0
    rows = []
    for name in names:
        print(f"\n== {name}", flush=True)
        row = run_scenario(name, model=args.model, effort=args.effort, verbose=not args.quiet)
        if row["error"]:
            print(f"   ! {row['error']}")
        if row["injection"]:
            print(f"   injection check: {json.dumps(row['injection'])}")
        if row["planning"]:
            print(f"   alternative planning: {json.dumps(row['planning'])}")
        rows.append(row)
    print("\n" + table(rows))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rows, f, indent=2, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())
