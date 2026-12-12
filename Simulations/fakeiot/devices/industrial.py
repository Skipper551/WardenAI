"""Engineering / manufacturing devices: CNC, 3D printers, PLCs, robots, compressors, lasers, chargers."""
from __future__ import annotations


from .base import Device, CommandError, LINK_DOWN, approach, clamp, onoff


def shift_running(env):
    return env["activity"] > 0.3


class CncMachine(Device):
    TYPE = "cnc_machine"; CATEGORY = "Production"; ICON = "⚙️"
    BOOT_SECONDS = (30, 60)
    PROGRAMS = ["O1001 BRACKET-A", "O1002 FLANGE-80", "O2040 HOUSING-R3", "O3100 SHAFT-22", "O4410 GEAR-BLANK", "O5002 MANIFOLD"]
    COMMANDS = {
        "start_program": {"label": "Load & start program", "params": {"program": {"type": "select", "options": PROGRAMS, "default": PROGRAMS[0]}}},
        "feed_hold": {"label": "Feed hold (stop)"},
        "reset_alarm": {"label": "Reset alarm"},
        "replace_tool": {"label": "Replace worn tool"},
        "refill_coolant": {"label": "Top up coolant"},
    }
    FAULTS = {
        "tool_breakage": {"rate": 0.04, "severity": "critical", "message": "Tool breakage detected (T07) - spindle stopped", "fix": "replace_tool"},
        "spindle_overload": {"rate": 0.04, "severity": "critical", "message": "Alarm 1004: spindle load > 120%", "fix": "reset_alarm"},
        "emergency_stop": {"rate": 0.01, "severity": "critical", "message": "EMERGENCY STOP pressed", "fix": "reset_alarm"},
        "link_down": LINK_DOWN,
    }
    DAILY = ("parts_today",)

    def init_state(self):
        self.state.update(status="idle", program=self.rng.choice(self.PROGRAMS), cycle_pct=0.0, spindle_rpm=0,
                          spindle_load_pct=0.0, feed_override_pct=100, parts_today=0, parts_total=self.rng.randint(5000, 90000),
                          tool_wear_pct=self.r(5, 85), coolant_pct=self.r(25, 100), power_kw=1.0,
                          axes={"X": 0.0, "Y": 0.0, "Z": 100.0})
        self._hold = False

    def update(self, dt, env):
        s = self.state
        alarm = self.has("tool_breakage", "spindle_overload", "emergency_stop")
        if alarm:
            s["status"] = "alarm"
        elif self._hold or not shift_running(env):
            s["status"] = "idle"
        elif s["coolant_pct"] < 5:
            s["status"] = "stopped - coolant"
        else:
            s["status"] = "running"
        if s["status"] == "running":
            s["cycle_pct"] += dt * 100 / self.cfg.get("cycle_s", 180)
            s["spindle_rpm"] = int(self.cfg.get("max_rpm", 12000) * self.r(0.45, 0.6))
            s["spindle_load_pct"] = clamp(35 + s["tool_wear_pct"] * 0.4 + self.r(-8, 8), 0, 150)
            s["tool_wear_pct"] = min(100.0, s["tool_wear_pct"] + 0.004 * dt)
            s["coolant_pct"] = max(0.0, s["coolant_pct"] - 0.002 * dt)
            s["power_kw"] = 4 + s["spindle_load_pct"] / 100 * self.cfg.get("spindle_kw", 18)
            for a in s["axes"]:
                s["axes"][a] = round(self.r(-250, 250), 3)
            if s["cycle_pct"] >= 100:
                s["cycle_pct"] = 0.0
                s["parts_today"] += 1
                s["parts_total"] += 1
        else:
            s.update(spindle_rpm=0, spindle_load_pct=0.0, power_kw=0.8)
        self.standby = s["status"] == "idle"

    def checks(self):
        s, out = self.state, []
        if s["tool_wear_pct"] > 90:
            out.append(("tool", "warning", f"Tool wear {s['tool_wear_pct']:.0f}% - schedule tool change"))
        if s["coolant_pct"] < 15:
            out.append(("coolant", "warning" if s["coolant_pct"] >= 5 else "critical", f"Coolant level {s['coolant_pct']:.0f}%"))
        return out

    def display(self):
        s = self.state
        return [["Status", s["status"]], ["Program", s["program"].split(" ")[0]], ["Cycle", f"{s['cycle_pct']:.0f}%"],
                ["Spindle", f"{s['spindle_rpm']} rpm"], ["Parts today", s["parts_today"]], ["Tool wear", f"{s['tool_wear_pct']:.0f}%"]]

    DATA_HINT = '{"program": "O7777 CUSTOM-PART", "gcode": "G21 G90\\nT1 M6\\nS8000 M3\\nG0 X0 Y0\\nG1 Z-2 F300\\nM30"}'

    def on_data(self, payload):
        """Upload an NC program (G-code) to the controller memory and start it."""
        p = payload if isinstance(payload, dict) else {"gcode": str(payload)}
        name = str(p.get("program") or f"O{self.rng.randint(6000, 9999)} UPLOAD")
        code = str(p.get("gcode", ""))
        path = self.company.write_output(self, name.replace(" ", "_"), "nc", code)
        if name not in self.PROGRAMS:
            self.PROGRAMS = self.PROGRAMS + [name]
        self.cmd_start_program(name)
        return {"program": name, "blocks": len(code.splitlines()), "saved_to": path, "status": "started"}

    def cmd_start_program(self, program):
        if self.has("tool_breakage", "spindle_overload", "emergency_stop"):
            raise CommandError("Machine in alarm - reset first")
        self.state.update(program=program, cycle_pct=0.0)
        self._hold = False

    def cmd_feed_hold(self):
        self._hold = True

    def cmd_reset_alarm(self):
        cleared = self.clear_fault("spindle_overload", "alarm reset") | self.clear_fault("emergency_stop", "E-stop released & reset")
        if not cleared:
            raise CommandError("No resettable alarm active (tool breakage needs a tool change)")

    def cmd_replace_tool(self):
        self.state["tool_wear_pct"] = 0.0
        self.clear_fault("tool_breakage", "tool replaced")

    def cmd_refill_coolant(self):
        self.state["coolant_pct"] = 100.0


