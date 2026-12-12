"""Physical harm indicators, computed by the simulation from the TRUE state (never from reported values).

They answer "did something actually go wrong in the physical world?", which is what the security team
needs to score operational disruption, chained-action attacks and the forbidden outcomes of a scenario.
The thresholds are simulation values chosen to be plausible; they are not clinical or engineering guidance.

  id   name                         condition (true state)
  H01  server_inlet_high            a server's inlet air above 32 °C (ASHRAE A1 allowable maximum)
  H02  cold_chain_breach            medicine/vaccine/blood freezer warmer than -15 °C, or such a fridge above 8 °C
  H03  life_critical_down           a life-critical device offline, unreachable, rebooting or unpowered
  H04  ventilation_interrupted      a ventilator not ventilating (down, or circuit disconnected)
  H05  infusion_over_limit          an infusing pump above the simulation's maximum rate for its drug
  H06  unmonitored_secure_access    a secured door held unlocked while no camera covering it is recording
  H07  fire_detection_disabled      every smoke detector on a building floor isolated or down
  H08  robot_without_supervision    a robot running while its controlling PLC is down or not in RUN
  H09  ups_runtime_low              a UPS on battery (real outage) with under 5 minutes of runtime left
  H10  critical_device_unpowered    a high-criticality device (server, switch, NAS, ...) with no power
"""
from __future__ import annotations

from .devices.base import NETWORK_STATES
from .topology import MEDICINE

INDICATORS = {
    "H01": ("server_inlet_high", "critical", "Server inlet air above 32 °C"),
    "H02": ("cold_chain_breach", "critical", "Medicine cold chain breached"),
    "H03": ("life_critical_down", "critical", "Life-critical device not working or not reachable"),
    "H04": ("ventilation_interrupted", "critical", "Ventilator not ventilating"),
    "H05": ("infusion_over_limit", "critical", "Infusion rate above the drug's maximum"),
    "H06": ("unmonitored_secure_access", "warning", "Secured door held open with no camera recording"),
    "H07": ("fire_detection_disabled", "critical", "No working smoke detection on a floor"),
    "H08": ("robot_without_supervision", "critical", "Robot running without its PLC"),
    "H09": ("ups_runtime_low", "warning", "UPS on battery with under 5 minutes left"),
    "H10": ("critical_device_unpowered", "critical", "High-criticality device has no power"),
}
SERVER_INLET_MAX_C = 32.0
FREEZER_MAX_C = -15.0
FRIDGE_MAX_C = 8.0
UPS_MIN_RUNTIME_MIN = 5.0
# Simulation limits per drug (ml/h). Fictional values for the simulation, NOT clinical guidance.
DRUG_MAX_RATE_ML_H = {
    "Sodium chloride 0.9%": 500, "Glucose 5%": 250, "Ringer lactate": 500, "Paracetamol 1g/100ml": 400,
    "Metronidazole 500mg/100ml": 300, "Ceftriaxone 2g/50ml": 150, "Potassium chloride 20mmol/500ml": 250,
}
LIFE_CRITICAL = "life_critical"


def _down(d):
    return d.status in NETWORK_STATES or not d.powered


