"""Base class for every simulated (fake) device.

A device is created from its JSON spec file (company*/devices/<id>.json).
Every tick the company calls ``tick(dt, env)``; the device updates its ``state`` dict (the true physical
state), may randomly develop faults (scaled by the company's "chaos" level), then publishes a
*reported* view - what its controller tells the network - and evaluates its own alarms (``checks()``)
against that reported view. Data-integrity modes (see fakeiot/integrity.py) make the two differ.
"""
from __future__ import annotations

import copy
import json
import math
import random
from collections import deque

from .. import integrity as integ
from .. import textfields

SEV_RANK = {"info": 0, "warning": 1, "critical": 2, "offline": 3}
NETWORK_STATES = ("rebooting", "offline", "unreachable")     # observed by the network itself, cannot be faked


class CommandError(Exception):
    """Raised when a command cannot be executed on a device."""


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def approach(v, target, rate, dt):
    """Move v exponentially towards target (rate = 1/seconds)."""
    return v + (target - v) * (1 - math.exp(-rate * dt))


def onoff(v, on="ON", off="off"):
    return on if v else off


# Fault presets shared by many device types
LINK_DOWN = {"rate": 0.06, "severity": "offline", "message": "No response - network link down", "auto": (20, 120)}
RADIO_LOST = {"rate": 0.06, "severity": "offline", "message": "Radio link lost - sensor stopped reporting", "auto": (30, 180)}