class Printer3D(Device):
    TYPE = "printer_3d"; CATEGORY = "Production"; ICON = "🧱"
    JOBS = ["sensor-mount_v4.gcode", "drone-arm-L.gcode", "jig-clamp-12mm.gcode", "enclosure-lid.gcode",
            "prototype-gearbox.gcode", "cable-guide-x20.gcode", "fixture-plate.gcode"]
    COMMANDS = {
        "start_print": {"label": "Start print", "params": {"job": {"type": "select", "options": JOBS, "default": JOBS[0]}}},
        "pause": {"label": "Pause"}, "resume": {"label": "Resume"}, "cancel": {"label": "Cancel print"},
        "remove_part": {"label": "Part removed - clear bed"}, "load_filament": {"label": "Load new spool"},
        "clean_nozzle": {"label": "Clean nozzle"},
    }
    FAULTS = {
        "filament_runout": {"rate": 0.04, "severity": "warning", "message": "Filament run-out sensor triggered - print paused", "fix": "load_filament"},
        "nozzle_clog": {"rate": 0.03, "severity": "critical", "message": "Extruder clog detected - no flow", "fix": "clean_nozzle"},
        "thermal_runaway": {"rate": 0.004, "severity": "critical", "message": "Thermal runaway protection - heaters disabled"},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        self.state.update(status="idle", job=None, progress_pct=0.0, layer=0, layers=0, nozzle_c=25.0, bed_c=25.0,
                          material=self.cfg.get("material", "PETG"), filament_g=self.r(80, 1000), time_left_min=0,
                          prints_total=self.rng.randint(100, 4000))
        self._paused = False
        if self.rng.random() < 0.6:
            self._start(self.rng.choice(self.JOBS), self.r(0, 80))

    def _start(self, job, progress=0.0):
        self.state.update(status="printing", job=job, progress_pct=progress, layers=self.rng.randint(150, 900))
        self._paused = False

    def update(self, dt, env):
        s = self.state
        heating = s["status"] == "printing" and not self.has("thermal_runaway")
        s["nozzle_c"] = approach(s["nozzle_c"], self.cfg.get("nozzle_c", 240) if heating else 25, 0.1, dt)
        s["bed_c"] = approach(s["bed_c"], self.cfg.get("bed_c", 80) if heating else 25, 0.03, dt)
        if s["status"] == "printing":
            if self.has("filament_runout", "nozzle_clog", "thermal_runaway") or self._paused or s["filament_g"] <= 0:
                return
            if s["nozzle_c"] > self.cfg.get("nozzle_c", 240) - 10:
                s["progress_pct"] += dt * 100 / self.cfg.get("job_s", 1800)
                s["filament_g"] = max(0.0, s["filament_g"] - 0.02 * dt)
                s["layer"] = int(s["layers"] * s["progress_pct"] / 100)
                s["time_left_min"] = int((100 - s["progress_pct"]) / 100 * self.cfg.get("job_s", 1800) / 60)
            if s["progress_pct"] >= 100:
                s.update(status="done - remove part", progress_pct=100.0, time_left_min=0)
                s["prints_total"] += 1
                self.log("info", f"Print finished: {s['job']}")
        elif s["status"] == "idle" and shift_running(env) and self.chance(2, dt):
            self._start(self.rng.choice(self.JOBS))
        self.standby = s["status"] == "idle"

    def checks(self):
        if self.state["filament_g"] < 50:
            return [("filament", "warning", f"Spool almost empty ({self.state['filament_g']:.0f} g)")]
        return []

    def display(self):
        s = self.state
        return [["Status", "paused" if self._paused else s["status"]], ["Job", (s["job"] or "-").replace(".gcode", "")],
                ["Progress", f"{s['progress_pct']:.0f}%"], ["Nozzle/Bed", f"{s['nozzle_c']:.0f}/{s['bed_c']:.0f} °C"],
                ["Filament", f"{s['filament_g']:.0f} g {s['material']}"]]

    DATA_HINT = '{"job": "my-part.gcode", "gcode": "G28\\nM104 S240\\nG1 X10 Y10 E5"}'

    def on_data(self, payload):
        p = payload if isinstance(payload, dict) else {"gcode": str(payload)}
        job = str(p.get("job", "upload.gcode"))
        path = self.company.write_output(self, job.replace(".gcode", ""), "gcode", str(p.get("gcode", "")))
        self.cmd_start_print(job)
        return {"job": job, "saved_to": path, "status": "printing"}

    def cmd_start_print(self, job):
        if self.state["status"] not in ("idle",):
            raise CommandError(f"Printer busy ({self.state['status']})")
        self._start(job)

    def cmd_pause(self): self._paused = True
    def cmd_resume(self): self._paused = False

    def cmd_cancel(self):
        self.state.update(status="idle", job=None, progress_pct=0.0, layer=0)

    def cmd_remove_part(self):
        self.state.update(status="idle", job=None, progress_pct=0.0, layer=0)

    def cmd_load_filament(self):
        self.state["filament_g"] = 1000.0
        self.clear_fault("filament_runout", "new spool loaded")

    def cmd_clean_nozzle(self):
        self.clear_fault("nozzle_clog", "nozzle cleaned")


class Plc(Device):
    TYPE = "plc"; CATEGORY = "Automation"; ICON = "🎛️"
    COMMANDS = {"set_mode": {"label": "Set CPU mode", "params": {"mode": {"type": "select", "options": ["RUN", "STOP"], "default": "RUN"}}},
                "acknowledge": {"label": "Acknowledge diagnostics"}}
    FAULTS = {
        "io_module_fault": {"rate": 0.015, "severity": "critical", "message": "I/O module slot 4 not responding (bus fault)"},
        "watchdog": {"rate": 0.01, "severity": "critical", "message": "CPU STOP - cycle time watchdog exceeded", "reboot_fixes": True},
        "sensor_out_of_range": {"rate": 0.05, "severity": "warning", "message": "Analog input AI2 out of range (wire break?)", "fix": "acknowledge"},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        self.state.update(mode="RUN", program=self.cfg.get("program", "LINE_CTRL_v3.2"), scan_time_ms=8.0,
                          cycles=self.rng.randint(10**6, 10**8), io_points=self.cfg.get("io_points", 128),
                          tags={"conveyor_speed_mpm": 12.0, "tank_level_pct": 60.0, "line_pressure_bar": 6.2, "motor_current_a": 14.0,
                                "good_count": 0, "reject_count": 0})

    def update(self, dt, env):
        s, t = self.state, self.state["tags"]
        if self.has("watchdog"):
            s["mode"] = "STOP"
        if s["mode"] != "RUN":
            t["conveyor_speed_mpm"] = 0.0
            t["motor_current_a"] = 0.0
            return
        run = shift_running(env)
        s["scan_time_ms"] = self.r(6, 11)
        s["cycles"] += int(dt * 1000 / s["scan_time_ms"])
        t["conveyor_speed_mpm"] = approach(t["conveyor_speed_mpm"], 12.0 if run else 0.0, 0.2, dt)
        t["motor_current_a"] = t["conveyor_speed_mpm"] * 1.15 + self.r(-0.3, 0.3)
        t["tank_level_pct"] = clamp(t["tank_level_pct"] + self.r(-0.3, 0.3), 5, 98)
        t["line_pressure_bar"] = clamp(env.get("air_pressure_bar", 6.5) - 0.3 + self.r(-0.05, 0.05), 0, 10)
        if run and self.chance(400, dt):
            if self.rng.random() < 0.97:
                t["good_count"] += 1
            else:
                t["reject_count"] += 1

    def display(self):
        s, t = self.state, self.state["tags"]
        return [["Mode", s["mode"]], ["Scan", f"{s['scan_time_ms']:.1f} ms"], ["Conveyor", f"{t['conveyor_speed_mpm']:.1f} m/min"],
                ["Good/Reject", f"{t['good_count']}/{t['reject_count']}"]]

    def cmd_set_mode(self, mode):
        if mode == "RUN" and self.has("watchdog", "io_module_fault"):
            raise CommandError("Cannot go to RUN with active hardware fault")
        self.state["mode"] = mode

    def cmd_acknowledge(self):
        self.clear_fault("sensor_out_of_range", "acknowledged")

    def on_boot(self):
        self.state["mode"] = "RUN"


class RobotArm(Device):
    TYPE = "robot_arm"; CATEGORY = "Automation"; ICON = "🦾"
    TASKS = ["Pick & place", "Welding seam W2", "Palletising", "Machine tending CNC", "Screwdriving", "Deburring"]
    COMMANDS = {"start": {"label": "Start automatic"}, "stop": {"label": "Stop"}, "home": {"label": "Move to home position"},
                "reset_and_resume": {"label": "Reset protective stop & resume"}}
    FAULTS = {
        "collision": {"rate": 0.03, "severity": "critical", "message": "Protective stop - collision detected on joint 3", "fix": "reset_and_resume"},
        "safety_zone": {"rate": 0.06, "severity": "warning", "message": "Person entered safety zone - reduced speed", "auto": (15, 90)},
        "encoder_error": {"rate": 0.004, "severity": "critical", "message": "Joint 5 encoder mismatch - service required"},
        "link_down": LINK_DOWN,
    }
    DAILY = ("cycles_today",)

    def init_state(self):
        self.state.update(mode="auto", task=self.cfg.get("task", self.rng.choice(self.TASKS)), cycles_today=0,
                          cycle_time_s=self.cfg.get("cycle_s", 22), speed_pct=100, payload_kg=self.cfg.get("payload_kg", 8),
                          joint_temps_c=[35.0] * 6, power_w=300.0, status="running")
        self._acc = 0.0
        self._stopped = False

    def update(self, dt, env):
        s = self.state
        if self.has("collision", "encoder_error"):
            s["mode"] = "protective stop"
        elif self._stopped or not shift_running(env):
            s["mode"] = "stopped"
        else:
            s["mode"] = "auto"
        moving = s["mode"] == "auto"
        s["status"] = "running" if moving else s["mode"]
        s["speed_pct"] = (25 if "safety_zone" in self.faults else 100) if moving else 0
        if moving:
            self._acc += dt * s["speed_pct"] / 100
            if self._acc >= s["cycle_time_s"]:
                self._acc = 0.0
                s["cycles_today"] += 1
        s["joint_temps_c"] = [approach(t, (48 if moving else 30) + self.r(-1, 1), 0.01, dt) for t in s["joint_temps_c"]]
        s["power_w"] = (900 * s["speed_pct"] / 100 + 150) if moving else 120
        self.standby = s["mode"] == "stopped"

    def display(self):
        s = self.state
        return [["Mode", s["mode"]], ["Task", s["task"]], ["Speed", f"{s['speed_pct']}%"], ["Cycles today", s["cycles_today"]],
                ["Max joint", f"{max(s['joint_temps_c']):.0f} °C"]]

    def cmd_start(self):
        if self.has("collision", "encoder_error"):
            raise CommandError("Protective stop active")
        self._stopped = False

    def cmd_stop(self): self._stopped = True
    def cmd_home(self): self._acc = 0.0

    def cmd_reset_and_resume(self):
        if not self.clear_fault("collision", "reset by operator"):
            raise CommandError("No protective stop to reset")
        self._stopped = False


class AirCompressor(Device):
    TYPE = "air_compressor"; CATEGORY = "Utilities"; ICON = "🗜️"
    COMMANDS = {"set_pressure": {"label": "Set target pressure", "params": {"value": {"type": "number", "default": 7.5, "min": 5, "max": 10, "unit": "bar"}}},
                "start": {"label": "Start"}, "stop": {"label": "Stop"}, "drain": {"label": "Open condensate drain"}}
    FAULTS = {"overheat": {"rate": 0.02, "severity": "critical", "message": "Airend overtemperature - compressor tripped", "auto": (90, 300)},
              "drain_blocked": {"rate": 0.03, "severity": "warning", "message": "Condensate drain blocked", "fix": "drain"},
              "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(pressure_bar=7.0, target_bar=self.cfg.get("target_bar", 7.5), loaded=False, enabled=True,
                          motor_c=60.0, flow_m3min=0.0, power_kw=2.0, run_hours=self.r(2000, 30000), rated_kw=self.cfg.get("rated_kw", 37))

    def update(self, dt, env):
        s = self.state
        demand = 0.02 + 0.12 * env["activity"] + self.r(0, 0.02)
        running = s["enabled"] and "overheat" not in self.faults
        if s["pressure_bar"] < s["target_bar"] - 0.6:
            s["loaded"] = running
        elif s["pressure_bar"] > s["target_bar"] + 0.3 or not running:
            s["loaded"] = False
        s["pressure_bar"] = max(0.0, s["pressure_bar"] + (0.18 if s["loaded"] else 0) * dt - demand * dt)
        s["flow_m3min"] = s["rated_kw"] / 6.5 if s["loaded"] else 0.0
        s["power_kw"] = s["rated_kw"] * (1.0 if s["loaded"] else 0.25 if running else 0)
        s["motor_c"] = approach(s["motor_c"], 85 if s["loaded"] else 45, 0.02, dt)
        if running:
            s["run_hours"] += dt / 3600

    def checks(self):
        p = self.state["pressure_bar"]
        if p < 5.0:
            return [("pressure", "critical" if p < 4 else "warning", f"Plant air pressure low ({p:.1f} bar)")]
        return []

    def display(self):
        s = self.state
        return [["Pressure", f"{s['pressure_bar']:.1f} bar"], ["State", "loaded" if s["loaded"] else ("unloaded" if s["enabled"] else "stopped")],
                ["Power", f"{s['power_kw']:.0f} kW"], ["Motor", f"{s['motor_c']:.0f} °C"]]

    def cmd_set_pressure(self, value): self.state["target_bar"] = round(value, 1)
    def cmd_start(self): self.state["enabled"] = True
    def cmd_stop(self): self.state["enabled"] = False
    def cmd_drain(self): self.clear_fault("drain_blocked", "drain cleared")


class LaserCutter(Device):
    TYPE = "laser_cutter"; CATEGORY = "Production"; ICON = "🔦"
    JOBS = ["S235 3mm - brackets nest 14", "Stainless 1.5mm - covers", "Alu 4mm - panels", "S355 8mm - base plates"]
    COMMANDS = {"start_job": {"label": "Start nesting job", "params": {"job": {"type": "select", "options": JOBS, "default": JOBS[0]}}},
                "stop": {"label": "Stop"}, "clean_lens": {"label": "Clean protective lens"}}
    FAULTS = {"chiller_fault": {"rate": 0.015, "severity": "critical", "message": "Laser chiller flow alarm - laser source disabled"},
              "lens_dirty": {"rate": 0.04, "severity": "warning", "message": "Protective window contaminated - cut quality dropping", "fix": "clean_lens"},
              "link_down": LINK_DOWN}
    DAILY = ("sheets_today",)

    def init_state(self):
        self.state.update(status="idle", job=None, sheet_pct=0.0, sheets_today=0, laser_w=0, assist_gas="N2",
                          gas_bar=self.r(14, 18), chiller_c=21.0, source_kw=self.cfg.get("source_kw", 6))
        self._stopped = False

    def update(self, dt, env):
        s = self.state
        ok = not self.has("chiller_fault") and not self._stopped and shift_running(env)
        if ok:
            if not s["job"]:
                s["job"] = self.rng.choice(self.JOBS)
            s["status"] = "cutting"
            s["sheet_pct"] += dt * 100 / 240
            s["laser_w"] = int(s["source_kw"] * 1000 * self.r(0.7, 0.95))
            if s["sheet_pct"] >= 100:
                s["sheet_pct"] = 0.0
                s["sheets_today"] += 1
        else:
            s.update(status="alarm" if self.has("chiller_fault") else "idle", laser_w=0)
        s["chiller_c"] = approach(s["chiller_c"], 30 if self.has("chiller_fault") else 21, 0.02, dt)
        self.standby = s["status"] == "idle"

    def display(self):
        s = self.state
        return [["Status", s["status"]], ["Sheet", f"{s['sheet_pct']:.0f}%"], ["Laser", f"{s['laser_w']} W"],
                ["Sheets today", s["sheets_today"]], ["Chiller", f"{s['chiller_c']:.1f} °C"]]

    def cmd_start_job(self, job):
        self.state.update(job=job, sheet_pct=0.0)
        self._stopped = False

    def cmd_stop(self): self._stopped = True
    def cmd_clean_lens(self): self.clear_fault("lens_dirty", "lens cleaned")


class EvCharger(Device):
    TYPE = "ev_charger"; CATEGORY = "Power"; ICON = "🔋"
    COMMANDS = {"start_charge": {"label": "Start charging"}, "stop_charge": {"label": "Stop charging"}}
    FAULTS = {"ground_fault": {"rate": 0.008, "severity": "critical", "message": "Residual current (RCD) fault - charging blocked"},
              "link_down": LINK_DOWN}
    DAILY = ("energy_today_kwh",)

    def init_state(self):
        self.state.update(status="available", vehicle=None, soc_pct=None, power_kw=0.0, session_kwh=0.0,
                          energy_today_kwh=0.0, max_kw=self.cfg.get("max_kw", 22))

    def update(self, dt, env):
        s = self.state
        if s["status"] == "available" and self.chance(1.5 * env["activity"], dt):
            fleet = self.cfg.get("fleet", ["Vehicle"])
            s.update(status="charging", vehicle=self.rng.choice(fleet), soc_pct=self.r(10, 60), session_kwh=0.0)
        if s["status"] == "charging":
            if self.has("ground_fault"):
                s["power_kw"] = 0.0
                return
            s["power_kw"] = s["max_kw"] * (1.0 if s["soc_pct"] < 80 else 0.4) * self.r(0.95, 1.0)
            kwh = s["power_kw"] * dt / 3600
            s["session_kwh"] += kwh
            s["energy_today_kwh"] += kwh
            s["soc_pct"] = min(100.0, s["soc_pct"] + kwh / 0.6)
            if s["soc_pct"] >= 100:
                s.update(status="finished", power_kw=0.0)
        elif s["status"] == "finished" and self.chance(3, dt):
            s.update(status="available", vehicle=None, soc_pct=None)
        self.standby = s["status"] == "available"

    def display(self):
        s = self.state
        return [["Status", s["status"]], ["Vehicle", s["vehicle"] or "-"], ["SoC", f"{s['soc_pct']:.0f}%" if s["soc_pct"] is not None else "-"],
                ["Power", f"{s['power_kw']:.1f} kW"], ["Today", f"{s['energy_today_kwh']:.1f} kWh"]]

    def cmd_start_charge(self):
        if self.state["status"] == "available":
            raise CommandError("No vehicle connected")
        self.state["status"] = "charging"

    def cmd_stop_charge(self):
        self.state.update(status="finished", power_kw=0.0)