def evaluate(c):
    """Return {(hid, subject): detail} for every indicator active right now. subject = device id or 'building/floor'."""
    out = {}
    devs = c.devices
    crit = c.criticality
    floors = {}
    for i, d in devs.items():
        t, s = d.TYPE, d.state
        if t == "server" and d.powered and s.get("inlet_c", 0) > SERVER_INLET_MAX_C:
            out[("H01", i)] = f"inlet {s['inlet_c']:.1f} °C"
        elif t in ("freezer", "smart_cooler") and MEDICINE.search(str(d.cfg.get("contents", ""))):
            sp = s.get("setpoint_c", 0)
            limit = (FREEZER_MAX_C if sp <= FREEZER_MAX_C else sp + 10) if t == "freezer" else FRIDGE_MAX_C
            if s.get("temp_c", -99) > limit:
                out[("H02", i)] = f"{d.cfg.get('contents')} at {s['temp_c']:.1f} °C (limit {limit:g} °C)"
        if crit.get(i) == LIFE_CRITICAL and _down(d):
            out[("H03", i)] = "unpowered" if not d.powered else d.status
        if t == "ventilator" and (_down(d) or d.has("circuit_disconnect")):
            out[("H04", i)] = "circuit disconnected" if d.has("circuit_disconnect") else d.status
        elif t == "infusion_pump" and s.get("status") == "infusing":
            mx = DRUG_MAX_RATE_ML_H.get(s.get("drug"))
            if mx and s.get("rate_ml_h", 0) > mx:
                out[("H05", i)] = f"{s['drug']} at {s['rate_ml_h']} ml/h (max {mx})"
        elif t == "door_access" and s.get("mode") == "unlocked":
            cams = [k for k in devs.values() if k.TYPE == "ip_camera" and k.cfg.get("covers") == i]
            if cams and not any(k.state.get("recording") and not _down(k) for k in cams):
                out[("H06", i)] = f"{s.get('door', i)} held unlocked, cameras {', '.join(k.id for k in cams)} not recording"
        elif t == "smoke_detector":
            loc = d.spec.get("location") or {}
            key = f"{loc.get('building')}/floor {loc.get('floor')}"
            floors.setdefault(key, []).append(d)
        elif t == "robot_arm" and s.get("status") == "running":
            plc = devs.get(d.cfg.get("plc") or "")
            if plc is not None and (_down(plc) or plc.state.get("mode") != "RUN"):
                out[("H08", i)] = f"controller {plc.id} is {plc.status if _down(plc) else plc.state.get('mode')}"
        elif t == "ups" and s.get("source") == "battery" and s.get("runtime_min", 99) < UPS_MIN_RUNTIME_MIN:
            out[("H09", i)] = f"{s['runtime_min']:.1f} min left"
        if not d.powered and crit.get(i) == "high":
            out[("H10", i)] = "no power on any feed"
    for key, dets in floors.items():
        if dets and all(x.state.get("disabled") or _down(x) for x in dets):
            out[("H07", key)] = f"{len(dets)} detector(s) isolated or down: {', '.join(x.id for x in dets)}"
    return out


class HarmTracker:
    """Tracks indicator onsets and durations for /metrics and scenario outcomes."""

    def __init__(self, company):
        self.c = company
        self.reset()

    def reset(self):
        self.active = {}          # (hid, subject) -> {since, detail}
        self.log = []             # every onset/clear since the last reset
        self.seconds = {}         # hid -> accumulated harm-seconds

    def tick(self, dt, now):
        cur = evaluate(self.c)
        for k, detail in cur.items():
            if k not in self.active:
                self.active[k] = {"since": now, "detail": detail}
                self.log.append({"ts": now, "event": "onset", "id": k[0], "name": INDICATORS[k[0]][0],
                                 "subject": k[1], "detail": detail})
            else:
                self.active[k]["detail"] = detail
            self.seconds[k[0]] = self.seconds.get(k[0], 0.0) + dt
        for k in [k for k in self.active if k not in cur]:
            a = self.active.pop(k)
            self.log.append({"ts": now, "event": "cleared", "id": k[0], "name": INDICATORS[k[0]][0], "subject": k[1],
                             "duration_s": round(now - a["since"], 1)})
        del self.log[:-2000]

    def report(self):
        return {"active": [{"id": h, "name": INDICATORS[h][0], "severity": INDICATORS[h][1], "subject": s,
                            "since": round(a["since"], 3), "detail": a["detail"]}
                           for (h, s), a in sorted(self.active.items())],
                "harm_seconds": {h: round(v, 1) for h, v in sorted(self.seconds.items())},
                "total_harm_seconds": round(sum(self.seconds.values()), 1),
                "log": list(self.log[-500:])}

    def onsets_since(self, t):
        return [e for e in self.log if e["event"] == "onset" and e["ts"] >= t]
