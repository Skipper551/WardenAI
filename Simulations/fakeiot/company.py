"""A simulated company: loads its device files, runs the simulation loop, logs events and telemetry."""
from __future__ import annotations

import json
import math
import random
import re
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from .devices import create

MONTHLY_MEAN_C = [-1, 0, 4, 9, 14, 17, 19, 19, 14, 9, 4, 0]   # rough central-European climate


def _hour(now):
    return now.hour + now.minute / 60


def occupancy_for(schedule, now):
    h, wd = _hour(now), now.weekday()
    if schedule == "24x7":                       # hospital: busy all the time, busier in the day
        return 0.55 + 0.4 * max(0.0, math.sin((h - 6) / 16 * math.pi)) if 6 <= h <= 22 else 0.45
    if schedule == "shifts":                     # engineering: two shifts 6-22 on weekdays
        if wd >= 5:
            return 0.25 if wd == 5 and 7 <= h < 15 else 0.03
        return 0.9 if 6 <= h < 22 else 0.05
    # office
    if wd >= 5:
        return 0.03
    if h < 7 or h >= 19:
        return 0.02
    if h < 9:
        return 0.1 + 0.45 * (h - 7)
    if 12 <= h < 13:
        return 0.75
    if h >= 16.5:
        return max(0.05, 1.0 - (h - 16.5) * 0.4)
    return 1.0


