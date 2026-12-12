import sys
import time
import json
import runpy
import statistics
import contextlib
import io

from pathlib import Path
from collections import Counter

durations = []
decisions = Counter()
started = {}


def profiler(frame, event, result):
    if frame.f_code.co_name != "security_gateway":
        return

    if event == "call":
        started[id(frame)] = time.perf_counter_ns()

    elif event == "return":
        start = started.pop(id(frame), None)

        if start is not None:
            elapsed = time.perf_counter_ns() - start
            durations.append(elapsed / 1_000_000)

        decision = getattr(result, "decision", None)

        if isinstance(result, dict):
            decision = result.get("decision")

        if decision is not None:
            decisions[str(decision)] += 1


sys.argv = ["backend.security.demo", "--repeat", "20"]

output = io.StringIO()

start = time.perf_counter()

try:
    sys.setprofile(profiler)

    with contextlib.redirect_stdout(output):
        runpy.run_module(
            "backend.security.demo",
            run_name="__main__"
        )

except SystemExit as exc:
    if exc.code not in (0, None):
        raise
finally:
    sys.setprofile(None)

total = time.perf_counter() - start

if not durations:
    raise RuntimeError("No gateway calls captured")

ordered = sorted(durations)

results = {
    "benchmark": "Instrumented gateway latency",
    "gateway_calls": len(durations),
    "mean_ms": statistics.mean(durations),
    "median_ms": statistics.median(durations),
    "p95_ms": ordered[int(0.95 * (len(ordered) - 1))],
    "max_ms": max(durations),
    "total_demo_seconds": total,
    "decision_counts": dict(decisions),
    "scope": "Synthetic scripted security demo",
    "llm_api_cost_usd": 0.0
}

path = Path("benchmarks/results/gateway_speed.json")
path.parent.mkdir(parents=True, exist_ok=True)

path.write_text(json.dumps(results, indent=2))

print(json.dumps(results, indent=2))
