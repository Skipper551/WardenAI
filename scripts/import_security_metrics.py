import re
from pathlib import Path
from backend.database import initialize, connect
from backend.execution.service import put

green = Path("evidence/green-run.txt").read_text()
red = Path("evidence/red-run.txt").read_text()

green = re.sub(r'\x1b\[[0-9;]*m', '', green)
red = re.sub(r'\x1b\[[0-9;]*m', '', red)

assert re.search(r'Tests\s+15 passed', green)
assert re.search(r'Tests\s+15 failed', red)
assert "ASSERTION_FAILED" in red

results = []

for rule in ("N1", "N2", "N4"):
    for enabled in (True, False):
        log = green if enabled else red
        pattern = rf"^\s*{'✓' if enabled else '×'}\s+\|default\|\s+tests/security\.e2e\.ts\s+>\s+{rule}:"
        matches = re.findall(
            pattern + r"[^\n]*",
            log, re.M
        )
        repetitions = set()
        for match in matches:
            repeat = re.search(r"repeat #(\d+)", match)
            repetitions.add(int(repeat.group(1)) if repeat else 0)
        assert repetitions == set(range(5)), (rule, enabled, repetitions)
        count = len(repetitions)
        assert count == 5, (rule, enabled, count)

        results.append({
            "id": f"{rule}-{'on' if enabled else 'off'}",
            "rule_id": rule,
            "safeguard": "ON" if enabled else "OFF",
            "trials": count,
            "passed": count if enabled else 0,
            "failed": 0 if enabled else count,
            "scope": "Scripted synthetic executor"
        })

initialize()

with connect() as db:
    for result in results:
        put(db, "metrics", result)

print("Imported", len(results), "verified result summaries")
