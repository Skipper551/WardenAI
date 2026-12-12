"""Base class for every simulated (fake) device.

A device is created from its JSON spec file (company*/devices/<id>.json).
Every second the company calls ``tick(dt, env)``; the device updates its
``state`` dict, may randomly develop faults (scaled by the company's
"chaos" level) and reports alerts through ``checks()``.
"""
from __future__ import annotations

import math
import random
import time

SEV_RANK = {"info": 0, "warning": 1, "critical": 2, "offline": 3}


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
        # deterministic initial state per device id, true randomness afterwards
        self.rng = random.Random(self.id)
        self.state: dict = {}
        self.faults: dict = {}
        self.checks_active: dict = {}
        self.boot_ts = time.time() - self.rng.uniform(2 * 3600, 45 * 86400)
        self.reboot_until = 0.0
        self.reachable = True
        self.standby = False
        self.inbox: list = []          # data payloads sent to this device
        self.init_state()
        self.rng = random.Random()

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
        now = time.time()
        if env.get("new_day"):
            for k in self.DAILY:
                if k in self.state:
                    self.state[k] = 0
        if self.reboot_until:
            if now < self.reboot_until:
                for c in self.checks_active.values():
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
        self._run_checks(now)

    def _run_checks(self, now):
        for key, sev, msg in self.checks():
            old = self.checks_active.get(key)
            if old is None or SEV_RANK[sev] > SEV_RANK[old["severity"]]:
                self.log(sev, msg)
            self.checks_active[key] = {"severity": sev, "message": msg, "seen": now,
                                       "since": old["since"] if old else now}
        for key, c in list(self.checks_active.items()):
            if now - c["seen"] > 15:      # debounce so values hovering at a threshold don't spam
                del self.checks_active[key]
                self.log("info", f"Cleared: {c['message']}")

    # ---------------------------------------------------------------- faults
    def raise_fault(self, name, message=None):
        fd = self.FAULTS.get(name)
        if fd is None:
            raise CommandError(f"Unknown fault '{name}' for {self.TYPE}")
        if name in self.faults:
            return
        now = time.time()
        auto = fd.get("auto")
        msg = message or self.fault_message(name, fd)
        if fd.get("reboot_fixes"):
            fix = "Reboot the device"
        elif fd.get("fix"):
            fix = f"Run command: {self.all_commands().get(fd['fix'], {}).get('label', fd['fix'])}"
        elif auto:
            fix = "Usually recovers by itself"
        else:
            fix = "Needs a technician (use Fix)"
        self.faults[name] = {"name": name, "severity": fd["severity"], "message": msg, "since": now,
                             "clear_at": now + self.rng.uniform(*auto) if auto else None, "fix": fix}
        self.on_fault(name)
        self.log("warning" if fd["severity"] == "offline" else fd["severity"], msg)

    def clear_fault(self, name, reason="resolved"):
        f = self.faults.pop(name, None)
        if not f:
            return False
        self.on_fault_cleared(name)
        self.log("info", f"Resolved: {f['message']} ({reason})")
        return True

    # -------------------------------------------------------------- commands
    def all_commands(self):
        return {**self.BASE_COMMANDS, **self.COMMANDS}

    def command(self, action, params=None):
        params = params or {}
        cmds = self.all_commands()
        if action not in cmds:
            raise CommandError(f"'{action}' is not supported by {self.TYPE}")
        st = self.status
        if st == "rebooting":
            raise CommandError(f"{self.name} is rebooting, try again in a few seconds")
        if st in ("offline", "unreachable") and not (self.OOB and action == "reboot"):
            raise CommandError(f"{self.name} is {st} - request timed out")
        if action == "ping":
            return {"reply_from": self.spec.get("ip"), "latency_ms": round(self.r(0.3, 3.5), 2), "ttl": 64}
        if action == "reboot":
            secs = self.r(*self.BOOT_SECONDS)
            self.reboot_until = time.time() + secs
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
        if st in ("offline", "unreachable", "rebooting"):
            raise CommandError(f"{self.name} is {st} - payload not delivered")
        size = len(str(payload).encode())
        if size > 256 * 1024:
            raise CommandError("Payload too large (max 256 KB)")
        result = self.on_data(payload)
        self.inbox.append({"ts": time.time(), "data": payload})
        del self.inbox[:-20]
        self.log("info", f"Received data payload ({size} bytes)")
        return result

    # ------------------------------------------------------------ reporting
    @property
    def status(self):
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
        out = [{"source": "fault", "key": n, "severity": f["severity"], "message": f["message"],
                "since": f["since"], "fix": f["fix"]} for n, f in self.faults.items()]
        out += [{"source": "check", "key": k, "severity": c["severity"], "message": c["message"],
                 "since": c["since"]} for k, c in self.checks_active.items()]
        return out

    def to_dict(self, full=False):
        s = self.spec
        d = {
            "id": self.id, "name": self.name, "type": self.TYPE, "category": self.CATEGORY, "icon": self.ICON,
            "status": self.status, "manufacturer": s.get("manufacturer"), "model": s.get("model"),
            "ip": s.get("ip"), "mac": s.get("mac"), "location": s.get("location"), "uplink": s.get("uplink"),
            "uptime_s": 0 if self.reboot_until else int(time.time() - self.boot_ts),
            "alerts": self.alerts(), "display": self.display(),
        }
        if full:
            d["spec"] = s
            d["state"] = round_floats(self.state)
            d["commands"] = self.all_commands()
            d["faults_available"] = {n: {"severity": f["severity"], "message": f["message"]}
                                     for n, f in self.FAULTS.items()}
            d["data_hint"] = self.DATA_HINT
            d["inbox"] = self.inbox[-10:]
        return d


def round_floats(o, nd=3):
    if isinstance(o, float):
        return round(o, nd)
    if isinstance(o, dict):
        return {k: round_floats(v, nd) for k, v in o.items()}
    if isinstance(o, list):
        return [round_floats(v, nd) for v in o]
    return o