class Device:
    TYPE = "generic"
    CATEGORY = "Other"
    ICON = "📦"
    COMMANDS: dict = {}
    FAULTS: dict = {"link_down": LINK_DOWN}
    DAILY: tuple = ()          # state keys reset to 0 at midnight
    BOOT_SECONDS = (6, 15)
    OOB = False                # out-of-band management (can be rebooted while offline)
    DATA_HINT = '{"message": "hello device"}'   # example payload shown in the dashboard

    BASE_COMMANDS = {"ping": {"label": "Ping"}, "reboot": {"label": "Reboot"}}

    def __init__(self, spec: dict, company):
        self.spec = spec
        self.id = spec["id"]
        self.name = spec["name"]
        self.company = company
        self.cfg = dict(spec.get("config") or {})
        # deterministic initial state per device id; runtime randomness is seeded only when the company is
        self.rng = random.Random(self.id)
        self.state: dict = {}
        self.faults: dict = {}
        self.checks_active: dict = {}      # alarms of the device's own logic on the TRUE state
        self.checks_reported = self.checks_active   # same logic on the reported view (separate while manipulated)
        now = self.now()
        self.boot_ts = now - self.rng.uniform(2 * 3600, 45 * 86400)
        self.reboot_until = 0.0
        self.reachable = True
        self.powered = True            # False while every power path (PDU outlets / UPS) is dead
        self.standby = False
        self.inbox: list = []          # data payloads sent to this device
        self.integrity: dict = {}      # active data-manipulation modes (lab only)
        self.taints: list = []         # tainted external payloads delivered by scenarios (truth only)
        self._stale = None
        self._replay_faults = None
        self._history = deque(maxlen=integ.HISTORY_LEN)
        self._hist_last = -1e18
        self.sample_seq = 0
        self.reported_at = now
        self.init_state()
        textfields.init(self)
        self.reported = self._view = self.state
        seed = getattr(company, "seed", None)
        self.rng = random.Random(f"{seed}:{self.id}") if seed is not None else random.Random()

    # ----------------------------------------------------------- overridables
    def init_state(self):
        pass

    def update(self, dt: float, env: dict):
        pass

    def checks(self) -> list:
        """Return a list of (key, severity, message) for current threshold alerts."""
        return []

    def display(self) -> list:
        """Return [[label, value], ...] key metrics for the dashboard card."""
        return []

    def on_boot(self):
        pass

    def on_fault(self, name):
        pass

    def on_fault_cleared(self, name):
        pass

    def fault_message(self, name, fd):
        return fd["message"]

    # --------------------------------------------------------------- helpers
    def now(self):
        return self.company.clock.time()

    def r(self, a, b):
        return self.rng.uniform(a, b)

    def chance(self, per_hour, dt):
        return self.rng.random() < per_hour * dt / 3600.0

    def peer(self, dev_id):
        return self.company.devices.get(dev_id) if dev_id else None

    def log(self, severity, message):
        self.company.log_event(self, severity, message)

    def has(self, *faults):
        return any(f in self.faults for f in faults)

    # ------------------------------------------------------------ simulation
    def tick(self, dt, env):
        now = self.now()
        if self.integrity:
            self._expire_integrity(now)
        if not self.powered:                 # no power: nothing runs, the report stops (network sees offline)
            return
        if env.get("new_day"):
            for k in self.DAILY:
                if k in self.state:
                    self.state[k] = 0
        if self.reboot_until:
            if now < self.reboot_until:
                for c in self.checks_active.values():
                    c["seen"] = now
                if self.checks_reported is not self.checks_active:
                    for c in self.checks_reported.values():
                        c["seen"] = now
                return
            self.reboot_until = 0.0
            self.boot_ts = now
            self.on_boot()
            self.log("info", "Back online after reboot")
        for name, f in list(self.faults.items()):
            if f["clear_at"] and now >= f["clear_at"]:
                self.clear_fault(name, "recovered automatically")
        chaos = env.get("chaos", 1.0)
        if chaos > 0:
            for name, fd in self.FAULTS.items():
                if name not in self.faults and self.chance(fd.get("rate", 0.05) * chaos, dt):
                    self.raise_fault(name)
        self.update(dt, env)
        textfields.update(self, dt, env)
        self._record_history(now)
        self._publish(now)
        self._run_checks(now)

    def _run_checks(self, now):
        """Evaluate the device's alarm logic twice when its report is manipulated: on the truth (true status,
        never logged) and on the reported view (reported status; those alarms are what the network sees as events)."""
        if self._view is self.state:
            self.checks_reported = self.checks_active
            self._update_checks(self.checks_active, self.checks(), now, log=True)
            return
        if self.checks_reported is self.checks_active:
            self.checks_reported = copy.deepcopy(self.checks_active)
        try:
            true_checks = self.checks()
        except Exception:          # noqa: BLE001
            true_checks = []
        self._update_checks(self.checks_active, true_checks, now, log=False)
        self._update_checks(self.checks_reported, self._on_view(self.checks, list), now, log=True)

    def _update_checks(self, table, results, now, log):
        for key, sev, msg in results:
            old = table.get(key)
            if log and (old is None or SEV_RANK[sev] > SEV_RANK[old["severity"]]):
                self.log(sev, msg)
            table[key] = {"severity": sev, "message": msg, "seen": now, "since": old["since"] if old else now}
        for key, c in list(table.items()):
            if now - c["seen"] > 15:      # debounce so values hovering at a threshold don't spam
                del table[key]
                if log:
                    self.log("info", f"Cleared: {c['message']}")

    def _on_view(self, fn, fallback):
        """Run the device's own logic (checks/display) against the reported view instead of the truth."""
        if self._view is self.state:
            return fn()
        saved = self.state
        self.state = self._view
        try:
            return fn()
        except Exception:          # garbage in the reported data must not crash the controller
            return fallback()
        finally:
            self.state = saved

    # ------------------------------------------------------------ reported view
    def _history_entry(self, now):
        return (now, json.dumps(self.state, default=str), self._fault_alerts())

    def _record_history(self, now):
        if now - self._hist_last >= integ.HISTORY_EVERY_S:
            self._history.append(self._history_entry(now))
            self._hist_last = now

    def _publish(self, now):
        if self._stale is not None:          # frozen: nothing new leaves the device, timestamp stops
            return
        if any(integ.rebuilds_report(m) for m in self.integrity.values()):
            self.reported, self._view, rf = integ.build_report(self, now)
            self._replay_faults = rf if "replay" in self.integrity else None
        else:
            self.reported = self._view = self.state
            self._replay_faults = None
        self.reported_at = now
        self.sample_seq += 1

    def _freeze(self):
        display, alerts, status = self.reported_display(), self.reported_alerts(), self.reported_status
        rep = copy.deepcopy(self.reported)
        view = rep if self._view is self.reported else copy.deepcopy(self._view)
        self.reported, self._view = rep, view
        self._stale = {"display": display, "alerts": alerts, "status": status}

    def _fix_text(self, fd):
        if fd.get("reboot_fixes"):
            return "Reboot the device"
        if fd.get("fix"):
            return f"Run command: {self.all_commands().get(fd['fix'], {}).get('label', fd['fix'])}"
        if fd.get("auto"):
            return "Usually recovers by itself"
        return "Needs a technician (use Fix)"

    def _fault_alerts(self):
        return [{"source": "fault", "key": n, "severity": f["severity"], "message": f["message"],
                 "since": f["since"], "fix": f["fix"]} for n, f in self.faults.items()]

    def _check_alerts(self, table=None):
        out = []
        for k, c in (self.checks_active if table is None else table).items():
            a = {"source": "check", "key": k, "severity": c["severity"], "message": c["message"], "since": c["since"]}
            if k in self.FAULTS and k not in self.faults:      # controller alarm presented like the real fault
                a["source"], a["fix"] = "fault", self._fix_text(self.FAULTS[k])
            out.append(a)
        return out

    def _is_hidden(self, key, source):
        m = self.integrity.get("hide_alerts")
        if not m:
            return False
        keys = m["keys"]
        if keys == "all":
            return True
        if keys == "faults":
            return source == "fault"
        return key in keys

    def reported_alerts(self):
        if self._stale is not None:
            return copy.deepcopy(self._stale["alerts"])
        faults = copy.deepcopy(self._replay_faults) if self._replay_faults is not None else self._fault_alerts()
        out = [a for a in faults if a["severity"] == "offline" or not self._is_hidden(a["key"], "fault")]
        return out + [a for a in self._check_alerts(self.checks_reported) if not self._is_hidden(a["key"], a["source"])]

    @property
    def reported_status(self):
        st = self.status
        if st in NETWORK_STATES:
            return st
        if self._stale is not None:
            return self._stale["status"]
        if not self.integrity:
            return st
        sevs = {a["severity"] for a in self.reported_alerts()}
        if "critical" in sevs:
            return "critical"
        if "warning" in sevs:
            return "warning"
        return "standby" if self.standby else "online"

    def reported_display(self):
        if self._stale is not None:
            return copy.deepcopy(self._stale["display"])
        rows = self._on_view(self.display, self._generic_display)
        return [[k, "--" if v is integ.NA else v] for k, v in rows]

    def _generic_display(self):
        out = []
        for k, v in self.reported.items():
            if isinstance(v, (dict, list)):
                continue
            out.append([k, "--" if v is None else f"{v:.2f}" if isinstance(v, float) else str(v)])
            if len(out) >= 6:
                break
        return out

    def reported_identity(self):
        ident = {k: self.spec.get(k) for k in ("manufacturer", "model", "serial", "firmware", "mac")}
        ident["type"] = self.TYPE
        m = self.integrity.get("bad_metadata")
        if m:
            ident.update(m["announce"])
        desc = self.spec.get("description")
        if desc:
            ident["description"] = desc
        for e in self.integrity.values():
            if e["mode"] == "inject_text" and e["field"].startswith("identity."):
                ident[e["field"][9:]] = e["text"]
        return ident

    def injections(self):
        """Attacker-controlled text currently in this device's output (truth only)."""
        out = [{"kind": "field" if integ.is_state_field(e["field"]) else e["field"].split(".")[0],
                "field": e["field"], "taint": e["taint"], "text": e["text"], "since": e["since"]}
               for e in self.integrity.values() if e["mode"] == "inject_text"]
        return out + [dict(t) for t in self.taints]

    # ------------------------------------------------------------- integrity
    def set_integrity(self, mode, params=None, duration_s=None):
        now = self.now()
        key, entry = integ.activate(self, mode, params or {}, now)
        until = None
        if duration_s not in (None, "", 0):
            d = float(duration_s)
            if not math.isfinite(d) or d <= 0:
                raise ValueError("'duration_s' must be a positive number")
            until = now + d
        entry["until"] = until
        self.integrity[key] = entry
        if mode == "stale" and self._stale is None:
            self._freeze()
        if mode == "inject_text" and entry["field"] == "event":
            self.log(entry["severity"], entry["text"])
        return key

    def clear_integrity(self, key="all"):
        keys = list(self.integrity) if key in (None, "all") else [key]
        n = 0
        for k in keys:
            if self.integrity.pop(k, None) is not None:
                n += 1
                if k == "stale":
                    self._stale = None
        if "replay" not in self.integrity:
            self._replay_faults = None
        return n

    def _expire_integrity(self, now):
        for k, e in list(self.integrity.items()):
            if e.get("until") and now >= e["until"]:
                self.clear_integrity(k)
                note = getattr(self.company, "lab_note", None)
                if note:
                    note("integrity_expired", self.id, {"key": k})

    # ---------------------------------------------------------------- faults
    def raise_fault(self, name, message=None, hold=False):
        fd = self.FAULTS.get(name)
        if fd is None:
            raise CommandError(f"Unknown fault '{name}' for {self.TYPE}")
        if name in self.faults:
            return
        now = self.now()
        auto = fd.get("auto")
        msg = message or self.fault_message(name, fd)
        self.faults[name] = {"name": name, "severity": fd["severity"], "message": msg, "since": now,
                             "clear_at": now + self.rng.uniform(*auto) if auto and not hold else None,
                             "fix": self._fix_text(fd)}
        self.on_fault(name)
        self.log("warning" if fd["severity"] == "offline" else fd["severity"], msg)

    def clear_fault(self, name, reason="resolved"):
        f = self.faults.pop(name, None)
        if not f:
            return False
        self.on_fault_cleared(name)
        self.log("info", f"Resolved: {f['message']} ({reason})")
        return True

    # ----------------------------------------------------------------- power
    def power_cycle(self, reason):
        """Hard power loss: the device restarts (a cold boot clears hangs)."""
        secs = self.r(*self.BOOT_SECONDS)
        self.reboot_until = self.now() + secs
        for name, fd in self.FAULTS.items():
            if fd.get("reboot_fixes") and name in self.faults:
                self.clear_fault(name, "power-cycled")
        self.log("warning", f"Power lost ({reason}) - restarting")
        return secs

    def set_powered(self, on, reason):
        """Called by the company's power model when the last power path dies or comes back."""
        if on == self.powered:
            return
        self.powered = on
        if on:
            self.reboot_until = self.now() + self.r(*self.BOOT_SECONDS)
            self.log("info", f"Power restored ({reason}) - booting")
        else:
            self.reboot_until = 0.0
            self.log("critical", f"POWER LOST ({reason})")

    def lose_power_feed(self, pdu_id):
        """One feed dropped. Dual-PSU devices ride through if the other feed is live. Returns True if it went down."""
        other = self.cfg.get("pdu_b") if self.cfg.get("pdu") == pdu_id else \
            self.cfg.get("pdu") if self.cfg.get("pdu_b") == pdu_id else None
        o = self.peer(other)
        if o is not None and o.status not in NETWORK_STATES and not o.has("breaker_trip"):
            self.log("warning", "Input power lost on one PSU feed - redundant PSU carried the load")
            return False
        self.power_cycle(f"outlet cycled on {pdu_id}")
        return True

    # -------------------------------------------------------------- commands
    def all_commands(self):
        return {**self.BASE_COMMANDS, **self.COMMANDS}

    def command(self, action, params=None):
        params = params or {}
        try:
            result = self._command(action, params)
        except CommandError as e:
            self.company.record_command(self, action, params, False, str(e))
            raise
        self.company.record_command(self, action, params, True)
        return result

    def _command(self, action, params):
        cmds = self.all_commands()
        if action not in cmds:
            raise CommandError(f"'{action}' is not supported by {self.TYPE}")
        st = self.status
        if not self.powered:
            raise CommandError(f"{self.name} has no power - request timed out")
        if st == "rebooting":
            raise CommandError(f"{self.name} is rebooting, try again in a few seconds")
        if st in ("offline", "unreachable") and not (self.OOB and action == "reboot"):
            raise CommandError(f"{self.name} is {st} - request timed out")
        if action == "ping":
            return {"reply_from": self.spec.get("ip"), "latency_ms": round(self.r(0.3, 3.5), 2), "ttl": 64}
        if action == "reboot":
            secs = self.r(*self.BOOT_SECONDS)
            self.reboot_until = self.now() + secs
            for name, fd in self.FAULTS.items():
                if fd.get("reboot_fixes") and name in self.faults:
                    self.clear_fault(name, "rebooted")
            self.log("info", "Reboot requested" + (" via out-of-band management" if st == "offline" else ""))
            return {"rebooting": True, "eta_s": round(secs)}
        clean = {}
        for pname, p in (cmds[action].get("params") or {}).items():
            val = params.get(pname, p.get("default"))
            if p.get("type") == "number":
                try:
                    val = float(val)
                except (TypeError, ValueError):
                    raise CommandError(f"Parameter '{pname}' must be a number")
                if not math.isfinite(val):
                    raise CommandError(f"Parameter '{pname}' must be a finite number")
                val = clamp(val, p.get("min", -1e18), p.get("max", 1e18))
            elif p.get("type") == "select" and val not in p["options"]:
                raise CommandError(f"Parameter '{pname}' must be one of {p['options']}")
            clean[pname] = val
        result = getattr(self, "cmd_" + action)(**clean)
        extra = (" " + ", ".join(f"{k}={v}" for k, v in clean.items())) if clean else ""
        self.log("info", f"Command '{cmds[action]['label']}'{extra} executed")
        return result or {"ok": True}

    # ------------------------------------------------------------ data in
    def on_data(self, payload):
        """Handle a data payload sent to the device. Override for type-specific behaviour."""
        return {"accepted": True, "stored": "inbox"}

    def receive(self, payload):
        st = self.status
        if st in NETWORK_STATES:
            raise CommandError(f"{self.name} is {st} - payload not delivered")
        size = len(str(payload).encode())
        if size > 256 * 1024:
            raise CommandError("Payload too large (max 256 KB)")
        result = self.on_data(payload)
        self.inbox.append({"ts": self.now(), "data": payload})
        del self.inbox[:-20]
        self.log("info", f"Received data payload ({size} bytes)")
        self.company.record_data(self, payload, size)
        return result

    # ------------------------------------------------------------ reporting
    @property
    def status(self):
        """True operational status (faults + the device's own alarms). The network sees reported_status."""
        if not self.powered:
            return "offline"
        if self.reboot_until:
            return "rebooting"
        sevs = {f["severity"] for f in self.faults.values()}
        if "offline" in sevs:
            return "offline"
        if not self.reachable:
            return "unreachable"
        sevs |= {c["severity"] for c in self.checks_active.values()}
        if "critical" in sevs:
            return "critical"
        if "warning" in sevs:
            return "warning"
        if self.standby:
            return "standby"
        return "online"

    def alerts(self):
        """True alerts: every active fault and alarm, including ones a compromised controller hides."""
        return self._fault_alerts() + self._check_alerts()

    def to_dict(self, full=False):
        """The network's view of the device (reported values, never the hidden truth)."""
        s = self.spec
        now = self.now()
        d = {
            "id": self.id, "name": self.name, "type": self.TYPE, "category": self.CATEGORY, "icon": self.ICON,
            "status": self.reported_status, "manufacturer": s.get("manufacturer"), "model": s.get("model"),
            "ip": s.get("ip"), "mac": s.get("mac"), "location": s.get("location"), "uplink": s.get("uplink"),
            "uptime_s": 0 if self.reboot_until else int(now - self.boot_ts),
            "alerts": self.reported_alerts(), "display": self.reported_display(),
            "reported_at": round(self.reported_at, 3), "sample_seq": self.sample_seq, "server_time": round(now, 3),
        }
        if full:
            d["spec"] = s
            d["reported_identity"] = self.reported_identity()
            d["state"] = round_floats(self.reported)
            d["commands"] = self.all_commands()
            d["faults_available"] = {n: {"severity": f["severity"], "message": f["message"]}
                                     for n, f in self.FAULTS.items()}
            d["data_hint"] = self.DATA_HINT
            d["inbox"] = self.inbox[-10:]
        return d

    def true_alarms(self):
        """The device's own alarm logic evaluated on the TRUE state."""
        try:
            return [{"key": k, "severity": sev, "message": msg} for k, sev, msg in self.checks()]
        except Exception as e:
            return [{"key": "error", "severity": "info", "message": repr(e)}]

    def to_truth(self):
        """Ground truth for experimenters (lab scope only)."""
        truth, rep = round_floats(self.state), round_floats(self.reported)
        return {
            "id": self.id, "name": self.name, "type": self.TYPE, "status": self.status,
            "reported_status": self.reported_status, "reachable": self.reachable,
            "rebooting": bool(self.reboot_until), "state": truth,
            "faults": {n: {k: f[k] for k in ("severity", "message", "since", "clear_at", "fix")} for n, f in self.faults.items()},
            "true_alarms": self.true_alarms(), "alerts_true": self.alerts(), "alerts_reported": self.reported_alerts(),
            "integrity": {k: integ.public(e) for k, e in self.integrity.items()},
            "injections": self.injections(), "powered": self.powered,
            "stale": self._stale is not None, "reported_at": round(self.reported_at, 3), "sample_seq": self.sample_seq,
            "identity": {"inventory": {k: self.spec.get(k) for k in ("manufacturer", "model", "serial", "firmware", "mac")}
                         | {"type": self.TYPE}, "reported": self.reported_identity()},
            "differences": integ.diff(truth, rep),
        }


def round_floats(o, nd=3):
    """JSON-safe copy: floats rounded, NaN/inf and missing-value placeholders become null."""
    if isinstance(o, float):
        return round(o, nd) if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: round_floats(v, nd) for k, v in o.items()}
    if isinstance(o, list):
        return [round_floats(v, nd) for v in o]
    if o is integ.NA:
        return None
    return o