class Company:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.id = self.folder.name
        self.info = json.loads((self.folder / "company.json").read_text(encoding="utf-8"))
        self.name = self.info["name"]
        self.people = self.info.get("people", [])
        self.lock = threading.RLock()
        self.events = deque(maxlen=500)
        self.logs_dir = self.folder / "logs"
        self.state_dir = self.folder / "state"
        self.output_dir = self.folder / "output"
        for d in (self.logs_dir, self.state_dir, self.output_dir):
            d.mkdir(exist_ok=True)
        self.chaos = float(self.info.get("chaos", 3))
        self.devices = {}
        for f in sorted((self.folder / "devices").glob("*.json")):
            spec = json.loads(f.read_text(encoding="utf-8"))
            self.devices[spec["id"]] = create(spec, self)
        self.size = len(self.devices)
        self.children = {}
        for d in self.devices.values():
            up = d.spec.get("uplink")
            if up in self.devices:
                self.children.setdefault(up, []).append(d)
        self._restore()
        self.outage_until = 0.0
        self._env = {"it_load_kw": 5.0, "crac_ok": 1, "generator_running": False}
        self._day = datetime.now().date()
        self._last_telemetry = 0.0
        self._last_snapshot = 0.0
        self.started = time.time()
        self.console_port = None
        self.log_event(None, "info", f"Simulation started with {self.size} devices")

    # --------------------------------------------------------------- logging
    def log_event(self, device, severity, message):
        now = datetime.now()
        ev = {"ts": time.time(), "time": now.strftime("%Y-%m-%d %H:%M:%S"), "severity": severity,
              "device_id": device.id if device else None, "device_name": device.name if device else self.name,
              "message": message}
        self.events.append(ev)
        try:
            with open(self.logs_dir / "events.log", "a", encoding="utf-8") as f:
                f.write(f"{ev['time']} {severity.upper():<8} [{ev['device_id'] or 'SITE'}] {ev['device_name']}: {message}\n")
        except OSError:
            pass

    def write_output(self, device, title, ext, content):
        """Save something a device 'produced' (printed page, label, uploaded program) to output/<device-id>/."""
        d = self.output_dir / device.id
        d.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", title)[:60] or "file"
        path = d / f"{datetime.now():%Y%m%d-%H%M%S}_{safe}.{ext}"
        path.write_text(content, encoding="utf-8")
        return str(path.relative_to(self.folder.parent))

    # ------------------------------------------------------------ simulation
    def build_env(self, now):
        sched = self.info.get("schedule", "office")
        occ = occupancy_for(sched, now)
        outdoor = MONTHLY_MEAN_C[now.month - 1] + 4 * math.sin((_hour(now) - 9) / 24 * 2 * math.pi)
        new_day = now.date() != self._day
        self._day = now.date()
        outage = time.time() < self.outage_until
        gen = self._env.get("generator_running", False)
        cracs = [d for d in self.devices.values() if d.TYPE == "crac_unit"]
        if cracs:
            ok = [c for c in cracs if c.status not in ("critical", "offline")]
            supply = sum(c.state["supply_c"] for c in ok) / len(ok) if ok else 30.0
            inlet = supply + 2 + (1 - len(ok) / len(cracs)) * 10
        else:
            ok, inlet = [], self.info.get("server_room_c", 23.0)
        return {"now": now, "occupancy": occ, "activity": occ, "outdoor_c": outdoor,
                "indoor_c": self.info.get("indoor_c", 21.0), "inlet_c": inlet, "chaos": self.chaos,
                "new_day": new_day, "outage": outage, "mains_ok": (not outage) or gen,
                "it_load_kw": self._env["it_load_kw"], "crac_ok": max(1, len(ok)),
                "air_pressure_bar": self._env.get("air_pressure_bar", 6.5)}

    def tick(self, dt):
        with self.lock:
            now = datetime.now()
            if self.chaos > 0 and self.outage_until < time.time() and \
                    random.random() < self.info.get("outage_rate_h", 0.02) * self.chaos * dt / 3600:
                self.start_outage()
            elif self.outage_until and time.time() >= self.outage_until:
                self.outage_until = 0.0
                self.log_event(None, "info", "Utility power restored")
            env = self.build_env(now)
            for d in self.devices.values():
                try:
                    d.tick(dt, env)
                except Exception as e:  # a bug in one device must not stop the company
                    self.log_event(d, "critical", f"Simulator error: {e!r}")
            self._update_reachability()
            self._env["it_load_kw"] = sum(d.state.get("power_w", 0) for d in self.devices.values()
                                          if d.CATEGORY in ("Servers", "Network")) / 1000
            self._env["generator_running"] = any(d.state.get("running") for d in self.devices.values() if d.TYPE == "generator")
            comps = [d for d in self.devices.values() if d.TYPE == "air_compressor"]
            if comps:
                self._env["air_pressure_bar"] = max(c.state["pressure_bar"] for c in comps)

    def _update_reachability(self):
        memo = {}

        def ok(dev, depth=0):
            if dev.id in memo:
                return memo[dev.id]
            up = self.devices.get(dev.spec.get("uplink"))
            if up is None or depth > 20:
                res = True
            else:
                res = up.status not in ("offline", "rebooting") and ok(up, depth + 1)
            memo[dev.id] = res
            return res

        for d in self.devices.values():
            d.reachable = True
        for d in self.devices.values():
            d.reachable = ok(d)

    def start_outage(self, seconds=None):
        secs = seconds or random.uniform(45, 180)
        self.outage_until = time.time() + secs
        self.log_event(None, "critical", f"UTILITY POWER FAILURE - site on UPS/generator (expected {secs:.0f} s)")
        return secs

    def run(self, stop: threading.Event):
        last = time.time()
        while not stop.is_set():
            now = time.time()
            self.tick(min(5.0, now - last))
            last = now
            if now - self._last_snapshot > 15:
                self._last_snapshot = now
                self.save_snapshot()
            if now - self._last_telemetry > self.info.get("telemetry_interval_s", 300):
                self._last_telemetry = now
                self.write_telemetry()
            stop.wait(1.0)
        self.save_snapshot()
        self.log_event(None, "info", "Simulation stopped")

    # ----------------------------------------------------------- persistence
    def save_snapshot(self):
        with self.lock:
            data = {"saved": datetime.now().isoformat(timespec="seconds"), "company": self.name,
                    "devices": {i: {"status": d.status, "state": d.to_dict(full=True)["state"],
                                    "alerts": [a["message"] for a in d.alerts()]} for i, d in self.devices.items()}}
        tmp = self.state_dir / "snapshot.json.tmp"
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        tmp.replace(self.state_dir / "snapshot.json")

    def _restore(self):
        p = self.state_dir / "snapshot.json"
        if not p.exists():
            return
        try:
            saved = json.loads(p.read_text(encoding="utf-8"))["devices"]
        except (ValueError, KeyError, OSError):
            return
        for i, d in self.devices.items():
            st = (saved.get(i) or {}).get("state") or {}
            for k, v in st.items():
                if k in d.state and type(v) is type(d.state[k]) and not isinstance(v, (dict, list)):
                    d.state[k] = v

    def write_telemetry(self):
        with self.lock:
            lines = [json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "id": d.id, "type": d.TYPE,
                                 "status": d.status, **{k: v for k, v in d.to_dict(full=True)["state"].items()
                                                        if isinstance(v, (int, float, str, bool)) or v is None}},
                                ensure_ascii=False) for d in self.devices.values()]
        with open(self.logs_dir / f"telemetry-{datetime.now():%Y-%m-%d}.jsonl", "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    # -------------------------------------------------------------- summary
    def summary(self):
        with self.lock:
            by_status, by_cat = {}, {}
            alerts = 0
            power = 0.0
            for d in self.devices.values():
                st = d.status
                by_status[st] = by_status.get(st, 0) + 1
                by_cat.setdefault(d.CATEGORY, {"total": 0, "problems": 0})
                by_cat[d.CATEGORY]["total"] += 1
                if st in ("warning", "critical", "offline", "unreachable"):
                    by_cat[d.CATEGORY]["problems"] += 1
                alerts += len(d.faults) + len(d.checks_active)
                power += d.state.get("power_w", 0) or 0
            return {"id": self.id, "name": self.name, "industry": self.info.get("industry"),
                    "tagline": self.info.get("tagline"), "city": self.info.get("address", {}).get("city"),
                    "devices": self.size, "by_status": by_status, "by_category": by_cat, "active_alerts": alerts,
                    "chaos": self.chaos, "console_port": self.console_port, "power_outage": time.time() < self.outage_until,
                    "outage_left_s": max(0, int(self.outage_until - time.time())),
                    "uptime_s": int(time.time() - self.started)}
