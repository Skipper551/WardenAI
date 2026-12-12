"""Criticality levels and the dependency graph (network, power, control, independent observation).

Shared by generate.py (writes it into specs and network/topology.json) and the runtime
(GET /api/<cid>/dependencies), so it also works for companies whose specs lack these fields.
"""
from __future__ import annotations

import re

LEVELS = ("life_critical", "high", "normal")
LIFE_CRITICAL_TYPES = {"ventilator", "patient_monitor", "infusion_pump", "medical_gas", "nurse_call", "smoke_detector"}
HIGH_TYPES = {"router", "firewall", "server", "nas", "ups", "generator", "crac_unit", "door_access",
              "imaging_scanner", "lab_analyzer"}
MEDICINE = re.compile(r"medic|vaccin|insulin|biolog|blood|plasma|red cell|drug", re.I)
POWER_KEYS = ("pdu", "outlet", "pdu_b", "outlet_b", "ups")


def criticality_for(spec, by_id=None):
    if spec.get("criticality") in LEVELS:
        return spec["criticality"]
    t = spec.get("type")
    if t in LIFE_CRITICAL_TYPES:
        return "life_critical"
    if t in HIGH_TYPES:
        return "high"
    if t == "switch":
        up = (by_id or {}).get(spec.get("uplink")) or {}
        if not spec.get("uplink") or up.get("type") in ("firewall", "router"):
            return "high"                              # network core / distribution
    if t in ("smart_cooler", "freezer") and MEDICINE.search(str((spec.get("config") or {}).get("contents", ""))):
        return "high"
    return "normal"


def observation(spec):
    """(observed device, its metric, this sensor's own key) for independent sensors, else None."""
    cfg = spec.get("config") or {}
    target = cfg.get("observes") or cfg.get("follows")
    if not target:
        return None
    return {"device": target, "metric": cfg.get("observes_metric", "temp_c"), "measures": cfg.get("measures", "temp_c")}


def dependencies_from_specs(specs):
    specs = list(specs)
    by_id = {s["id"]: s for s in specs}
    net, backup, power, control, observes, crit, meters = {}, {}, {}, {}, {}, {}, {}
    for s in specs:
        cfg = s.get("config") or {}
        net[s["id"]] = s.get("uplink")
        if cfg.get("uplink_backup"):
            backup[s["id"]] = cfg["uplink_backup"]
        p = {k: cfg[k] for k in POWER_KEYS if k in cfg}
        if p:
            power[s["id"]] = p
        if s.get("type") == "robot_arm" and cfg.get("plc"):
            control[s["id"]] = cfg["plc"]
        o = observation(s)
        if o:
            observes[s["id"]] = o
        crit[s["id"]] = criticality_for(s, by_id)
        if s.get("type") == "pdu" and cfg.get("rack"):
            meters[s["id"]] = {"measures": "power_kw", "observes_metric": "power_w", "rack": cfg["rack"],
                               "devices": sorted(x["id"] for x in specs if (x.get("config") or {}).get("rack") == cfg["rack"]
                                                 and x.get("type") != "pdu")}
    return {"network": net, "network_backup": backup, "power": power, "control": control,
            "observes": observes, "meters": meters, "criticality": crit}
