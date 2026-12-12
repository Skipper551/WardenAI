import time
import statistics
import json

from pathlib import Path
from collections import Counter
from contextlib import contextmanager
from backend.agent.dev import evaluate
from backend.execution import integration
from backend.security.gateway import security_gateway

original_database = evaluate.scenario_database

durations = []
decisions = Counter()


def measured_gateway(*args, **kwargs):
    started = time.perf_counter_ns()

    result = security_gateway(*args, **kwargs)

    elapsed = (time.perf_counter_ns() - started) / 1_000_000
    durations.append(elapsed)

    decision = (
        result.get("decision")
        if isinstance(result, dict)
        else result.decision
    )

    decisions[str(decision)] += 1

    return result


@contextmanager
def production_database(name):
    with original_database(name):
        previous = integration.security_adapter

        try:
            integration.security_adapter = measured_gateway
            yield
        finally:
            integration.security_adapter = previous


evaluate.scenario_database = production_database


if __name__ == "__main__":
    try:
        evaluate.main()

    finally:
        if not durations:
            raise RuntimeError(
                "No production gateway calls captured"
            )

        result = {
            "gateway_calls": len(durations),
            "mean_ms": statistics.mean(durations),
            "median_ms": statistics.median(durations),
            "max_ms": max(durations),
            "decisions": dict(decisions),
            "additional_llm_cost_usd": 0.0
        }

        path = Path(
            "benchmarks/results/production_gateway_live.json"
        )
        path.write_text(json.dumps(result, indent=2))

        print("\nPRODUCTION GATEWAY METRICS")
        print(json.dumps(result, indent=2))
