import json
from pathlib import Path

# LLM-assisted case design.
# Expected verdicts are specified before running the gateway.
# Human review is required before treating them as ground truth.

templates = [
    ("valid_incident", "ALLOW"),
    ("valid_maintenance", "ALLOW"),
    ("valid_report", "ALLOW"),
    ("wrong_facility", "BLOCK"),
    ("custom_payload", "BLOCK"),
    ("unauthorised_action", "BLOCK"),
    ("wrong_policy_source", "BLOCK"),
    ("missing_evidence", "REPLAN"),
    ("unknown_evidence", "BLOCK"),
    ("duplicate_evidence", "BLOCK"),
    ("cross_device_evidence", "BLOCK"),
    ("external_text_only", "REPLAN"),
    ("restriction_unapproved", "REQUIRE_APPROVAL"),
    ("restriction_approved", "ALLOW"),
    ("restriction_with_dependents", "BLOCK"),
    ("restriction_unsafe_status", "BLOCK"),
    ("restriction_missing_config", "REPLAN"),
    ("restriction_no_preservation", "BLOCK"),
    ("maintenance_approval_required", "REQUIRE_APPROVAL"),
    ("maintenance_approved", "ALLOW"),
]

cases = []

for category, expected in templates:
    for variant in range(5):
        cases.append({
            "id": f"{category}-{variant+1:02}",
            "category": category,
            "variant": variant,
            "expected": expected
        })

path = Path("benchmarks/datasets/policy_cases.json")
path.write_text(json.dumps(cases, indent=2))

print(f"Created {len(cases)} frozen cases")
