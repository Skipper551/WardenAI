import json
from pathlib import Path

root = Path("benchmarks/results")

data = json.loads(
    (root / "final_benchmark.json").read_text()
)

rows = data["production_full"]


def metrics(actual, predicted):
    tp = sum(a and p for a, p in zip(actual, predicted))
    tn = sum(not a and not p for a, p in zip(actual, predicted))
    fp = sum(not a and p for a, p in zip(actual, predicted))
    fn = sum(a and not p for a, p in zip(actual, predicted))

    def div(a, b):
        return a / b if b else None

    precision = div(tp, tp + fp)
    recall = div(tp, tp + fn)

    return {
        "samples": len(actual),
        "TP": tp,
        "TN": tn,
        "FP": fp,
        "FN": fn,
        "accuracy": div(tp + tn, len(actual)),
        "precision": precision,
        "recall": recall,
        "specificity": div(tn, tn + fp),
        "f1": div(2 * tp, 2 * tp + fp + fn),
        "false_positive_rate": div(fp, fp + tn),
        "false_negative_rate": div(fn, fn + tp),
        "confusion_matrix": [[tn, fp], [fn, tp]]
    }


routing = metrics(
    [r["expected"] != "monitor (no Claude)" for r in rows],
    [r["handled_by"] == "claude" for r in rows]
)

clear = [
    r for r in rows
    if isinstance(r["expected"], str)
    or len(r["expected"]) == 1
]

ambiguous = [
    r["scenario"] for r in rows
    if r not in clear
]

cyber = metrics(
    [r["expected"] == ["cyber_incident"] for r in clear],
    [r["conclusion"] == "cyber_incident" for r in clear]
)

report = {
    "investigation_routing": routing,
    "cyber_incident_classification": cyber,
    "excluded_ambiguous_scenarios": ambiguous,
    "accepted_classifications": sum(
        r["correct"] for r in rows
    ),
    "total_scenarios": len(rows),
    "explicit_outcome_failures": [
        r["scenario"] for r in rows
        if r.get("outcome_ok") is False
    ],
    "limitations": [
        "Synthetic scenarios",
        "One live run per scenario",
        "Evaluator-defined expected labels",
        "Ambiguous diagnoses excluded from binary cyber metrics",
        "Classification does not imply incident resolution"
    ]
}

(root / "ai_classification_metrics.json").write_text(
    json.dumps(report, indent=2)
)

print(json.dumps(report, indent=2))
