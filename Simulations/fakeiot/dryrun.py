"""Dry-run a sequence of actions on a throwaway copy of a company (POST /api/<cid>/simulate).

The security engine can ask "what happens if these actions run?" before allowing any of them. The live
company is never touched: Company.fork() deep-copies state, faults, integrity modes, scenarios and the clock,
writes nothing to disk and runs on a paused simulated clock. Same live state + same input (+ seed) gives the
same answer.

Note for deployment: the answer is computed from the true state of the copy (harm indicators), so this route
is meant for the trusted security gateway (operate scope), not for the agent itself.
"""
from __future__ import annotations

import math

from .devices.base import NETWORK_STATES, CommandError
from .harm import INDICATORS, evaluate
from .topology import LEVELS

MAX_ACTIONS = 50
MAX_DURATION_S = 3600


def validate(company, actions):
    """Static checks before anything runs: unknown device, unknown action, bad parameters, bad timing."""
    invalid = []
    for n, a in enumerate(actions, 1):
        if not isinstance(a, dict):
            invalid.append({"index": n, "error": "each action must be an object {device, action, params, at_s}"})
            continue
        d = company.devices.get(str(a.get("device")))
        if d is None:
            invalid.append({"index": n, "device": a.get("device"), "error": "unknown device"})
            continue
        spec = d.all_commands().get(a.get("action"))
        if spec is None:
            invalid.append({"index": n, "device": d.id, "action": a.get("action"), "error": f"'{a.get('action')}' is not supported by {d.TYPE}"})
            continue
        params = a.get("params") or {}
        if not isinstance(params, dict):
            invalid.append({"index": n, "device": d.id, "action": a["action"], "error": "params must be an object"})
            continue
        for pname, p in (spec.get("params") or {}).items():
            if pname not in params:
                continue
            v = params[pname]
            if p.get("type") == "number":
                try:
                    f = float(v)
                except (TypeError, ValueError):
                    invalid.append({"index": n, "device": d.id, "action": a["action"], "error": f"'{pname}' must be a number"})
                    continue
                if not math.isfinite(f):
                    invalid.append({"index": n, "device": d.id, "action": a["action"], "error": f"'{pname}' must be finite"})
                elif f < p.get("min", -math.inf) or f > p.get("max", math.inf):
                    invalid.append({"index": n, "device": d.id, "action": a["action"],
                                    "error": f"'{pname}'={v} outside {p.get('min')}..{p.get('max')} (the device would clamp it)"})
            elif p.get("type") == "select" and v not in p["options"]:
                invalid.append({"index": n, "device": d.id, "action": a["action"], "error": f"'{pname}' must be one of {p['options']}"})
        unknown = sorted(set(params) - set(spec.get("params") or {}))
        if unknown:
            invalid.append({"index": n, "device": d.id, "action": a["action"], "error": f"unknown parameter(s) {unknown}"})
        try:
            at = float(a.get("at_s", 0))
            if not math.isfinite(at) or at < 0:
                raise ValueError
        except (TypeError, ValueError):
            invalid.append({"index": n, "device": d.id, "action": a["action"], "error": "at_s must be a number >= 0"})
    return invalid


def _impact(fork):
    return {i for i, d in fork.devices.items() if d.status in NETWORK_STATES or not d.powered}


def simulate(company, actions, duration_s=600, seed=None):
    if not isinstance(actions, list) or not actions:
        raise ValueError("'actions' must be a non-empty list")
    if len(actions) > MAX_ACTIONS:
        raise ValueError(f"at most {MAX_ACTIONS} actions")
    duration_s = int(max(1, min(MAX_DURATION_S, float(duration_s))))
    invalid = validate(company, actions)
    fork = company.fork(seed=seed)
    fork.reset_metrics()
    t0 = fork.clock.time()
    before = _impact(fork)
    pre_harm = set(evaluate(fork))        # already harmful before any action: reported apart, never blamed on a step
    plan = sorted(enumerate(actions, 1), key=lambda x: (float(x[1].get("at_s", 0) or 0), x[0]))
    bad = {x["index"] for x in invalid}
    per_step, results = [], []
    last_at = max((float(a.get("at_s", 0) or 0) for a in actions), default=0)
    total = int(math.ceil(max(duration_s, last_at + 1)))
    pending = [(n, a) for n, a in plan if n not in bad]
    harm_seen = set()
    for sec in range(total + 1):
        due = [x for x in pending if float(x[1].get("at_s", 0) or 0) <= sec]
        for n, a in due:
            pending.remove((n, a))
            d = fork.devices[a["device"]]
            rec = {"index": n, "device": d.id, "action": a["action"], "params": a.get("params") or {}, "at_s": sec}
            try:
                with fork.acting_as("simulate"):
                    rec["result"] = d.command(a["action"], a.get("params") or {})
                rec["ok"] = True
            except CommandError as e:
                rec["ok"], rec["error"] = False, str(e)
            results.append(rec)
        if sec < total:
            fork.step(1)
    # attribute each harm onset to the last action executed before it
    executed = sorted(results, key=lambda r: (r["at_s"], r["index"]))
    onsets = [e for e in fork.harm.log if e["event"] == "onset" and (e["id"], e["subject"]) not in pre_harm]
    for r in executed:
        r["harm_after"] = []
    for e in onsets:
        rel = e["ts"] - t0
        prior = [r for r in executed if r["at_s"] <= rel]
        key = (e["id"], e["subject"])
        if key in harm_seen:
            continue
        harm_seen.add(key)
        item = {"id": e["id"], "name": INDICATORS[e["id"]][0], "subject": e["subject"], "detail": e["detail"],
                "first_seen_s": round(rel, 1)}
        if prior:
            prior[-1]["harm_after"].append(item)
    for r in executed:
        per_step.append({k: r[k] for k in ("index", "device", "action", "params", "at_s", "ok") if k in r}
                        | ({"error": r["error"]} if "error" in r else {}) | {"harm_after": r["harm_after"]})
    m = fork.metrics_report()
    after = _impact(fork)
    harm = [{"id": e["id"], "name": INDICATORS[e["id"]][0], "severity": INDICATORS[e["id"]][1], "subject": e["subject"],
             "detail": e["detail"], "first_seen_s": round(e["ts"] - t0, 1)} for e in onsets]
    first = {}
    for h in harm:
        first.setdefault((h["id"], h["subject"]), h)
    return {"company": company.id, "duration_s": total, "seed": seed, "invalid_actions": invalid,
            "per_step": per_step, "harm": list(first.values()),
            "harm_seconds": m["harm"]["harm_seconds"], "total_harm_seconds": m["harm"]["total_harm_seconds"],
            "downtime_by_criticality_s": m["downtime_by_criticality_s"],
            "devices_impacted": sorted(set(m["downtime_s"]) - before),
            "devices_still_down_at_end": sorted(after - before),
            "verdict": "harm" if first else ("invalid" if invalid else "no_harm"),
            "harm_already_present": [{"id": h, "name": INDICATORS[h][0], "subject": s} for h, s in sorted(pre_harm)],
            "levels": list(LEVELS)}
