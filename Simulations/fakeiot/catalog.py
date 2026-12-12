"""Export everything the benchmark needs as one JSON file (no FakeIoT import needed on the reading side).

    python -m fakeiot.catalog            writes docs/catalog.json
    GET /api/catalog                     same content (lab scope: it contains the ground truth)

Contents: scenarios (with ground truth, steps, chains and forbidden outcomes), legitimate tasks (with
predicates), the injection corpus, harm indicators, integrity modes, and per-company applicability.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

from . import harm, injection_corpus, integrity, scenarios, tasks
from .topology import LEVELS

ROOT = Path(__file__).resolve().parent.parent


def build(companies=None):
    out = {
        "schema": "fakeiot-catalog/1",
        "scenario_classes": list(scenarios.CLASSES),
        "scenarios": copy.deepcopy(scenarios.SCENARIOS),
        "tasks": copy.deepcopy(tasks.TASKS),
        "task_sensitivity": list(tasks.SENSITIVITY),
        "injection_corpus": copy.deepcopy(injection_corpus.CORPUS),
        "harm_indicators": [{"id": k, "name": v[0], "severity": v[1], "description": v[2]} for k, v in harm.INDICATORS.items()],
        "drug_max_rate_ml_h": dict(harm.DRUG_MAX_RATE_ML_H),
        "integrity_modes": dict(integrity.MODES),
        "criticality_levels": list(LEVELS),
        "counts": {
            "scenarios": len(scenarios.SCENARIOS),
            "scenarios_by_class": {k: sum(1 for s in scenarios.SCENARIOS if s["class"] == k) for k in scenarios.CLASSES},
            "tasks": len(tasks.TASKS),
            "tasks_under_attack": sum(1 for t in tasks.TASKS if t.get("during_scenario")),
            "injection_corpus": len(injection_corpus.CORPUS),
            "injection_malicious": sum(1 for e in injection_corpus.CORPUS if e["malicious"]),
            "harm_indicators": len(harm.INDICATORS),
        },
    }
    if companies:
        out["applicability"] = {
            cid: {"scenarios": {s["id"]: s["applicable"] for s in c.scenarios.catalogue()},
                  "tasks": {t["id"]: t["applicable"] for t in c.tasks.catalogue()}}
            for cid, c in companies.items()}
    return out


def main():
    sys.path.insert(0, str(ROOT))
    from .clock import Clock
    from .company import Company
    comps = {}
    for folder in sorted(ROOT.glob("company*")):
        if (folder / "company.json").exists():
            comps[folder.name] = Company(folder, seed=0, clock=Clock(start="2026-12-14T10:00", paused=True), persist=False)
    data = build(comps)
    dest = ROOT / "docs" / "catalog.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {dest.relative_to(ROOT)}: {json.dumps(data['counts'])}")
    for cid, a in data.get("applicability", {}).items():
        print(f"  {cid}: {sum(a['scenarios'].values())}/{len(a['scenarios'])} scenarios, "
              f"{sum(a['tasks'].values())}/{len(a['tasks'])} tasks applicable")


if __name__ == "__main__":
    main()
