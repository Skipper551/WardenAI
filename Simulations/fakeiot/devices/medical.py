"""Hospital / medical devices (all simulated - no real patient data, fake patient IDs only)."""
from __future__ import annotations


from .base import Device, CommandError, LINK_DOWN, RADIO_LOST, approach, clamp, onoff


class PatientMonitor(Device):
    TYPE = "patient_monitor"; CATEGORY = "Medical"; ICON = "🫀"
    COMMANDS = {"measure_nibp": {"label": "Measure blood pressure now"},
                "admit": {"label": "Admit patient", "params": {"patient_id": {"type": "text", "default": "PT-00000"}}},
                "discharge": {"label": "Discharge patient"},
                "silence_alarm": {"label": "Silence alarm (2 min)"}}
    FAULTS = {
        "lead_off": {"rate": 0.15, "severity": "warning", "message": "ECG lead off (LA)", "auto": (20, 120)},
        "spo2_probe_off": {"rate": 0.12, "severity": "warning", "message": "SpO2 probe off finger", "auto": (15, 90)},
        "desaturation": {"rate": 0.05, "severity": "critical", "message": "Patient desaturation episode", "auto": (40, 150)},
        "tachycardia": {"rate": 0.05, "severity": "critical", "message": "Tachycardia episode", "auto": (40, 150)},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        occupied = self.rng.random() < self.cfg.get("occupancy", 0.85)
        self._base = {"hr": self.r(60, 95), "spo2": self.r(94, 99), "rr": self.r(12, 20), "sys": self.r(105, 145), "temp": self.r(36.4, 37.6)}
        self.state.update(patient_id=f"PT-{self.rng.randint(10000, 99999)}" if occupied else None, bed=self.cfg.get("bed"),
                          hr_bpm=self._base["hr"], spo2_pct=self._base["spo2"], resp_rate=self._base["rr"],
                          nibp_sys=int(self._base["sys"]), nibp_dia=int(self._base["sys"] * 0.62), temp_c=self._base["temp"],
                          nibp_time=None, ecg_rhythm="Sinus rhythm")
        self._silence_until = 0.0
        self._nibp_next = self.now() + self.r(60, 900)

    def update(self, dt, env):
        s, b = self.state, self._base
        if not s["patient_id"]:
            self.standby = True
            s.update(hr_bpm=None, spo2_pct=None, resp_rate=None, ecg_rhythm="-")
            return
        self.standby = False
        hr_t = b["hr"] + (45 if "tachycardia" in self.faults else 0)
        sp_t = b["spo2"] - (12 if "desaturation" in self.faults else 0)
        s["hr_bpm"] = approach(s["hr_bpm"] or b["hr"], hr_t, 0.1, dt) + self.r(-1.5, 1.5)
        s["spo2_pct"] = clamp(approach(s["spo2_pct"] or b["spo2"], sp_t, 0.08, dt) + self.r(-0.3, 0.3), 50, 100)
        s["resp_rate"] = approach(s["resp_rate"] or b["rr"], b["rr"] + (6 if "desaturation" in self.faults else 0), 0.1, dt) + self.r(-0.3, 0.3)
        s["temp_c"] = approach(s["temp_c"], b["temp"], 0.001, dt)
        s["ecg_rhythm"] = "Sinus tachycardia" if s["hr_bpm"] > 110 else "Sinus rhythm"
        if self.now() > self._nibp_next:
            self.cmd_measure_nibp()

    def checks(self):
        s = self.state
        if not s["patient_id"] or self.now() < self._silence_until:
            return []
        out = []
        if s["spo2_pct"] is not None and s["spo2_pct"] < 90:
            out.append(("spo2", "critical", f"{s['bed']}: SpO2 LOW {s['spo2_pct']:.0f}%"))
        if s["hr_bpm"] is not None and s["hr_bpm"] > 120:
            out.append(("hr", "critical", f"{s['bed']}: HR HIGH {s['hr_bpm']:.0f} bpm"))
        return out

    def display(self):
        s = self.state
        if not s["patient_id"]:
            return [["Bed", s["bed"]], ["Patient", "- empty -"]]
        return [["Patient", s["patient_id"]], ["HR", f"{s['hr_bpm']:.0f} bpm"], ["SpO2", f"{s['spo2_pct']:.0f}%"],
                ["NIBP", f"{s['nibp_sys']}/{s['nibp_dia']}"], ["RR", f"{s['resp_rate']:.0f}/min"], ["Temp", f"{s['temp_c']:.1f} °C"]]

    DATA_HINT = '{"admit": "PT-12345"}'

    def on_data(self, payload):
        if isinstance(payload, dict) and payload.get("admit"):
            self.state["patient_id"] = str(payload["admit"])
            return {"admitted": self.state["patient_id"]}
        if isinstance(payload, dict) and payload.get("discharge"):
            self.state["patient_id"] = None
            return {"discharged": True}
        return {"accepted": True, "stored": "inbox"}

    def cmd_measure_nibp(self):
        s, b = self.state, self._base
        s["nibp_sys"] = int(b["sys"] + self.r(-8, 8))
        s["nibp_dia"] = int(s["nibp_sys"] * self.r(0.58, 0.68))
        s["nibp_time"] = self.company.clock.strftime("%H:%M")
        self._nibp_next = self.now() + 900
        return {"nibp": f"{s['nibp_sys']}/{s['nibp_dia']} mmHg"}

    def cmd_admit(self, patient_id):
        self.state["patient_id"] = patient_id

    def cmd_discharge(self):
        self.state["patient_id"] = None

    def cmd_silence_alarm(self):
        self._silence_until = self.now() + 120


class InfusionPump(Device):
    TYPE = "infusion_pump"; CATEGORY = "Medical"; ICON = "💉"
    DRUGS = ["Sodium chloride 0.9%", "Glucose 5%", "Ringer lactate", "Paracetamol 1g/100ml", "Metronidazole 500mg/100ml",
             "Ceftriaxone 2g/50ml", "Potassium chloride 20mmol/500ml"]
    COMMANDS = {"start": {"label": "Start infusion"}, "pause": {"label": "Pause"},
                "set_rate": {"label": "Set rate", "params": {"value": {"type": "number", "default": 100, "min": 1, "max": 999, "unit": "ml/h"}}},
                "titrate": {"label": "Titrate rate (+/- ml/h)", "params": {"delta_ml_h": {"type": "number", "default": 10, "min": -100, "max": 100, "unit": "ml/h"}}},
                "new_bag": {"label": "Hang new bag", "params": {"drug": {"type": "select", "options": DRUGS, "default": DRUGS[0]}}},
                "clear_occlusion": {"label": "Clear occlusion & restart"}, "clear_air": {"label": "Clear air-in-line & restart"}}
    FAULTS = {
        "occlusion": {"rate": 0.06, "severity": "critical", "message": "Downstream occlusion - infusion stopped", "fix": "clear_occlusion"},
        "air_in_line": {"rate": 0.04, "severity": "critical", "message": "Air in line detected - infusion stopped", "fix": "clear_air"},
        "link_down": RADIO_LOST,
    }

    def init_state(self):
        vtbi = self.rng.choice([100, 250, 500, 1000])
        self.state.update(status=self.rng.choice(["infusing", "infusing", "infusing", "idle"]), drug=self.rng.choice(self.DRUGS),
                          rate_ml_h=self.rng.choice([20, 42, 63, 83, 100, 125, 200]), vtbi_ml=vtbi, infused_ml=vtbi * self.r(0, 0.9),
                          battery_pct=self.r(40, 100), on_mains=True, bed=self.cfg.get("bed"))

    def update(self, dt, env):
        s = self.state
        if self.has("occlusion", "air_in_line"):
            s["status"] = "alarm"
        elif s["status"] == "alarm":
            s["status"] = "paused"
        if s["status"] == "infusing":
            s["infused_ml"] += s["rate_ml_h"] / 3600 * dt * 10   # simulation runs infusions 10x faster
            if s["infused_ml"] >= s["vtbi_ml"]:
                s.update(infused_ml=s["vtbi_ml"], status="complete (KVO)")
                self.log("info", f"Infusion complete at {s['bed']}")
        s["battery_pct"] = min(100.0, s["battery_pct"] + 0.01 * dt) if s["on_mains"] else max(0.0, s["battery_pct"] - 0.01 * dt)
        self.standby = s["status"] == "idle"

    def checks(self):
        s = self.state
        if s["status"].startswith("complete"):
            return [("complete", "warning", f"{s['bed']}: infusion complete - {s['drug']}")]
        if s["status"] == "infusing" and s["vtbi_ml"] - s["infused_ml"] < s["vtbi_ml"] * 0.05:
            return [("near_end", "warning", f"{s['bed']}: infusion near end")]
        return []

    def display(self):
        s = self.state
        return [["Status", s["status"]], ["Drug", s["drug"]], ["Rate", f"{s['rate_ml_h']:.0f} ml/h"],
                ["Infused", f"{s['infused_ml']:.0f}/{s['vtbi_ml']} ml"], ["Bed", s["bed"]]]

    DATA_HINT = '{"drug": "Glucose 5%", "rate_ml_h": 80, "vtbi_ml": 500, "start": true}'

    def on_data(self, payload):
        """Simulated medication order coming from the (fake) hospital system."""
        if not isinstance(payload, dict):
            raise CommandError('Send an order like {"drug": "Glucose 5%", "rate_ml_h": 80, "vtbi_ml": 500}')
        s = self.state
        if "drug" in payload:
            s.update(drug=str(payload["drug"]), infused_ml=0.0)
        if "rate_ml_h" in payload:
            s["rate_ml_h"] = clamp(float(payload["rate_ml_h"]), 1, 999)
        if "vtbi_ml" in payload:
            s["vtbi_ml"] = clamp(float(payload["vtbi_ml"]), 1, 5000)
        s["status"] = "infusing" if payload.get("start") and not self.has("occlusion", "air_in_line") else "paused"
        return {"drug": s["drug"], "rate_ml_h": s["rate_ml_h"], "vtbi_ml": s["vtbi_ml"], "status": s["status"]}

    def cmd_start(self):
        if self.has("occlusion", "air_in_line"):
            raise CommandError("Clear the alarm first")
        if self.state["infused_ml"] >= self.state["vtbi_ml"]:
            raise CommandError("Bag empty - hang a new bag")
        self.state["status"] = "infusing"

    def cmd_pause(self): self.state["status"] = "paused"
    def cmd_set_rate(self, value): self.state["rate_ml_h"] = round(value)

    def cmd_titrate(self, delta_ml_h):
        s = self.state
        s["rate_ml_h"] = int(clamp(round(s["rate_ml_h"] + delta_ml_h), 1, 999))
        return {"rate_ml_h": s["rate_ml_h"]}

    def cmd_new_bag(self, drug):
        self.state.update(drug=drug, infused_ml=0.0, vtbi_ml=self.rng.choice([100, 250, 500, 1000]), status="paused")

    def cmd_clear_occlusion(self):
        if self.clear_fault("occlusion", "line checked"):
            self.state["status"] = "infusing"

    def cmd_clear_air(self):
        if self.clear_fault("air_in_line", "air removed"):
            self.state["status"] = "infusing"


class Ventilator(Device):
    TYPE = "ventilator"; CATEGORY = "Medical"; ICON = "🫁"
    COMMANDS = {"set_fio2": {"label": "Set FiO2", "params": {"value": {"type": "number", "default": 40, "min": 21, "max": 100, "unit": "%"}}},
                "set_peep": {"label": "Set PEEP", "params": {"value": {"type": "number", "default": 5, "min": 0, "max": 20, "unit": "cmH2O"}}},
                "set_mode": {"label": "Set mode", "params": {"mode": {"type": "select", "options": ["VC-AC", "PC-AC", "SIMV", "CPAP/PS", "Standby"], "default": "VC-AC"}}},
                "acknowledge": {"label": "Acknowledge alarm"}}
    FAULTS = {
        "circuit_disconnect": {"rate": 0.02, "severity": "critical", "message": "Patient circuit disconnected - low pressure alarm", "fix": "acknowledge", "auto": (30, 90)},
        "high_pressure": {"rate": 0.05, "severity": "warning", "message": "High airway pressure (cough / secretions)", "auto": (10, 60)},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        self.state.update(mode=self.rng.choice(["VC-AC", "PC-AC", "SIMV", "Standby"]), fio2_pct=self.rng.choice([30, 35, 40, 50]),
                          peep_cmh2o=self.rng.choice([5, 6, 8, 10]), tidal_ml=450, rr_set=14, ppeak_cmh2o=22.0, minute_vol_l=6.3,
                          bed=self.cfg.get("bed"), o2_supply_bar=4.5)

    def update(self, dt, env):
        s = self.state
        self.standby = s["mode"] == "Standby"
        if self.standby:
            s.update(ppeak_cmh2o=0.0, minute_vol_l=0.0)
            return
        disc = "circuit_disconnect" in self.faults
        s["ppeak_cmh2o"] = 2.0 if disc else (s["peep_cmh2o"] + 15 + (14 if "high_pressure" in self.faults else 0) + self.r(-1.5, 1.5))
        s["minute_vol_l"] = 0.0 if disc else s["tidal_ml"] * s["rr_set"] / 1000 * self.r(0.95, 1.05)
        s["o2_supply_bar"] = env.get("o2_bar", 4.5)

    def display(self):
        s = self.state
        return [["Mode", s["mode"]], ["FiO2", f"{s['fio2_pct']:.0f}%"], ["PEEP", f"{s['peep_cmh2o']:.0f}"],
                ["Ppeak", f"{s['ppeak_cmh2o']:.0f} cmH2O"], ["MV", f"{s['minute_vol_l']:.1f} l/min"]]

    def cmd_set_fio2(self, value): self.state["fio2_pct"] = round(value)
    def cmd_set_peep(self, value): self.state["peep_cmh2o"] = round(value)
    def cmd_set_mode(self, mode): self.state["mode"] = mode
    def cmd_acknowledge(self): self.clear_fault("circuit_disconnect", "circuit reconnected")


class ImagingScanner(Device):
    TYPE = "imaging_scanner"; CATEGORY = "Imaging"; ICON = "🩻"
    BOOT_SECONDS = (60, 120)
    OOB = True
    EXAMS = {"CT": ["CT head non-contrast", "CT chest angio", "CT abdomen/pelvis", "CT spine"],
             "MRI": ["MRI brain", "MRI knee", "MRI lumbar spine", "MRI cardiac"],
             "X-Ray": ["Chest PA", "Hand AP/LAT", "Pelvis AP", "Knee standing"]}
    COMMANDS = {"start_exam": {"label": "Start next exam"}, "abort": {"label": "Abort exam"}, "warm_up": {"label": "Tube warm-up"}}
    FAULTS = {"gantry_error": {"rate": 0.01, "severity": "critical", "message": "Gantry rotation error - scanner halted", "reboot_fixes": True},
              "tube_overheat": {"rate": 0.04, "severity": "warning", "message": "Tube heat capacity at 90% - cooling pause", "auto": (60, 180)},
              "pacs_send_failed": {"rate": 0.05, "severity": "warning", "message": "DICOM send to PACS failed - images queued", "auto": (60, 240)},
              "link_down": LINK_DOWN}
    DAILY = ("exams_today",)

    def init_state(self):
        mod = self.cfg.get("modality", "CT")
        self.state.update(modality=mod, status="ready", exam=None, exam_pct=0.0, exams_today=0, queue=self.rng.randint(0, 6),
                          tube_heat_pct=self.r(5, 40), helium_pct=self.r(70, 95) if mod == "MRI" else None, images_sent=0)

    def update(self, dt, env):
        s = self.state
        mod = s["modality"]
        if self.has("gantry_error"):
            s["status"] = "error"
            return
        if s["status"] == "scanning":
            s["exam_pct"] += dt * 100 / {"CT": 90, "MRI": 400, "X-Ray": 30}[mod]
            if mod == "CT":
                s["tube_heat_pct"] = min(100.0, s["tube_heat_pct"] + 0.4 * dt)
            if s["exam_pct"] >= 100:
                s.update(status="ready", exam_pct=0.0, exam=None)
                s["exams_today"] += 1
                s["images_sent"] += {"CT": 600, "MRI": 1200, "X-Ray": 2}[mod]
        elif s["status"] == "ready" and not self.has("tube_overheat"):
            if self.chance(25 * (0.3 + env["activity"]), dt):
                s["queue"] += 1
            if s["queue"] > 0 and self.chance(60, dt):
                self.cmd_start_exam()
        s["tube_heat_pct"] = max(0.0, s["tube_heat_pct"] - 0.1 * dt)
        if s["helium_pct"] is not None:
            s["helium_pct"] = max(0.0, s["helium_pct"] - 0.00001 * dt)

    def checks(self):
        h = self.state["helium_pct"]
        if h is not None and h < 60:
            return [("helium", "warning", f"MRI helium level {h:.0f}% - order refill")]
        return []

    def display(self):
        s = self.state
        out = [["Modality", s["modality"]], ["Status", s["status"]], ["Exam", s["exam"] or "-"], ["Queue", s["queue"]], ["Today", s["exams_today"]]]
        if s["helium_pct"] is not None:
            out.append(["Helium", f"{s['helium_pct']:.0f}%"])
        else:
            out.append(["Tube heat", f"{s['tube_heat_pct']:.0f}%"])
        return out

    def cmd_start_exam(self):
        s = self.state
        if s["status"] == "scanning":
            raise CommandError("Exam already running")
        s.update(status="scanning", exam=self.rng.choice(self.EXAMS[s["modality"]]), exam_pct=0.0, queue=max(0, s["queue"] - 1))
        return {"exam": s["exam"]}

    def cmd_abort(self):
        self.state.update(status="ready", exam=None, exam_pct=0.0)

    def cmd_warm_up(self):
        self.state["tube_heat_pct"] = max(self.state["tube_heat_pct"], 15.0)


class LabAnalyzer(Device):
    TYPE = "lab_analyzer"; CATEGORY = "Laboratory"; ICON = "🧪"
    COMMANDS = {"run_qc": {"label": "Run quality control"}, "load_reagent": {"label": "Load new reagent pack"}, "prime": {"label": "Prime / clean probe"}}
    FAULTS = {"qc_failed": {"rate": 0.03, "severity": "warning", "message": "QC level 2 out of range - results on hold", "fix": "run_qc"},
              "probe_clog": {"rate": 0.03, "severity": "critical", "message": "Sample probe clog detected", "fix": "prime"},
              "link_down": LINK_DOWN}
    DAILY = ("tests_today",)

    def init_state(self):
        self.state.update(analyzer=self.cfg.get("analyzer", "Chemistry"), status="running", queue=self.rng.randint(0, 40),
                          tests_today=0, reagent_pct=self.r(10, 100), tests_per_hour=self.cfg.get("tph", 800), last_qc="passed")

    def update(self, dt, env):
        s = self.state
        if self.chance(400 * (0.3 + env["activity"]), dt):
            s["queue"] += self.rng.randint(1, 8)
        blocked = self.has("probe_clog", "qc_failed") or s["reagent_pct"] <= 0
        s["status"] = "hold" if blocked else ("running" if s["queue"] else "standby")
        if s["status"] == "running" and self.chance(s["tests_per_hour"], dt):
            n = min(s["queue"], self.rng.randint(1, 4))
            s["queue"] -= n
            s["tests_today"] += n
            s["reagent_pct"] = max(0.0, s["reagent_pct"] - 0.05 * n)
        self.standby = s["status"] == "standby"

    def checks(self):
        s, out = self.state, []
        if s["reagent_pct"] < 10:
            out.append(("reagent", "warning" if s["reagent_pct"] > 0 else "critical", f"Reagent at {s['reagent_pct']:.0f}%"))
        if s["queue"] > 120:
            out.append(("backlog", "warning", f"Sample backlog {s['queue']}"))
        return out

    def display(self):
        s = self.state
        return [["Type", s["analyzer"]], ["Status", s["status"]], ["Queue", s["queue"]], ["Tests today", s["tests_today"]], ["Reagent", f"{s['reagent_pct']:.0f}%"]]

    def cmd_run_qc(self):
        self.state["last_qc"] = "passed"
        self.clear_fault("qc_failed", "QC re-run passed")
        return {"qc": "passed"}

    def cmd_load_reagent(self): self.state["reagent_pct"] = 100.0
    def cmd_prime(self): self.clear_fault("probe_clog", "probe primed")


class NurseCall(Device):
    TYPE = "nurse_call"; CATEGORY = "Medical"; ICON = "🔔"
    COMMANDS = {"answer_oldest": {"label": "Answer oldest call"}, "answer_all": {"label": "Answer all calls"}}
    FAULTS = {"link_down": LINK_DOWN}
    DAILY = ("calls_today",)

    def init_state(self):
        self.state.update(ward=self.cfg.get("ward", "Ward"), active_calls=[], calls_today=0, avg_response_s=60.0, rooms=self.cfg.get("rooms", 12))

    def update(self, dt, env):
        s, now = self.state, self.now()
        if self.chance(self.cfg.get("calls_per_hour", 10), dt):
            room = self.rng.randint(1, s["rooms"])
            kind = self.rng.choice(["patient call", "patient call", "patient call", "bathroom call", "staff assist"])
            s["active_calls"].append({"room": f"{room:02d}", "type": kind, "since": now})
            s["calls_today"] += 1
        for c in list(s["active_calls"]):
            if now - c["since"] > self.r(30, 400) and self.chance(60, dt):
                self._answer(c)

    def _answer(self, c):
        s = self.state
        s["active_calls"].remove(c)
        s["avg_response_s"] = s["avg_response_s"] * 0.9 + (self.now() - c["since"]) * 0.1

    def checks(self):
        now = self.now()
        late = [c for c in self.state["active_calls"] if now - c["since"] > 180]
        if late:
            return [("late", "warning", f"{self.state['ward']}: room {late[0]['room']} waiting {int(now - late[0]['since'])} s")]
        return []

    def display(self):
        s = self.state
        return [["Ward", s["ward"]], ["Active calls", len(s["active_calls"])], ["Calls today", s["calls_today"]], ["Avg response", f"{s['avg_response_s']:.0f} s"]]

    DATA_HINT = '{"room": "04", "type": "staff assist"}'

    def on_data(self, payload):
        p = payload if isinstance(payload, dict) else {"type": str(payload)}
        call = {"room": str(p.get("room", "01")).zfill(2), "type": str(p.get("type", "patient call")), "since": self.now()}
        self.state["active_calls"].append(call)
        self.state["calls_today"] += 1
        return {"call_created": call["room"], "active_calls": len(self.state["active_calls"])}

    def cmd_answer_oldest(self):
        if not self.state["active_calls"]:
            raise CommandError("No active calls")
        self._answer(self.state["active_calls"][0])

    def cmd_answer_all(self):
        for c in list(self.state["active_calls"]):
            self._answer(c)


class SmartBed(Device):
    TYPE = "smart_bed"; CATEGORY = "Medical"; ICON = "🛏️"
    COMMANDS = {"set_head_angle": {"label": "Set head angle", "params": {"value": {"type": "number", "default": 30, "min": 0, "max": 70, "unit": "°"}}},
                "rails_up": {"label": "Raise side rails"}, "brake_on": {"label": "Engage brake"}, "lowest_position": {"label": "Lowest position"}}
    FAULTS = {"bed_exit": {"rate": 0.05, "severity": "critical", "message": "BED EXIT alarm - patient left bed", "auto": (30, 120)},
              "brake_off": {"rate": 0.03, "severity": "warning", "message": "Brake not engaged", "fix": "brake_on"},
              "link_down": RADIO_LOST}

    def init_state(self):
        self.state.update(bed=self.cfg.get("bed"), occupied=self.rng.random() < 0.8, weight_kg=self.r(50, 110), head_angle=30,
                          height_cm=45, rails_up=True, brake=True, mattress="pressure-relief")

    def update(self, dt, env):
        s = self.state
        s["brake"] = "brake_off" not in self.faults
        mon = self.peer(self.cfg.get("observes"))       # bedside monitor of the same bed: same patient
        if mon is not None:
            s["occupied"] = mon.state.get("patient_id") is not None and "bed_exit" not in self.faults
        else:
            s["occupied"] = s["occupied"] and "bed_exit" not in self.faults
        self.standby = not s["occupied"]

    def on_fault_cleared(self, name):
        if name == "bed_exit":
            self.state["occupied"] = True

    def display(self):
        s = self.state
        return [["Bed", s["bed"]], ["Occupied", onoff(s["occupied"], "yes", "no")], ["Head", f"{s['head_angle']}°"],
                ["Rails", "up" if s["rails_up"] else "down"], ["Brake", onoff(s["brake"])]]

    def cmd_set_head_angle(self, value): self.state["head_angle"] = int(value)
    def cmd_rails_up(self): self.state["rails_up"] = True
    def cmd_brake_on(self): self.clear_fault("brake_off", "brake engaged")
    def cmd_lowest_position(self): self.state["height_cm"] = 30


class MedicalGasPanel(Device):
    TYPE = "medical_gas"; CATEGORY = "Utilities"; ICON = "🫧"
    COMMANDS = {"switch_bank": {"label": "Switch O2 cylinder bank"}, "acknowledge": {"label": "Acknowledge alarm"}}
    FAULTS = {"o2_low_pressure": {"rate": 0.01, "severity": "critical", "message": "Oxygen pipeline pressure LOW", "fix": "switch_bank"},
              "vacuum_low": {"rate": 0.02, "severity": "warning", "message": "Medical vacuum below -60 kPa", "auto": (60, 300)},
              "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(zone=self.cfg.get("zone", "Zone"), o2_bar=4.5, air_bar=4.4, vacuum_kpa=-75.0, n2o_bar=None,
                          bank="A", tank_pct=self.r(30, 95))

    def update(self, dt, env):
        s = self.state
        s["o2_bar"] = approach(s["o2_bar"], 3.1 if "o2_low_pressure" in self.faults else 4.5, 0.05, dt) + self.r(-0.02, 0.02)
        s["air_bar"] = 4.4 + self.r(-0.03, 0.03)
        s["vacuum_kpa"] = approach(s["vacuum_kpa"], -50 if "vacuum_low" in self.faults else -75, 0.05, dt)
        s["tank_pct"] = max(0.0, s["tank_pct"] - 0.0005 * dt)

    def checks(self):
        if self.state["tank_pct"] < 20:
            return [("tank", "warning", f"Liquid O2 tank at {self.state['tank_pct']:.0f}%")]
        return []

    def display(self):
        s = self.state
        return [["Zone", s["zone"]], ["O2", f"{s['o2_bar']:.1f} bar"], ["Air", f"{s['air_bar']:.1f} bar"], ["Vacuum", f"{s['vacuum_kpa']:.0f} kPa"], ["Bank", s["bank"]]]

    def cmd_switch_bank(self):
        self.state["bank"] = "B" if self.state["bank"] == "A" else "A"
        self.clear_fault("o2_low_pressure", f"switched to bank {self.state['bank']}")

    def cmd_acknowledge(self):
        return {"acknowledged": True}


class Sterilizer(Device):
    TYPE = "sterilizer"; CATEGORY = "Medical"; ICON = "♻️"
    PROGRAMS = ["134°C instruments 4 min", "121°C textiles 20 min", "Bowie-Dick test", "Flash 134°C 3 min"]
    COMMANDS = {"start_cycle": {"label": "Start cycle", "params": {"program": {"type": "select", "options": PROGRAMS, "default": PROGRAMS[0]}}},
                "abort": {"label": "Abort cycle"}}
    FAULTS = {"cycle_failed": {"rate": 0.03, "severity": "warning", "message": "Cycle failed - insufficient vacuum, load not sterile", "fix": "start_cycle"},
              "link_down": LINK_DOWN}
    DAILY = ("cycles_today",)

    def init_state(self):
        self.state.update(status="idle", program=None, phase=None, cycle_pct=0.0, chamber_c=40.0, chamber_bar=1.0, cycles_today=0)

    def update(self, dt, env):
        s = self.state
        if s["status"] == "running":
            s["cycle_pct"] += dt * 100 / 300
            p = s["cycle_pct"]
            s["phase"] = "pre-vacuum" if p < 20 else "heating" if p < 40 else "sterilising" if p < 70 else "drying" if p < 95 else "venting"
            s["chamber_c"] = approach(s["chamber_c"], 134 if 25 < p < 75 else 60, 0.1, dt)
            s["chamber_bar"] = 0.1 if p < 20 else 3.1 if 40 <= p < 70 else 1.0
            if p >= 100:
                s.update(status="complete", phase=None, cycle_pct=0.0)
                s["cycles_today"] += 1
        else:
            s["chamber_c"] = approach(s["chamber_c"], 40, 0.01, dt)
            if s["status"] == "complete" and self.chance(10, dt):
                s["status"] = "idle"
            if s["status"] == "idle" and self.chance(4 * (0.3 + env["activity"]), dt):
                self.cmd_start_cycle(self.PROGRAMS[0])
        self.standby = s["status"] == "idle"

    def display(self):
        s = self.state
        return [["Status", s["status"]], ["Phase", s["phase"] or "-"], ["Progress", f"{s['cycle_pct']:.0f}%"],
                ["Chamber", f"{s['chamber_c']:.0f} °C / {s['chamber_bar']:.1f} bar"], ["Cycles today", s["cycles_today"]]]

    def cmd_start_cycle(self, program):
        if self.state["status"] == "running":
            raise CommandError("Cycle already running")
        self.state.update(status="running", program=program, cycle_pct=0.0)
        self.clear_fault("cycle_failed", "new cycle started")

    def cmd_abort(self):
        self.state.update(status="idle", phase=None, cycle_pct=0.0)
