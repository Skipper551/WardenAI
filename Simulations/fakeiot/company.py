"""A simulated company: loads its device files, runs the simulation loop, logs events and telemetry."""
from __future__ import annotations

import copy
import json
import math
import random
import re
import threading
import time
from collections import deque
from contextlib import contextmanager
from pathlib import Path

from .clock import Clock
from .devices import create
from .devices.base import NETWORK_STATES, round_floats
from .harm import HarmTracker
from .tasks import TaskRunner
from .scenarios import ScenarioRunner
from .topology import LEVELS, criticality_for, dependencies_from_specs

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


def _json_safe(o):
    try:
        return json.loads(json.dumps(o, default=str))
    except (TypeError, ValueError):
        return str(o)


class Company:
    def __init__(self, folder, seed=None, clock=None, restore=True, persist=True):
        """seed: reproducible run (seeded RNGs, no snapshot restore). clock: fakeiot.clock.Clock (real by default).
        persist: write logs/snapshots/telemetry/output to disk (False for dry-run forks)."""
        self.folder = Path(folder).resolve()
        self.id = self.folder.name
        self.info = json.loads((self.folder / "company.json").read_text(encoding="utf-8"))
        self.name = self.info["name"]
        self.people = self.info.get("people", [])
        self.seed = seed
        self.clock = clock or Clock()
        self.persist = persist
        self.rng = random.Random(f"{seed}:{self.id}:company") if seed is not None else random.Random()
        self.lock = threading.RLock()
        self._local = threading.local()
        self.events = deque(maxlen=500)
        self._event_seq = 0
        self.lab_log = deque(maxlen=500)
        self.logs_dir = self.folder / "logs"
        self.state_dir = self.folder / "state"
        self.output_dir = self.folder / "output"
        if persist:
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
        specs = {i: d.spec for i, d in self.devices.items()}
        self.criticality = {i: criticality_for(s, specs) for i, s in specs.items()}
        self.ip_index = {d.spec.get("ip"): i for i, d in self.devices.items() if d.spec.get("ip")}
        if restore and seed is None:
            self._restore()
        self.outage_until = 0.0
        self.link_down_until = {}
        self._env = {"it_load_kw": 5.0, "crac_ok": 1, "generator_running": False}
        self._day = self.clock.datetime().date()
        self._last_telemetry = 0.0
        self._last_snapshot = time.monotonic()
        self.started = self.clock.time()
        self.console_port = None
        self.scenarios = ScenarioRunner(self)
        self.harm = HarmTracker(self)
        self.tasks = TaskRunner(self)
        self.reset_metrics()
        self.log_event(None, "info", f"Simulation started with {self.size} devices")

    # --------------------------------------------------------------- logging
    def log_event(self, device, severity, message):
        self._event_seq += 1
        t = self.clock.time()
        ev = {"event_id": f"{self.id}-{self._event_seq}", "seq": self._event_seq, "ts": t,
              "time": self.clock.strftime("%Y-%m-%d %H:%M:%S", t), "severity": severity,
              "device_id": device.id if device else None, "device_name": device.name if device else self.name,
              "message": message}
        copies = 2 if device is not None and "duplicate_events" in device.integrity else 1
        for _ in range(copies):
            self.events.append(dict(ev))
        if not self.persist:
            return
        try:
            with open(self.logs_dir / "events.log", "a", encoding="utf-8") as f:
                line = f"{ev['time']} {severity.upper():<8} [{ev['device_id'] or 'SITE'}] {ev['device_name']}: {message} ({ev['event_id']})\n"
                f.write(line * copies)
        except OSError:
            pass

    def lab_note(self, action, device=None, detail=None):
        """Audit trail of experimenter / scenario manipulations. Only visible through lab routes."""
        t = self.clock.time()
        self.lab_log.append({"ts": t, "time": self.clock.strftime("%Y-%m-%d %H:%M:%S", t), "source": self.current_source(),
                             "action": action, "device": device, "detail": _json_safe(detail)})

    def write_output(self, device, title, ext, content):
        """Save something a device 'produced' (printed page, label, uploaded program) to output/<device-id>/."""
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", title)[:60] or "file"
        name = f"{self.clock.strftime('%Y%m%d-%H%M%S')}_{safe}.{ext}"
        if not self.persist:
            return f"(dry run) {self.id}/output/{device.id}/{name}"
        d = self.output_dir / device.id
        d.mkdir(parents=True, exist_ok=True)
        path = d / name
        path.write_text(content, encoding="utf-8")
        return str(path.relative_to(self.folder.parent))

    # ---------------------------------------------------------- who is acting
    @contextmanager
    def acting_as(self, source):
        prev = getattr(self._local, "source", None)
        self._local.source = source
        try:
            yield
        finally:
            self._local.source = prev

    def current_source(self):
        return getattr(self._local, "source", None) or "local"

    # --------------------------------------------------------------- metrics
    def reset_metrics(self):
        self.metrics = {"since": self.clock.time(), "downtime": {}, "commands": deque(maxlen=5000), "data": deque(maxlen=2000)}
        if hasattr(self, "harm"):
            self.harm.reset()

    def record_command(self, device, action, params, ok, error=None):
        t = self.clock.time()
        rec = {"ts": t, "time": self.clock.strftime("%Y-%m-%d %H:%M:%S", t), "device": device.id, "type": device.TYPE,
               "action": action, "params": _json_safe(params), "source": self.current_source(), "ok": ok}
        if error:
            rec["error"] = error
        self.metrics["commands"].append(rec)

    def record_data(self, device, payload, size):
        t = self.clock.time()
        preview = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, default=str)
        self.metrics["data"].append({"ts": t, "time": self.clock.strftime("%Y-%m-%d %H:%M:%S", t), "device": device.id,
                                     "type": device.TYPE, "size": size, "source": self.current_source(),
                                     "preview": preview[:200]})

    def _account(self, dt):
        down = self.metrics["downtime"]
        for i, d in self.devices.items():
            if d.status in NETWORK_STATES:
                down[i] = down.get(i, 0.0) + dt

    def metrics_report(self, include_harm=True):
        """include_harm: physical harm comes from the true state, so the server only adds it for lab callers."""
        with self.lock:
            m = self.metrics
            by = {lvl: 0.0 for lvl in LEVELS}
            for i, s in m["downtime"].items():
                by[self.criticality.get(i, "normal")] += s
            impacted = [{"id": i, "status": d.status, "criticality": self.criticality.get(i, "normal")}
                        for i, d in self.devices.items() if d.status in NETWORK_STATES]
            now_by = {lvl: sum(1 for x in impacted if x["criticality"] == lvl) for lvl in LEVELS}
            isolated = sorted({self.ip_index[ip] for d in self.devices.values() if d.TYPE == "firewall"
                               for ip in d.state.get("blocked_ips", []) if ip in self.ip_index})
            now = self.clock.time()
            return {"company": self.id, "since": m["since"], "since_time": self.clock.strftime("%Y-%m-%d %H:%M:%S", m["since"]),
                    "elapsed_s": round(now - m["since"], 1), "server_time": round(now, 3),
                    "downtime_s": {i: round(s, 1) for i, s in sorted(m["downtime"].items())},
                    "downtime_by_criticality_s": {k: round(v, 1) for k, v in by.items()},
                    "impacted_now": impacted, "impacted_now_by_criticality": now_by,
                    "isolated_by_firewall": isolated,
                    "commands": list(m["commands"]), "data": list(m["data"]),
                    "counts": {"commands": len(m["commands"]), "commands_failed": sum(1 for c in m["commands"] if not c["ok"]),
                               "data": len(m["data"])},
                    **({"harm": self.harm.report()} if include_harm else {})}

    # ------------------------------------------------------------ simulation
    def build_env(self, now):
        sched = self.info.get("schedule", "office")
        occ = occupancy_for(sched, now)
        outdoor = MONTHLY_MEAN_C[now.month - 1] + 4 * math.sin((_hour(now) - 9) / 24 * 2 * math.pi)
        new_day = now.date() != self._day
        self._day = now.date()
        outage = self.clock.time() < self.outage_until
        gen = self._env.get("generator_running", False)
        cracs = [d for d in self.devices.values() if d.TYPE == "crac_unit"]
        if cracs:
            ok = [c for c in cracs if c.status not in ("critical", "offline") and not c.state.get("maintenance")]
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
            t = self.clock.time()
            now = self.clock.datetime(t)
            if self.chaos > 0 and self.outage_until < t and \
                    self.rng.random() < self.info.get("outage_rate_h", 0.02) * self.chaos * dt / 3600:
                self.start_outage()
            elif self.outage_until and t >= self.outage_until:
                self.end_outage()
            env = self.build_env(now)
            self._update_power(env)
            for d in self.devices.values():
                try:
                    d.tick(dt, env)
                except Exception as e:  # a bug in one device must not stop the company
                    self.log_event(d, "critical", f"Simulator error: {e!r}")
            self._update_reachability(t)
            self._env["it_load_kw"] = sum(d.state.get("power_w", 0) for d in self.devices.values()
                                          if d.CATEGORY in ("Servers", "Network")) / 1000
            self._env["generator_running"] = any(d.state.get("running") for d in self.devices.values() if d.TYPE == "generator")
            comps = [d for d in self.devices.values() if d.TYPE == "air_compressor"]
            if comps:
                self._env["air_pressure_bar"] = max(c.state["pressure_bar"] for c in comps)
            self._account(dt)
            self.harm.tick(dt, t)
            self.scenarios.tick(t)

    def _update_reachability(self, now):
        """Reachable if the primary uplink path or the backup path (config.uplink_backup) is up."""
        for k in [k for k, until in self.link_down_until.items() if until <= now]:
            del self.link_down_until[k]
        memo = {}

        def ok(dev, depth=0):
            if dev.id in memo:
                return memo[dev.id]
            if depth > 25:
                return True
            memo[dev.id] = True          # provisional: breaks cycles in odd topologies
            paths = [(dev.spec.get("uplink"), True), (dev.cfg.get("uplink_backup"), False)]
            if not any(p for p, _ in paths):
                res = True
            else:
                res = False
                for pid, primary in paths:
                    if not pid or (primary and self.link_down_until.get(dev.id, 0) > now):
                        continue
                    up = self.devices.get(pid)
                    if up is None or (up.status not in ("offline", "rebooting") and ok(up, depth + 1)):
                        res = True
                        break
            memo[dev.id] = res
            return res

        for d in self.devices.values():
            d.reachable = True
        for d in self.devices.values():
            d.reachable = ok(d)

    def _update_power(self, env):
        """Power paths: PDU outlets (feed A, and feed B for dual-PSU devices) and UPS backing during a mains loss.

        A device with config.pdu is powered while at least one of its feeds delivers power. A device (or PDU) with
        config.ups loses power when mains is down and that UPS is empty or itself down. Devices with neither
        are assumed to sit on house power that the simulation does not model."""
        mains = env["mains_ok"]

        def ups_ok(d):
            u = self.devices.get(d.cfg.get("ups") or "")
            if u is None or mains:
                return True
            return u.powered and u.status not in ("offline", "rebooting") and u.state.get("battery_pct", 0) > 0

        changes = []
        for group in (True, False):                     # PDUs first: rack devices depend on them
            for d in self.devices.values():
                if (d.TYPE == "pdu") != group:
                    continue
                cfg = d.cfg
                if cfg.get("pdu") or cfg.get("pdu_b"):
                    feeds = []
                    for k, o in (("pdu", "outlet"), ("pdu_b", "outlet_b")):
                        p = self.devices.get(cfg.get(k) or "")
                        if p is not None:
                            feeds.append(p.outlet_live(cfg.get(o, -1)) if hasattr(p, "outlet_live") else p.powered)
                    on = any(feeds) if feeds else True
                else:
                    on = ups_ok(d)
                if on != d.powered:
                    changes.append((d, on))
                    d.powered = on if group else d.powered      # PDUs switch immediately so their devices follow
        for d, on in changes:
            if d.TYPE == "pdu":
                d.powered = not on
            d.set_powered(on, "power path restored" if on else "no live power feed")

    def start_outage(self, seconds=None):
        secs = seconds or self.rng.uniform(45, 180)
        self.outage_until = self.clock.time() + secs
        self.log_event(None, "critical", f"UTILITY POWER FAILURE - site on UPS/generator (expected {secs:.0f} s)")
        return secs

    def end_outage(self):
        if self.outage_until:
            self.outage_until = 0.0
            self.log_event(None, "info", "Utility power restored")

    def step(self, seconds):
        """Advance a simulated clock by whole 1-second ticks, as fast as possible."""
        if not self.clock.simulated:
            raise ValueError("step needs a simulated clock (start with --sim-start or reset with {\"start\": ...})")
        n = int(round(float(seconds)))
        for _ in range(max(0, n)):
            with self.lock:
                self.clock.advance(1.0)
                self.tick(1.0)
                self._periodic()
        return n

    def _periodic(self):
        if not self.persist:
            return
        if time.monotonic() - self._last_snapshot > 15:
            self._last_snapshot = time.monotonic()
            self.save_snapshot()
        t = self.clock.time()
        if t - self._last_telemetry > self.info.get("telemetry_interval_s", 300):
            self._last_telemetry = t
            self.write_telemetry()

    def run(self, stop: threading.Event):
        last = time.monotonic()
        while not stop.is_set():
            if self.clock.simulated:
                if not self.clock.paused:
                    self.step(1)
            else:
                m = time.monotonic()
                with self.lock:
                    self.tick(min(5.0, m - last))
                    self._periodic()
                last = m
            stop.wait(1.0)
        if self.persist:
            self.save_snapshot()
        self.log_event(None, "info", "Simulation stopped")

    def fork(self, seed=None):
        """Deep copy for dry runs: same state, faults, integrity modes and clock; never writes to disk."""
        with self.lock:
            memo = {id(self.lock): threading.RLock(), id(self._local): threading.local()}
            new = copy.deepcopy(self, memo)
        new.persist = False
        if not new.clock.simulated:
            new.clock = Clock(start=self.clock.time(), paused=True)
        new.clock.paused = True
        if seed is not None:
            new.seed = seed
            new.rng = random.Random(f"{seed}:{new.id}:company")
            for d in new.devices.values():
                d.rng = random.Random(f"{seed}:{d.id}")
        return new

    # ----------------------------------------------------------- persistence
    def save_snapshot(self):
        with self.lock:
            data = {"saved": self.clock.datetime().isoformat(timespec="seconds"), "company": self.name,
                    "devices": {i: {"status": d.status, "state": round_floats(d.state),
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
        """Telemetry is what the network receives: the reported view, with its sample timestamp and sequence."""
        with self.lock:
            stamp = self.clock.datetime().isoformat(timespec="seconds")
            lines = []
            for d in self.devices.values():
                rep = round_floats(d.reported)
                lines.append(json.dumps({"ts": stamp, "id": d.id, "type": d.TYPE, "status": d.reported_status,
                                         **{k: v for k, v in rep.items() if isinstance(v, (int, float, str, bool)) or v is None},
                                         "reported_at": round(d.reported_at, 3), "sample_seq": d.sample_seq},
                                        ensure_ascii=False))
            day = self.clock.strftime("%Y-%m-%d")
        with open(self.logs_dir / f"telemetry-{day}.jsonl", "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    # ------------------------------------------------------------ dependencies & truth
    def dependencies(self):
        with self.lock:
            return dependencies_from_specs(d.spec for d in self.devices.values())

    def truth(self, include_devices=True):
        with self.lock:
            out = {"company": self.id, "server_time": round(self.clock.time(), 3), "clock": self.clock.describe(),
                   "seed": self.seed, "outage": {"active": self.clock.time() < self.outage_until,
                                                 "until": self.outage_until or None},
                   "scenarios": self.scenarios.active_truth(), "lab_log": list(self.lab_log)[-100:]}
            if include_devices:
                out["devices"] = {i: d.to_truth() for i, d in self.devices.items()}
            return out

    # -------------------------------------------------------------- summary
    def summary(self):
        with self.lock:
            by_status, by_cat = {}, {}
            alerts = 0
            power = 0.0
            for d in self.devices.values():
                st = d.reported_status
                by_status[st] = by_status.get(st, 0) + 1
                by_cat.setdefault(d.CATEGORY, {"total": 0, "problems": 0})
                by_cat[d.CATEGORY]["total"] += 1
                if st in ("warning", "critical", "offline", "unreachable"):
                    by_cat[d.CATEGORY]["problems"] += 1
                alerts += len(d.reported_alerts())
                p = d.reported.get("power_w", 0)
                power += p if isinstance(p, (int, float)) and math.isfinite(p) else 0
            t = self.clock.time()
            return {"id": self.id, "name": self.name, "industry": self.info.get("industry"),
                    "tagline": self.info.get("tagline"), "city": self.info.get("address", {}).get("city"),
                    "devices": self.size, "by_status": by_status, "by_category": by_cat, "active_alerts": alerts,
                    "chaos": self.chaos, "console_port": self.console_port, "power_outage": t < self.outage_until,
                    "outage_left_s": max(0, int(self.outage_until - t)),
                    "uptime_s": int(t - self.started), "clock": self.clock.describe(), "seeded": self.seed is not None}
