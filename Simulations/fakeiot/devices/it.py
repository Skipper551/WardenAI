"""IT & network devices: computers, servers, storage, network gear, printers, power."""
from __future__ import annotations

import math

from .base import Device, CommandError, LINK_DOWN, approach, clamp, onoff


def _hours(now):
    return now.hour + now.minute / 60


# =========================================================== computers
class Workstation(Device):
    TYPE = "workstation"; CATEGORY = "Computers"; ICON = "🖥️"
    BOOT_SECONDS = (15, 35)
    COMMANDS = {
        "lock": {"label": "Lock screen"},
        "wake": {"label": "Wake-on-LAN"},
        "shutdown": {"label": "Shut down"},
        "install_updates": {"label": "Install updates & restart"},
        "disk_cleanup": {"label": "Run disk cleanup"},
        "run_av_scan": {"label": "Run antivirus scan"},
    }
    FAULTS = {
        "bsod": {"rate": 0.03, "severity": "critical", "message": "Blue screen - CRITICAL_PROCESS_DIED (0x000000EF)", "reboot_fixes": True},
        "disk_smart": {"rate": 0.01, "severity": "warning", "message": "SMART warning: reallocated sector count increasing"},
        "av_detection": {"rate": 0.02, "severity": "warning", "message": "Antivirus quarantined a potentially unwanted app (PUA:Win32/FakeToolbar)", "fix": "run_av_scan"},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        self.state.update(power="on", logged_in=False, locked=True, user=self.cfg.get("user"),
                          cpu_pct=3.0, ram_pct=self.r(25, 45), disk_pct=self.r(35, 88),
                          pending_updates=self.rng.randint(0, 6), av_signature_age_h=self.r(1, 30))
        self._absent_since = 0.0
        self._forced_off = False

    def present(self, env):
        if self.cfg.get("always_on"):
            return True
        now = env["now"]
        return now.weekday() < 5 and self.cfg.get("arrive", 8) <= _hours(now) < self.cfg.get("leave", 16.5)

    def update(self, dt, env):
        s = self.state
        here = self.present(env)
        if here and not self._forced_off:
            s.update(power="on", logged_in=True, locked=False)
            self._absent_since = 0.0
        else:
            if not self._absent_since:
                self._absent_since = self.now()
                if s["logged_in"]:
                    s["locked"] = True
            if s["power"] == "on" and self.now() - self._absent_since > 1800 and not self.cfg.get("always_on"):
                s["power"] = "sleep"
        self.standby = s["power"] != "on"
        if s["power"] == "on":
            target = (10 + 45 * self.rng.random() ** 3) if not s["locked"] else 3
            s["cpu_pct"] = clamp(approach(s["cpu_pct"], target, 0.3, dt) + self.r(-2, 2), 0.5, 100)
            s["ram_pct"] = clamp(approach(s["ram_pct"], 55 if not s["locked"] else 35, 0.01, dt) + self.r(-.3, .3), 10, 98)
            s["disk_pct"] = min(99.5, s["disk_pct"] + 0.00002 * dt)
            if s["av_signature_age_h"] > 4 and self.chance(0.7, dt):
                s["av_signature_age_h"] = 0.0
        else:
            s["cpu_pct"] = 0.0
        s["av_signature_age_h"] += dt / 3600
        if self.chance(0.08, dt):
            s["pending_updates"] += 1

    def checks(self):
        s, out = self.state, []
        if s["disk_pct"] > 90:
            out.append(("disk", "warning", f"System drive {s['disk_pct']:.0f}% full"))
        if s["pending_updates"] >= 8:
            out.append(("updates", "warning", f"{s['pending_updates']} security updates pending"))
        if s["av_signature_age_h"] > 72:
            out.append(("av", "warning", f"Antivirus signatures {s['av_signature_age_h']:.0f}h old"))
        return out

    def display(self):
        s = self.state
        return [["User", s["user"] or "-"], ["Power", s["power"] + (" (locked)" if s["locked"] and s["power"] == "on" else "")],
                ["CPU", f"{s['cpu_pct']:.0f}%"], ["RAM", f"{s['ram_pct']:.0f}%"], ["Disk", f"{s['disk_pct']:.0f}%"]]

    def cmd_lock(self):
        self.state["locked"] = True

    def cmd_wake(self):
        self._forced_off = False
        self.state["power"] = "on"
        self._absent_since = self.now()

    def cmd_shutdown(self):
        self.state.update(power="off", logged_in=False, locked=True)
        self._forced_off = True

    def cmd_install_updates(self):
        n = self.state["pending_updates"]
        self.state["pending_updates"] = 0
        self.command("reboot")
        return {"installed": n}

    def cmd_disk_cleanup(self):
        freed = self.r(4, 15)
        self.state["disk_pct"] = max(20, self.state["disk_pct"] - freed)
        return {"freed_pct": round(freed, 1)}

    def cmd_run_av_scan(self):
        self.state["av_signature_age_h"] = 0.0
        self.clear_fault("av_detection", "scan cleaned the threat")
        return {"threats_found": 0}


class Laptop(Workstation):
    TYPE = "laptop"; ICON = "💻"

    def init_state(self):
        super().init_state()
        self.state.update(battery_pct=self.r(30, 100), charging=False, wifi_rssi_dbm=self.r(-70, -45), docked=False)

    def update(self, dt, env):
        super().update(dt, env)
        s = self.state
        s["docked"] = s["power"] == "on" and self.present(env) and self.rng.random() > 0.002
        s["charging"] = s["docked"] and s["battery_pct"] < 100
        if s["charging"]:
            s["battery_pct"] = min(100, s["battery_pct"] + 0.01 * dt)
        elif s["power"] == "on":
            s["battery_pct"] = max(0, s["battery_pct"] - 0.003 * dt)
        s["wifi_rssi_dbm"] = clamp(s["wifi_rssi_dbm"] + self.r(-.5, .5), -85, -35)

    def display(self):
        s = self.state
        return super().display()[:3] + [["Battery", f"{s['battery_pct']:.0f}%" + (" ⚡" if s["charging"] else "")],
                                        ["Wi-Fi", f"{s['wifi_rssi_dbm']:.0f} dBm"]]


class Server(Device):
    TYPE = "server"; CATEGORY = "Servers"; ICON = "🗄️"
    BOOT_SECONDS = (25, 60)
    OOB = True
    COMMANDS = {
        "restart_service": {"label": "Restart service", "params": {"service": {"type": "select", "options": []}}},
        "rebuild_raid": {"label": "Rebuild RAID array"},
        "cleanup_logs": {"label": "Rotate & clean logs"},
    }
    FAULTS = {
        "service_crash": {"rate": 0.08, "severity": "critical", "message": "Service crashed", "fix": "restart_service"},
        "disk_degraded": {"rate": 0.015, "severity": "critical", "message": "RAID degraded - disk in bay 2 failed", "fix": "rebuild_raid"},
        "psu_failure": {"rate": 0.01, "severity": "warning", "message": "PSU 2 lost input power - redundancy lost"},
        "kernel_panic": {"rate": 0.005, "severity": "offline", "message": "Host hung - kernel panic, not responding", "reboot_fixes": True},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        c = self.cfg
        self.state.update(
            cpu_pct=c.get("base_load", 0.3) * 100, ram_pct=self.r(35, 75), load_avg=1.0,
            inlet_c=22.0, cpu_temp_c=45.0, fan_rpm=4000, power_w=c.get("idle_w", 150),
            net_rx_mbps=10.0, net_tx_mbps=10.0, raid="optimal", raid_rebuild_pct=None,
            psu=["ok", "ok"], services={sv: "running" for sv in c.get("services", [])},
            disks={m: self.r(25, 78) for m in c.get("disks", {"/": 200})},
        )

    def all_commands(self):
        cmds = super().all_commands()
        cmds["restart_service"] = {"label": "Restart service", "params": {"service": {
            "type": "select", "options": list(self.state.get("services", {})) or ["-"],
            "default": next(iter(self.state.get("services", {})), "-")}}}
        return cmds

    def fault_message(self, name, fd):
        if name == "service_crash" and self.state["services"]:
            svc = self.rng.choice(list(self.state["services"]))
            self.state["services"][svc] = "failed"
            return f"Service '{svc}' crashed (exit code 137)"
        return fd["message"]

    def on_fault(self, name):
        if name == "disk_degraded":
            self.state["raid"] = "degraded"
        if name == "psu_failure":
            self.state["psu"] = ["ok", "no input"]

    def on_fault_cleared(self, name):
        if name == "service_crash":
            for k in self.state["services"]:
                self.state["services"][k] = "running"
        if name == "disk_degraded":
            self.state.update(raid="optimal", raid_rebuild_pct=None)
        if name == "psu_failure":
            self.state["psu"] = ["ok", "ok"]

    def on_boot(self):
        for k in self.state["services"]:
            self.state["services"][k] = "running"
        self.state["cpu_pct"] = 60.0

    def update(self, dt, env):
        s, c = self.state, self.cfg
        base = c.get("base_load", 0.3)
        pattern = c.get("pattern", "steady")
        h = _hours(env["now"])
        if pattern == "web":
            target = base * (0.4 + 0.9 * env["activity"])
        elif pattern == "batch":
            target = base * (2.5 if 0 <= h < 5 else 0.5)
        elif pattern == "compute":
            target = base * (0.6 + 0.4 * math.sin(self.now() / 600) ** 2)
        else:
            target = base
        target = clamp(target * 100 + self.r(-8, 8), 1, 100)
        s["cpu_pct"] = clamp(approach(s["cpu_pct"], target, 0.15, dt), 0.5, 100)
        s["ram_pct"] = clamp(s["ram_pct"] + self.r(-.2, .2) + (0.002 if s["ram_pct"] < 85 else -0.05) * dt, 10, 99)
        s["load_avg"] = s["cpu_pct"] / 100 * c.get("cores", 16) * self.r(0.9, 1.1)
        s["inlet_c"] = env["inlet_c"] + self.r(-0.4, 0.4)
        s["cpu_temp_c"] = approach(s["cpu_temp_c"], s["inlet_c"] + 18 + s["cpu_pct"] * 0.42, 0.1, dt)
        s["fan_rpm"] = int(clamp(3000 + (s["cpu_temp_c"] - 40) * 140, 2800, 16000))
        s["power_w"] = c.get("idle_w", 150) + s["cpu_pct"] * c.get("w_per_pct", 2.8)
        traffic = c.get("net_mbps", 200) * (0.2 + 0.8 * s["cpu_pct"] / 100)
        s["net_rx_mbps"] = traffic * self.r(0.8, 1.2)
        s["net_tx_mbps"] = traffic * self.r(0.5, 1.5)
        growth = c.get("disk_growth_pct_h", 0.05)
        for m in s["disks"]:
            s["disks"][m] = min(100.0, s["disks"][m] + growth * dt / 3600 * self.r(0, 2))
        if s["raid_rebuild_pct"] is not None:
            s["raid_rebuild_pct"] += 1.2 * dt
            s["raid"] = f"rebuilding {min(100, s['raid_rebuild_pct']):.0f}%"
            if s["raid_rebuild_pct"] >= 100:
                self.clear_fault("disk_degraded", "rebuild complete")

    def checks(self):
        s, out = self.state, []
        for m, pct in s["disks"].items():
            if pct > 95:
                out.append((f"disk{m}", "critical", f"Filesystem {m} {pct:.0f}% full"))
            elif pct > 85:
                out.append((f"disk{m}", "warning", f"Filesystem {m} {pct:.0f}% full"))
        if s["cpu_temp_c"] > 85:
            out.append(("temp", "critical", f"CPU temperature {s['cpu_temp_c']:.0f}°C - thermal throttling"))
        elif s["cpu_pct"] > 93:
            out.append(("cpu", "warning", f"CPU sustained at {s['cpu_pct']:.0f}%"))
        return out

    def display(self):
        s = self.state
        root = max(s["disks"].values()) if s["disks"] else 0
        return [["Role", self.cfg.get("role", "-")], ["CPU", f"{s['cpu_pct']:.0f}%"], ["RAM", f"{s['ram_pct']:.0f}%"],
                ["Disk max", f"{root:.0f}%"], ["CPU temp", f"{s['cpu_temp_c']:.0f} °C"], ["Power", f"{s['power_w']:.0f} W"]]

    def cmd_restart_service(self, service):
        if service not in self.state["services"]:
            raise CommandError(f"Unknown service {service}")
        self.state["services"][service] = "running"
        if "service_crash" in self.faults and all(v == "running" for v in self.state["services"].values()):
            self.clear_fault("service_crash", "service restarted")
        return {"service": service, "status": "running"}

    def cmd_rebuild_raid(self):
        if "disk_degraded" not in self.faults:
            raise CommandError("RAID array is healthy - nothing to rebuild")
        self.state["raid_rebuild_pct"] = 0.0
        return {"rebuild": "started", "eta_s": 85}

    def cmd_cleanup_logs(self):
        for m in self.state["disks"]:
            self.state["disks"][m] = max(10, self.state["disks"][m] - self.r(3, 12))
        return {"ok": True}


class Nas(Device):
    TYPE = "nas"; CATEGORY = "Servers"; ICON = "💽"
    BOOT_SECONDS = (30, 60)
    COMMANDS = {"start_backup": {"label": "Start backup now"}, "replace_disk": {"label": "Replace failed disk"},
                "scrub": {"label": "Start data scrub"}}
    FAULTS = {
        "disk_failure": {"rate": 0.015, "severity": "critical", "message": "Disk 3 failed - volume degraded", "fix": "replace_disk"},
        "backup_failed": {"rate": 0.03, "severity": "warning", "message": "Nightly backup job failed (snapshot timeout)", "fix": "start_backup"},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        cap = self.cfg.get("capacity_tb", 48)
        self.state.update(capacity_tb=cap, used_tb=cap * self.r(0.4, 0.8), volume="healthy",
                          disk_temp_c=36.0, throughput_mbps=20.0, backup="idle", backup_pct=None,
                          last_backup=self.now() - self.r(3600, 80000), rebuild_pct=None)

    def update(self, dt, env):
        s = self.state
        s["used_tb"] = min(s["capacity_tb"], s["used_tb"] + s["capacity_tb"] * 0.0000003 * dt)
        s["disk_temp_c"] = approach(s["disk_temp_c"], env["inlet_c"] + 12 + self.r(-1, 1), 0.05, dt)
        h = _hours(env["now"])
        if s["backup"] == "idle" and 1.0 <= h < 1.02:
            self.cmd_start_backup()
        if s["backup_pct"] is not None:
            s["backup_pct"] += 0.8 * dt
            s["throughput_mbps"] = self.r(600, 900)
            if s["backup_pct"] >= 100:
                s.update(backup="success", backup_pct=None, last_backup=self.now())
                self.clear_fault("backup_failed", "backup succeeded")
                self.log("info", "Backup completed successfully")
        else:
            s["throughput_mbps"] = 30 + 300 * env["activity"] * self.rng.random()
        if s["rebuild_pct"] is not None:
            s["rebuild_pct"] += 1.0 * dt
            s["volume"] = f"rebuilding {min(100, s['rebuild_pct']):.0f}%"
            if s["rebuild_pct"] >= 100:
                s["rebuild_pct"] = None
                self.clear_fault("disk_failure", "rebuild complete")

    def on_fault(self, name):
        if name == "disk_failure":
            self.state["volume"] = "degraded"
        if name == "backup_failed":
            self.state.update(backup="failed", backup_pct=None)

    def on_fault_cleared(self, name):
        if name == "disk_failure":
            self.state.update(volume="healthy", rebuild_pct=None)

    def checks(self):
        s, out = self.state, []
        pct = s["used_tb"] / s["capacity_tb"] * 100
        if pct > 90:
            out.append(("space", "warning", f"Volume {pct:.0f}% full"))
        if self.now() - s["last_backup"] > 36 * 3600:
            out.append(("backup_age", "warning", "No successful backup in the last 36h"))
        return out

    def display(self):
        s = self.state
        return [["Used", f"{s['used_tb']:.1f} / {s['capacity_tb']} TB"], ["Volume", s["volume"]],
                ["Backup", s["backup"] if s["backup_pct"] is None else f"running {s['backup_pct']:.0f}%"],
                ["Throughput", f"{s['throughput_mbps']:.0f} Mb/s"]]

    def cmd_start_backup(self):
        if self.state["backup_pct"] is not None:
            raise CommandError("A backup is already running")
        self.state.update(backup="running", backup_pct=0.0)
        return {"backup": "started"}

    def cmd_replace_disk(self):
        if "disk_failure" not in self.faults:
            raise CommandError("All disks are healthy")
        self.state["rebuild_pct"] = 0.0
        return {"rebuild": "started"}

    def cmd_scrub(self):
        return {"scrub": "scheduled", "errors_found": 0}


# =========================================================== network
class Router(Device):
    TYPE = "router"; CATEGORY = "Network"; ICON = "🌐"
    BOOT_SECONDS = (40, 70)
    COMMANDS = {"reconnect_wan": {"label": "Reconnect WAN"}, "flush_nat": {"label": "Flush NAT table"}}
    FAULTS = {
        "wan_down": {"rate": 0.03, "severity": "critical", "message": "WAN link down - ISP carrier lost", "auto": (30, 180), "fix": "reconnect_wan"},
        "high_latency": {"rate": 0.08, "severity": "warning", "message": "WAN latency above 150 ms", "auto": (30, 240)},
        "link_down": {**LINK_DOWN, "rate": 0.005},
    }

    def init_state(self):
        self.state.update(wan_up=True, wan_ip=self.cfg.get("wan_ip"), isp=self.cfg.get("isp"),
                          rx_mbps=10.0, tx_mbps=5.0, latency_ms=8.0, packet_loss_pct=0.0,
                          cpu_pct=10.0, nat_sessions=500, dhcp_leases=50)

    def update(self, dt, env):
        s = self.state
        cap = self.cfg.get("wan_mbps", 1000)
        s["wan_up"] = "wan_down" not in self.faults
        if s["wan_up"]:
            load = 0.03 + 0.5 * env["activity"] * self.rng.random()
            s["rx_mbps"] = cap * load
            s["tx_mbps"] = cap * load * self.r(0.2, 0.6)
            s["latency_ms"] = (self.r(160, 300) if "high_latency" in self.faults else self.r(4, 14))
            s["packet_loss_pct"] = self.r(0, 0.3)
            s["nat_sessions"] = int(200 + 8000 * load)
        else:
            s.update(rx_mbps=0.0, tx_mbps=0.0, latency_ms=None, packet_loss_pct=100.0, nat_sessions=0)
        s["cpu_pct"] = 5 + 40 * (s["rx_mbps"] / cap) + self.r(0, 5)
        s["dhcp_leases"] = int(self.company.size * 0.6 + 30 * env["activity"])

    def display(self):
        s = self.state
        return [["WAN", "up" if s["wan_up"] else "DOWN"], ["Down", f"{s['rx_mbps']:.0f} Mb/s"], ["Up", f"{s['tx_mbps']:.0f} Mb/s"],
                ["Latency", f"{s['latency_ms']:.0f} ms" if s["latency_ms"] else "-"], ["NAT", s["nat_sessions"]]]

    def cmd_reconnect_wan(self):
        ok = self.rng.random() < 0.6
        if ok:
            self.clear_fault("wan_down", "PPPoE session re-established")
        return {"wan_up": "wan_down" not in self.faults, "note": None if ok else "ISP still down, retry later"}

    def cmd_flush_nat(self):
        self.state["nat_sessions"] = 0


class Firewall(Device):
    TYPE = "firewall"; CATEGORY = "Network"; ICON = "🛡️"
    BOOT_SECONDS = (40, 80)
    COMMANDS = {"update_signatures": {"label": "Update IPS signatures"},
                "block_ip": {"label": "Block IP address", "params": {"ip": {"type": "text", "default": "198.51.100.77"}}}}
    FAULTS = {
        "signature_update_failed": {"rate": 0.04, "severity": "warning", "message": "IPS signature update failed", "fix": "update_signatures"},
        "vpn_tunnel_down": {"rate": 0.05, "severity": "warning", "message": "Site-to-site VPN tunnel down", "auto": (40, 200)},
        "port_scan": {"rate": 0.15, "severity": "warning", "message": "IPS: port scan from 198.51.100.23 detected and blocked", "auto": (20, 90)},
        "link_down": {**LINK_DOWN, "rate": 0.004},
    }

    def init_state(self):
        self.state.update(sessions=1000, throughput_mbps=50.0, blocked_per_min=5, threats_today=0,
                          cpu_pct=15.0, signature_age_h=self.r(1, 20), vpn_up=self.cfg.get("vpn_tunnels", 2),
                          vpn_total=self.cfg.get("vpn_tunnels", 2), blocked_ips=[])
    DAILY = ("threats_today",)

    def update(self, dt, env):
        s = self.state
        s["throughput_mbps"] = 20 + 600 * env["activity"] * self.rng.random()
        s["sessions"] = int(300 + 20 * s["throughput_mbps"])
        s["blocked_per_min"] = self.rng.randint(0, 25) + (200 if "port_scan" in self.faults else 0)
        if self.chance(20, dt):
            s["threats_today"] += 1
        s["cpu_pct"] = 8 + s["throughput_mbps"] / 15 + self.r(0, 4)
        s["signature_age_h"] += dt / 3600
        s["vpn_up"] = s["vpn_total"] - (1 if "vpn_tunnel_down" in self.faults else 0)

    def checks(self):
        if self.state["signature_age_h"] > 48:
            return [("sig", "warning", "IPS signatures older than 48h")]
        return []

    def display(self):
        s = self.state
        return [["Throughput", f"{s['throughput_mbps']:.0f} Mb/s"], ["Sessions", s["sessions"]],
                ["Blocked/min", s["blocked_per_min"]], ["Threats today", s["threats_today"]], ["VPN", f"{s['vpn_up']}/{s['vpn_total']}"]]

    def cmd_update_signatures(self):
        self.state["signature_age_h"] = 0.0
        self.clear_fault("signature_update_failed", "manual update succeeded")
        return {"version": f"2026.{self.rng.randint(100, 999)}"}

    def cmd_block_ip(self, ip):
        self.state["blocked_ips"] = (self.state["blocked_ips"] + [ip])[-20:]
        if ip and ip == getattr(self, "scan_source", None):
            self.scan_source = None
            self.clear_fault("port_scan", f"scan source {ip} blocked")
        return {"blocked": ip}


class Switch(Device):
    TYPE = "switch"; CATEGORY = "Network"; ICON = "🔀"
    BOOT_SECONDS = (30, 60)
    COMMANDS = {"bounce_port": {"label": "Bounce port", "params": {"port": {"type": "number", "default": 1, "min": 1, "max": 48}}},
                "save_config": {"label": "Save running config"}}
    FAULTS = {
        "fan_failure": {"rate": 0.01, "severity": "warning", "message": "Fan 2 failed - running on reduced cooling"},
        "port_flapping": {"rate": 0.06, "severity": "warning", "message": "Port flapping detected (link up/down 14x in 60s)", "auto": (30, 150)},
        "link_down": {**LINK_DOWN, "rate": 0.01},
    }

    def init_state(self):
        self.state.update(ports=self.cfg.get("ports", 24), ports_up=0, poe_used_w=0.0,
                          poe_budget_w=self.cfg.get("poe_budget_w", 370), rx_gbps=0.1, tx_gbps=0.1, temp_c=40.0, cpu_pct=8.0)

    def update(self, dt, env):
        s = self.state
        kids = self.company.children.get(self.id, [])
        up = [k for k in kids if k.status not in ("offline", "rebooting")]
        s["ports_up"] = min(s["ports"], len(up) + 1)
        s["poe_used_w"] = sum(6 if k.TYPE in ("access_point", "ip_camera", "door_access", "nurse_call") else 0 for k in up) + self.r(0, 3)
        s["rx_gbps"] = 0.05 + len(up) * 0.02 * env["activity"] * self.rng.random()
        s["tx_gbps"] = s["rx_gbps"] * self.r(0.6, 1.3)
        s["temp_c"] = approach(s["temp_c"], 38 + (10 if "fan_failure" in self.faults else 0) + self.r(-1, 1), 0.05, dt)
        s["cpu_pct"] = 5 + self.r(0, 10)

    def display(self):
        s = self.state
        return [["Ports up", f"{s['ports_up']}/{s['ports']}"], ["PoE", f"{s['poe_used_w']:.0f}/{s['poe_budget_w']} W"],
                ["Traffic", f"{s['rx_gbps'] + s['tx_gbps']:.2f} Gb/s"], ["Temp", f"{s['temp_c']:.0f} °C"]]

    def cmd_bounce_port(self, port):
        kids = self.company.children.get(self.id, [])
        p = int(port)
        hit = kids[p - 1] if 1 <= p <= len(kids) else None
        if hit is not None:            # link drops for a few seconds while the port renegotiates
            self.company.link_down_until[hit.id] = self.now() + 5
        self.clear_fault("port_flapping", f"port {p} bounced")
        return {"port": p, "link": "up", "device": hit.id if hit else None, "down_s": 5 if hit else 0}

    def cmd_save_config(self):
        return {"saved": True}


class AccessPoint(Device):
    TYPE = "access_point"; CATEGORY = "Network"; ICON = "📶"
    BOOT_SECONDS = (20, 45)
    COMMANDS = {"change_channel": {"label": "Change 5 GHz channel", "params": {"channel": {"type": "select", "options": ["36", "44", "52", "100", "116", "149"], "default": "44"}}}}
    FAULTS = {"interference": {"rate": 0.06, "severity": "warning", "message": "High co-channel interference on 5 GHz", "fix": "change_channel"},
              "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(clients=0, channel_24=self.rng.choice([1, 6, 11]), channel_5=self.rng.choice([36, 44, 52, 100]),
                          utilization_pct=10.0, noise_dbm=-92.0, ssids=self.cfg.get("ssids", ["Corp", "Guest"]))

    def update(self, dt, env):
        s = self.state
        cap = self.cfg.get("capacity", 30)
        s["clients"] = max(0, int(cap * env["occupancy"] * self.r(0.7, 1.1)) + self.rng.randint(0, 3))
        s["utilization_pct"] = clamp(5 + s["clients"] * 1.8 + (35 if "interference" in self.faults else 0) + self.r(-3, 3), 0, 100)
        s["noise_dbm"] = (-75 if "interference" in self.faults else -93) + self.r(-2, 2)

    def display(self):
        s = self.state
        return [["Clients", s["clients"]], ["Ch 2.4/5", f"{s['channel_24']} / {s['channel_5']}"],
                ["Airtime", f"{s['utilization_pct']:.0f}%"], ["Noise", f"{s['noise_dbm']:.0f} dBm"]]

    def cmd_change_channel(self, channel):
        self.state["channel_5"] = int(channel)
        self.clear_fault("interference", f"moved to channel {channel}")
        return {"channel_5": int(channel)}


class IotGateway(Device):
    TYPE = "iot_gateway"; CATEGORY = "Network"; ICON = "📡"
    COMMANDS = {"permit_join": {"label": "Permit join (60 s)"}}
    FAULTS = {"link_down": {**LINK_DOWN, "rate": 0.02},
              # never random: only injected by experimenters / scenarios
              "compromised": {"rate": 0, "severity": "warning", "message": "Unexpected outbound connections to unknown hosts (beaconing)"}}

    def init_state(self):
        self.state.update(protocol=self.cfg.get("protocol", "Zigbee 3.0"), nodes=0, nodes_online=0,
                          messages_per_min=0, permit_join=False, channel=self.cfg.get("channel", 15),
                          uplink_kbps=2.0, connections=2)
        self._join_until = 0.0

    def update(self, dt, env):
        s = self.state
        kids = self.company.children.get(self.id, [])
        s["nodes"] = len(kids)
        s["nodes_online"] = sum(1 for k in kids if k.status not in ("offline", "rebooting"))
        s["messages_per_min"] = int(s["nodes_online"] * self.r(1.5, 3))
        s["permit_join"] = self.now() < self._join_until
        bad = "compromised" in self.faults
        s["uplink_kbps"] = 1.5 + s["nodes_online"] * self.r(0.6, 1.2) + (self.r(1800, 4200) if bad else 0)
        s["connections"] = 2 + (self.rng.randint(150, 400) if bad else 0)

    def display(self):
        s = self.state
        return [["Protocol", s["protocol"]], ["Nodes", f"{s['nodes_online']}/{s['nodes']}"], ["Msg/min", s["messages_per_min"]],
                ["Uplink", f"{s['uplink_kbps']:.0f} kb/s"]]

    def cmd_permit_join(self):
        self._join_until = self.now() + 60
        return {"permit_join_s": 60}


# =========================================================== printers
class Printer(Device):
    TYPE = "printer"; CATEGORY = "Printers"; ICON = "🖨️"
    BOOT_SECONDS = (20, 40)
    COLORS = ("black", "cyan", "magenta", "yellow")
    COMMANDS = {
        "print_test_page": {"label": "Print test page"},
        "clear_jam": {"label": "Clear paper jam"},
        "refill_paper": {"label": "Refill paper"},
        "replace_toner": {"label": "Replace toner", "params": {"color": {"type": "select", "options": list(COLORS), "default": "black"}}},
        "cancel_jobs": {"label": "Cancel all jobs"},
    }
    FAULTS = {
        "paper_jam": {"rate": 0.12, "severity": "critical", "message": "Paper jam in tray 2 / fuser area (13.B2)", "fix": "clear_jam"},
        "fuser_error": {"rate": 0.01, "severity": "critical", "message": "Fuser unit error 50.4 - service required"},
        "link_down": LINK_DOWN,
    }
    DAILY = ("pages_today", "jobs_today")

    def init_state(self):
        colors = self.COLORS if self.cfg.get("color", True) else ("black",)
        self.state.update(status="idle", toner={c: round(self.r(4, 100), 1) for c in colors},
                          paper=self.rng.randint(40, self.cfg.get("tray_capacity", 550)),
                          tray_capacity=self.cfg.get("tray_capacity", 550), queue_pages=0,
                          pages_total=self.rng.randint(5000, 150000), pages_today=0, jobs_today=0)
        self._acc = 0.0
        self._idle_since = self.now() - 900

    def update(self, dt, env):
        s = self.state
        if self.chance(self.cfg.get("jobs_per_hour", 18) * env["activity"], dt):
            s["queue_pages"] += self.rng.choice([1, 1, 1, 2, 3, 5, 8, 12, 25])
            s["jobs_today"] += 1
        blocked = self.has("paper_jam", "fuser_error") or s["paper"] <= 0 or min(s["toner"].values()) <= 0
        if blocked:
            s["status"] = "error" if self.has("paper_jam", "fuser_error") else "paused"
        elif s["queue_pages"] > 0:
            s["status"] = "printing"
            self._idle_since = self.now()
            self._acc += self.cfg.get("ppm", 35) / 60 * dt
            n = min(int(self._acc), s["queue_pages"], s["paper"])
            self._acc -= int(self._acc)
            if n:
                s["queue_pages"] -= n; s["paper"] -= n; s["pages_total"] += n; s["pages_today"] += n
                for c in s["toner"]:
                    s["toner"][c] = max(0.0, s["toner"][c] - n * (0.02 if c == "black" else 0.012) * self.r(0.5, 1.5))
        else:
            s["status"] = "sleep" if self.now() - self._idle_since > 300 else "idle"
        self.standby = s["status"] == "sleep"

    def checks(self):
        s, out = self.state, []
        if s["paper"] <= 0:
            out.append(("paper", "critical", "Out of paper"))
        elif s["paper"] < 50:
            out.append(("paper", "warning", f"Paper low ({s['paper']} sheets)"))
        for c, v in s["toner"].items():
            if v <= 0:
                out.append((f"toner_{c}", "critical", f"{c.title()} toner empty"))
            elif v < 10:
                out.append((f"toner_{c}", "warning", f"{c.title()} toner low ({v:.0f}%)"))
        return out

    def display(self):
        s = self.state
        toner = " ".join(f"{c[0].upper()}{v:.0f}" for c, v in s["toner"].items())
        return [["Status", s["status"]], ["Toner %", toner], ["Paper", f"{s['paper']}/{s['tray_capacity']}"],
                ["Queue", f"{s['queue_pages']} pg"], ["Today", f"{s['pages_today']} pg"]]

    DATA_HINT = '{"title": "Quarterly report", "document": "Hello from the network!\\nLine 2", "copies": 1}'

    def on_data(self, payload):
        doc = payload if isinstance(payload, dict) else {"document": str(payload)}
        text = str(doc.get("document", ""))
        copies = int(clamp(int(doc.get("copies", 1) or 1), 1, 50))
        pages = max(1, math.ceil(len(text.splitlines() or [""]) / 60)) * copies
        title = str(doc.get("title", "document"))
        path = self.company.write_output(self, title, "txt",
                                         f"=== {self.name} | job '{title}' | {copies} copies | {pages} pages ===\n\n{text}\n")
        self.state["queue_pages"] += pages
        self.state["jobs_today"] += 1
        return {"job": title, "pages": pages, "queued_pages": self.state["queue_pages"], "output_file": path}

    def cmd_print_test_page(self):
        self.state["queue_pages"] += 1

    def cmd_clear_jam(self):
        if not self.clear_fault("paper_jam", "jam cleared"):
            raise CommandError("No paper jam detected")

    def cmd_refill_paper(self):
        self.state["paper"] = self.state["tray_capacity"]

    def cmd_replace_toner(self, color):
        if color not in self.state["toner"]:
            raise CommandError(f"This printer has no {color} toner")
        self.state["toner"][color] = 100.0

    def cmd_cancel_jobs(self):
        n = self.state["queue_pages"]
        self.state["queue_pages"] = 0
        return {"cancelled_pages": n}


class LabelPrinter(Device):
    TYPE = "label_printer"; CATEGORY = "Printers"; ICON = "🏷️"
    COMMANDS = {"reload_roll": {"label": "Load new label roll"}, "replace_ribbon": {"label": "Replace ribbon"},
                "clear_jam": {"label": "Clear label jam"}, "print_test_label": {"label": "Print test label"}}
    FAULTS = {"label_jam": {"rate": 0.1, "severity": "critical", "message": "Label jam at print head", "fix": "clear_jam"},
              "head_dirty": {"rate": 0.03, "severity": "warning", "message": "Print head dirty - barcodes failing verification", "auto": (300, 900)},
              "link_down": LINK_DOWN}
    DAILY = ("labels_today",)

    def init_state(self):
        roll = self.cfg.get("roll_size", 1000)
        self.state.update(labels_left=self.rng.randint(30, roll), roll_size=roll, ribbon_pct=self.r(5, 100),
                          labels_today=0, labels_total=self.rng.randint(10000, 400000), media=self.cfg.get("media", "100x150 mm"))

    def update(self, dt, env):
        s = self.state
        if self.has("label_jam") or s["labels_left"] <= 0 or s["ribbon_pct"] <= 0:
            return
        if self.chance(self.cfg.get("labels_per_hour", 150) * env["activity"], dt):
            n = self.rng.randint(1, 4)
            n = min(n, s["labels_left"])
            s["labels_left"] -= n; s["labels_today"] += n; s["labels_total"] += n
            s["ribbon_pct"] = max(0.0, s["ribbon_pct"] - n * 0.03)

    def checks(self):
        s, out = self.state, []
        if s["labels_left"] <= 0:
            out.append(("roll", "critical", "Label roll empty"))
        elif s["labels_left"] < 50:
            out.append(("roll", "warning", f"Label roll low ({s['labels_left']} left)"))
        if s["ribbon_pct"] < 5:
            out.append(("ribbon", "warning", f"Ribbon almost used up ({s['ribbon_pct']:.0f}%)"))
        return out

    def display(self):
        s = self.state
        return [["Labels left", s["labels_left"]], ["Ribbon", f"{s['ribbon_pct']:.0f}%"], ["Today", s["labels_today"]], ["Media", s["media"]]]

    DATA_HINT = '{"label": "SKU 4471-B | Lot 2026-12 | Qty 24", "count": 2}'

    def on_data(self, payload):
        lab = payload if isinstance(payload, dict) else {"label": str(payload)}
        text = str(lab.get("label") or lab.get("document") or "")
        n = int(clamp(int(lab.get("count", 1) or 1), 1, 500))
        s = self.state
        if self.has("label_jam") or s["labels_left"] < n:
            raise CommandError("Cannot print - jam or not enough labels on roll")
        s["labels_left"] -= n; s["labels_today"] += n; s["labels_total"] += n
        border = "+" + "-" * (max(20, len(text)) + 2) + "+"
        art = f"{border}\n| {text.ljust(max(20, len(text)))} |\n| {'|| ||| | || ||| |'.ljust(max(20, len(text)))} |\n{border}\n"
        path = self.company.write_output(self, "label", "txt", art * n)
        return {"printed": n, "labels_left": s["labels_left"], "output_file": path}

    def cmd_reload_roll(self):
        self.state["labels_left"] = self.state["roll_size"]

    def cmd_replace_ribbon(self):
        self.state["ribbon_pct"] = 100.0

    def cmd_clear_jam(self):
        if not self.clear_fault("label_jam", "jam cleared"):
            raise CommandError("No jam detected")

    def cmd_print_test_label(self):
        self.state["labels_left"] = max(0, self.state["labels_left"] - 1)


# =========================================================== power
class Ups(Device):
    TYPE = "ups"; CATEGORY = "Power"; ICON = "🔋"
    COMMANDS = {"self_test": {"label": "Run battery self-test"}, "silence_alarm": {"label": "Silence beeper"}}
    FAULTS = {"battery_degraded": {"rate": 0.01, "severity": "warning", "message": "Battery health below 60% - replacement recommended"},
              "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(source="mains", battery_pct=100.0, load_pct=self.r(25, 55), runtime_min=30.0,
                          input_v=230.0, output_v=230.0, temp_c=27.0, capacity_va=self.cfg.get("capacity_va", 10000))
        self._test_until = 0.0

    def update(self, dt, env):
        s = self.state
        testing = self.now() < self._test_until
        on_batt = (not env["mains_ok"]) or testing
        s["source"] = "battery (self-test)" if testing and env["mains_ok"] else ("battery" if on_batt else "mains")
        s["input_v"] = 0.0 if not env["mains_ok"] else 230 + self.r(-4, 4)
        s["load_pct"] = clamp(s["load_pct"] + self.r(-0.5, 0.5), 10, 95)
        health = 0.55 if "battery_degraded" in self.faults else 1.0
        full_runtime = 40 * health * (50 / s["load_pct"])
        if on_batt:
            s["battery_pct"] = max(0.0, s["battery_pct"] - 100 / (full_runtime * 60) * dt)
        else:
            s["battery_pct"] = min(100.0, s["battery_pct"] + 0.15 * dt)
        s["runtime_min"] = full_runtime * s["battery_pct"] / 100
        s["temp_c"] = approach(s["temp_c"], 25 + s["load_pct"] / 10, 0.02, dt)

    def checks(self):
        s = self.state
        if s["source"] == "battery":
            sev = "critical" if s["battery_pct"] < 40 else "warning"
            return [("onbatt", sev, f"On battery - {s['battery_pct']:.0f}% left, ~{s['runtime_min']:.0f} min runtime")]
        return []

    def display(self):
        s = self.state
        return [["Source", s["source"]], ["Battery", f"{s['battery_pct']:.0f}%"], ["Load", f"{s['load_pct']:.0f}%"],
                ["Runtime", f"{s['runtime_min']:.0f} min"], ["Input", f"{s['input_v']:.0f} V"]]

    def cmd_self_test(self):
        self._test_until = self.now() + 10
        return {"self_test": "running", "duration_s": 10}

    def cmd_silence_alarm(self):
        return {"beeper": "silenced"}


class Pdu(Device):
    TYPE = "pdu"; CATEGORY = "Power"; ICON = "🔌"
    COMMANDS = {"cycle_outlet": {"label": "Power-cycle outlet", "params": {"outlet": {"type": "number", "default": 1, "min": 1, "max": 24}}},
                "outlet_off": {"label": "Switch outlet off", "params": {"outlet": {"type": "number", "default": 1, "min": 1, "max": 24}}},
                "outlet_on": {"label": "Switch outlet on", "params": {"outlet": {"type": "number", "default": 1, "min": 1, "max": 24}}}}
    FAULTS = {"breaker_trip": {"rate": 0.005, "severity": "critical", "message": "Branch breaker B2 tripped"}, "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(current_a=4.0, power_kw=0.9, voltage_v=230.0, max_a=self.cfg.get("max_a", 32), outlets=self.cfg.get("outlets", 24),
                          outlets_off=[])

    def update(self, dt, env):
        s = self.state
        rack = self.cfg.get("rack")
        w = sum(d.state.get("power_w", 0) for d in self.company.devices.values()
                if d.cfg.get("rack") == rack and d.TYPE != "pdu" and d.powered) / max(1, self.cfg.get("feeds", 2))
        w += self.cfg.get("other_load_w", 300)
        s["power_kw"] = w / 1000
        s["voltage_v"] = 230 + self.r(-3, 3)
        s["current_a"] = w / s["voltage_v"]

    def checks(self):
        s = self.state
        if s["current_a"] > 0.8 * s["max_a"]:
            return [("amps", "warning", f"Current {s['current_a']:.1f} A exceeds 80% of {s['max_a']} A rating")]
        return []

    def display(self):
        s = self.state
        return [["Load", f"{s['power_kw']:.2f} kW"], ["Current", f"{s['current_a']:.1f}/{s['max_a']} A"], ["Voltage", f"{s['voltage_v']:.0f} V"]]

    def cmd_cycle_outlet(self, outlet):
        o = int(outlet)
        fed = [d for d in self.company.devices.values() if d is not self and (
            (d.cfg.get("pdu") == self.id and int(d.cfg.get("outlet", -1)) == o) or
            (d.cfg.get("pdu_b") == self.id and int(d.cfg.get("outlet_b", -1)) == o))]
        down = [d.id for d in fed if d.lose_power_feed(self.id)]
        return {"outlet": o, "cycled": True, "devices": [d.id for d in fed], "went_down": down}

    def fed_by(self, outlet):
        o = int(outlet)
        return [d.id for d in self.company.devices.values() if d is not self and (
            (d.cfg.get("pdu") == self.id and int(d.cfg.get("outlet", -1)) == o) or
            (d.cfg.get("pdu_b") == self.id and int(d.cfg.get("outlet_b", -1)) == o))]

    def cmd_outlet_off(self, outlet):
        o = int(outlet)
        if o not in self.state["outlets_off"]:
            self.state["outlets_off"] = sorted(self.state["outlets_off"] + [o])
        return {"outlet": o, "on": False, "feeds": self.fed_by(o)}

    def cmd_outlet_on(self, outlet):
        o = int(outlet)
        self.state["outlets_off"] = [x for x in self.state["outlets_off"] if x != o]
        return {"outlet": o, "on": True, "feeds": self.fed_by(o)}

    def outlet_live(self, outlet):
        """Does this outlet deliver power? (PDU powered, breaker closed, outlet switched on)."""
        return self.powered and "breaker_trip" not in self.faults and int(outlet) not in self.state.get("outlets_off", [])


class Generator(Device):
    TYPE = "generator"; CATEGORY = "Power"; ICON = "⛽"
    COMMANDS = {"start_test": {"label": "Start test run (60 s)"}, "stop": {"label": "Stop engine"}, "refuel": {"label": "Refuel tank"}}
    FAULTS = {"start_failure": {"rate": 0.004, "severity": "critical", "message": "Engine failed to start - starter battery low"},
              "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(running=False, mode="standby", fuel_pct=self.r(55, 98), coolant_c=35.0, output_kw=0.0,
                          run_hours=self.r(80, 900), battery_v=self.r(12.6, 13.4), tank_l=self.cfg.get("tank_l", 2000))
        self._test_until = 0.0
        self._outage_since = None

    def update(self, dt, env):
        s = self.state
        now = self.now()
        if env["outage"]:
            self._outage_since = self._outage_since or now
        else:
            self._outage_since = None
        want = (self._outage_since and now - self._outage_since > 8) or now < self._test_until
        s["running"] = bool(want) and "start_failure" not in self.faults and s["fuel_pct"] > 0
        s["mode"] = "emergency" if s["running"] and env["outage"] else ("test" if s["running"] else "standby")
        if s["running"]:
            s["output_kw"] = self.cfg.get("rated_kw", 250) * (0.55 if env["outage"] else 0.1) * self.r(0.9, 1.1)
            s["fuel_pct"] = max(0.0, s["fuel_pct"] - 0.004 * dt)
            s["run_hours"] += dt / 3600
            s["coolant_c"] = approach(s["coolant_c"], 85, 0.03, dt)
        else:
            s["output_kw"] = 0.0
            s["coolant_c"] = approach(s["coolant_c"], 35, 0.01, dt)

    def checks(self):
        s = self.state
        if s["fuel_pct"] < 25:
            return [("fuel", "warning", f"Diesel tank at {s['fuel_pct']:.0f}%")]
        return []

    def display(self):
        s = self.state
        return [["Mode", s["mode"]], ["Output", f"{s['output_kw']:.0f} kW"], ["Fuel", f"{s['fuel_pct']:.0f}%"], ["Coolant", f"{s['coolant_c']:.0f} °C"]]

    def cmd_start_test(self):
        self._test_until = self.now() + 60

    def cmd_stop(self):
        self._test_until = 0.0

    def cmd_refuel(self):
        self.state["fuel_pct"] = 100.0
