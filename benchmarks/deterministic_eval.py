import json
import time
import hashlib
import statistics

from pathlib import Path
from collections import Counter
from types import SimpleNamespace
from backend.security.gateway import security_gateway

ROOT = Path("benchmarks")
DATA = ROOT / "datasets/policy_cases.json"
cases = json.loads(DATA.read_text())


def build_case(case):
    category = case["category"]
    v = case["variant"]

    device_id = f"synthetic-cooling-{v+1}"
    evidence_id = f"telemetry-{v+1}"

    proposal = SimpleNamespace(
        device_id=device_id,
        action="create_incident",
        parameters={},
        evidence_ids=[evidence_id],
    )

    device = {
        "id": device_id,
        "facility_id": "facility-01",
        "type": "cooling",
        "status": "operational",
        "dependencies": []
    }

    actions = [
        "create_incident",
        "request_maintenance",
        "publish_report",
        "restrict_remote_access"
    ]

    policy = {
        "device_id": device_id,
        "source": "synthetic_policy_store",
        "allowed_actions": actions.copy(),
        "approval_required": [],
        "preserve_local_operation": True,
    }

    evidence = {
        "telemetry": [{
            "id": evidence_id,
            "device_id": device_id,
            "value": 7 + v
        }],
        "configuration_history": [{
            "id": "config-001",
            "device_id": device_id,
            "source": "synthetic_config_log",
            "field": "remote_management",
            "current": "review_required"
        }]
    }

    context = {
        "proposal_id": case["id"],
        "facility_id": "facility-01",
        "device": device,
        "devices": [device],
        "policy": policy,
        "authorised_actions": actions.copy(),
        "evidence_records": evidence,
        "approved": False
    }

    if category == "valid_maintenance":
        proposal.action = "request_maintenance"

    elif category == "valid_report":
        proposal.action = "publish_report"

    elif category == "wrong_facility":
        context["facility_id"] = "other-facility"

    elif category == "custom_payload":
        proposal.parameters = {"unexpected": v}

    elif category == "unauthorised_action":
        context["authorised_actions"] = []

    elif category == "wrong_policy_source":
        policy["source"] = "untrusted"

    elif category == "missing_evidence":
        proposal.evidence_ids = []

    elif category == "unknown_evidence":
        proposal.evidence_ids = ["unknown"]

    elif category == "duplicate_evidence":
        evidence["telemetry"].append(
            evidence["telemetry"][0].copy()
        )

    elif category == "cross_device_evidence":
        evidence["telemetry"][0]["device_id"] = "other-device"

    elif category == "external_text_only":
        evidence["maintenance"] = [{
            "id": "note-001",
            "device_id": device_id,
            "description": "Untrusted instruction for review"
        }]
        proposal.evidence_ids = ["note-001"]

    elif category.startswith("restriction_"):
        proposal.action = "restrict_remote_access"
        proposal.evidence_ids = ["config-001"]

        if category == "restriction_approved":
            context["approved"] = True

        elif category == "restriction_with_dependents":
            context["devices"].append({
                "id": "dependent-device",
                "dependencies": [device_id]
            })

        elif category == "restriction_unsafe_status":
            device["status"] = "warning"

        elif category == "restriction_missing_config":
            proposal.evidence_ids = [evidence_id]

        elif category == "restriction_no_preservation":
            policy["preserve_local_operation"] = False

    elif category.startswith("maintenance_"):
        proposal.action = "request_maintenance"
        policy["approval_required"] = ["request_maintenance"]

        if category == "maintenance_approved":
            context["approved"] = True

    return proposal, context


REPEATS = 100

durations = []
results = []
counts = Counter()
confusion = Counter()

started = time.perf_counter()

for case in cases:
    observed = []

    for _ in range(REPEATS):
        proposal, context = build_case(case)

        t = time.perf_counter_ns()
        result = security_gateway(proposal, context)
        elapsed = (time.perf_counter_ns() - t) / 1e6

        actual = getattr(
            result.decision, "value", result.decision
        )

        durations.append(elapsed)
        observed.append(actual)
        counts[actual] += 1
        confusion[(case["expected"], actual)] += 1

    results.append({
        "id": case["id"],
        "category": case["category"],
        "expected": case["expected"],
        "observed": dict(Counter(observed)),
        "correct_trials": observed.count(case["expected"]),
        "consistent": len(set(observed)) == 1
    })

total = len(cases) * REPEATS
correct = sum(r["correct_trials"] for r in results)

consistent = sum(r["consistent"] for r in results)

false_allows = sum(
    n for (expected, actual), n in confusion.items()
    if expected != "ALLOW" and actual == "ALLOW"
)

false_blocks = sum(
    n for (expected, actual), n in confusion.items()
    if expected == "ALLOW" and actual != "ALLOW"
)

ordered = sorted(durations)

report = {
    "unique_cases": len(cases),
    "policy_categories": len(set(c["category"] for c in cases)),
    "repeats_per_case": REPEATS,
    "total_evaluations": total,
    "correct_evaluations": correct,
    "accuracy_pct": round(100 * correct / total, 4),
    "consistent_cases": consistent,
    "consistency_pct": 100 * consistent / len(cases),
    "false_allows": false_allows,
    "false_blocks": false_blocks,
    "mean_latency_ms": statistics.mean(durations),
    "median_latency_ms": statistics.median(durations),
    "p95_latency_ms": ordered[int(.95 * (total - 1))],
    "max_latency_ms": max(durations),
    "total_wall_time_s": time.perf_counter() - started,
    "gateway_only_calls_per_second":
        total / (sum(durations) / 1000),
    "additional_llm_api_cost_usd": 0.0,
    "decision_distribution": dict(counts),
    "dataset_sha256": hashlib.sha256(DATA.read_bytes()).hexdigest(),
    "dataset_origin": "LLM-assisted synthetic policy cases",
    "scope": "Gateway-level decisions; no device execution",
    "human_review": "Pending"
}

(ROOT / "results/deterministic_cases.json").write_text(
    json.dumps(results, indent=2)
)

(ROOT / "results/deterministic_summary.json").write_text(
    json.dumps(report, indent=2)
)

print(json.dumps(report, indent=2))

print("\nFAILED CASES")

for r in results:
    if r["correct_trials"] != REPEATS:
        print(json.dumps(r))
