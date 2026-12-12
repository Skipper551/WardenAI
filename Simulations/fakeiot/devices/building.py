"""Building, climate, refrigeration, security and office-amenity IoT devices."""
from __future__ import annotations

import math
import random

from ..integrity import get_path, is_number
from .base import Device, CommandError, LINK_DOWN, RADIO_LOST, approach, clamp, onoff


class BatteryMixin:
    """Battery-powered wireless device: battery slowly drains, low battery raises an alert."""
    DRAIN_PCT_PER_H = 0.05

    def init_battery(self):
        self.state["battery_pct"] = self.r(8, 100)

    def drain(self, dt):
        self.state["battery_pct"] = max(0.0, self.state["battery_pct"] - self.DRAIN_PCT_PER_H * dt / 3600)

    def battery_checks(self):
        b = self.state["battery_pct"]
        if b < 5:
            return [("battery", "critical", f"Battery nearly dead ({b:.0f}%)")]
        if b < 15:
            return [("battery", "warning", f"Battery low ({b:.0f}%)")]
        return []

    def cmd_replace_battery(self):
        self.state["battery_pct"] = 100.0


# =========================================================== refrigeration
class SmartCooler(Device):
    TYPE = "smart_cooler"; CATEGORY = "Refrigeration"; ICON = "🧊"
    DEFAULT_SP = 4.0
    LEAK, COOL, DOOR, DEFROST_HEAT = 0.0008, 0.035, 0.004, 0.02
    POWER = (12, 420, 800)          # idle W, compressor W, defrost heater W
    DOOR_RATE = 12                  # door openings per hour at full activity
    COMMANDS = {
        "set_setpoint": {"label": "Set temperature", "params": {"value": {"type": "number", "default": 4, "min": -2, "max": 12, "unit": "°C"}}},
        "defrost": {"label": "Start defrost cycle (60 s)"},
        "close_door": {"label": "Engage door closer"},
    }
    FAULTS = {
        "door_ajar": {"rate": 0.15, "severity": "warning", "message": "Door left ajar - cold air escaping", "auto": (90, 300), "fix": "close_door"},
        "compressor_fault": {"rate": 0.03, "severity": "critical", "message": "Compressor failed to start (E-07)", "reboot_fixes": True},
        "ice_buildup": {"rate": 0.03, "severity": "warning", "message": "Ice build-up on evaporator coil", "fix": "defrost"},
        "link_down": LINK_DOWN,
    }
    DAILY = ("door_openings_today",)

    def init_state(self):
        sp = float(self.cfg.get("setpoint_c", self.DEFAULT_SP))
        self.state.update(temp_c=sp + self.r(-0.6, 0.6), setpoint_c=sp, compressor_on=False, door_open=False,
                          defrosting=False, power_w=self.POWER[0], energy_kwh=self.r(800, 9000), door_openings_today=0,
                          contents=self.cfg.get("contents", "general"))
        self._door_close = 0.0
        self._defrost_until = 0.0

    def update(self, dt, env):
        s, now = self.state, self.now()
        if "door_ajar" in self.faults:
            s["door_open"] = True
        elif s["door_open"] and now >= self._door_close:
            s["door_open"] = False
        elif not s["door_open"] and self.chance(self.DOOR_RATE * env["activity"], dt):
            s["door_open"] = True
            s["door_openings_today"] += 1
            self._door_close = now + self.r(4, 30)
        if s["defrosting"] and now >= self._defrost_until:
            s["defrosting"] = False
        t, sp = s["temp_c"], s["setpoint_c"]
        if s["defrosting"] or "compressor_fault" in self.faults:
            s["compressor_on"] = False
        elif t > sp + 0.7:
            s["compressor_on"] = True
        elif t < sp - 0.7:
            s["compressor_on"] = False
        amb = env["indoor_c"]
        cool = self.COOL * max(1.0, (amb - sp) / 35) * (0.6 if "ice_buildup" in self.faults else 1.0)
        d = self.LEAK * (amb - t) + (self.DOOR * (amb - t) if s["door_open"] else 0)
        d += -cool if s["compressor_on"] else 0
        d += self.DEFROST_HEAT if s["defrosting"] else 0
        s["temp_c"] = t + d * dt + self.r(-0.01, 0.01)
        p = self.POWER[0] + (self.POWER[1] * self.r(0.95, 1.05) if s["compressor_on"] else 0) + (self.POWER[2] if s["defrosting"] else 0)
        s["power_w"] = p
        s["energy_kwh"] += p * dt / 3.6e6

    def checks(self):
        s = self.state
        d = s["temp_c"] - s["setpoint_c"]
        lim = self.cfg.get("alarm_delta_c", 3)
        if d > lim * 2:
            return [("temp", "critical", f"Temperature {s['temp_c']:.1f}°C - {d:.1f}°C above setpoint, contents at risk")]
        if d > lim:
            return [("temp", "warning", f"Temperature {s['temp_c']:.1f}°C - {d:.1f}°C above setpoint")]
        return []

    def display(self):
        s = self.state
        return [["Temp", f"{s['temp_c']:.1f} °C"], ["Setpoint", f"{s['setpoint_c']:.1f} °C"],
                ["Compressor", "defrost" if s["defrosting"] else onoff(s["compressor_on"])],
                ["Door", onoff(s["door_open"], "OPEN", "closed")], ["Power", f"{s['power_w']:.0f} W"]]

    def cmd_set_setpoint(self, value):
        self.state["setpoint_c"] = round(value, 1)
        return {"setpoint_c": self.state["setpoint_c"]}

    def cmd_defrost(self):
        self.state["defrosting"] = True
        self._defrost_until = self.now() + 60
        self.clear_fault("ice_buildup", "defrost cycle")
        return {"defrost_s": 60}

    def cmd_close_door(self):
        self.clear_fault("door_ajar", "door closer engaged")
        self.state["door_open"] = False


class Freezer(SmartCooler):
    TYPE = "freezer"; ICON = "❄️"
    DEFAULT_SP = -20.0
    LEAK, COOL, DOOR, DEFROST_HEAT = 0.0004, 0.045, 0.003, 0.03
    POWER = (15, 650, 1200)
    DOOR_RATE = 6
    COMMANDS = {**SmartCooler.COMMANDS,
                "set_setpoint": {"label": "Set temperature", "params": {"value": {"type": "number", "default": -20, "min": -86, "max": -10, "unit": "°C"}}}}


class TempProbe(BatteryMixin, Device):
    TYPE = "temp_probe"; CATEGORY = "Sensors"; ICON = "🌡️"
    COMMANDS = {"calibrate": {"label": "Calibrate against reference"}, "replace_battery": {"label": "Replace battery"}}
    FAULTS = {"sensor_drift": {"rate": 0.03, "severity": "warning", "message": "Reading drift detected vs. reference probe", "fix": "calibrate"},
              "link_down": RADIO_LOST}

    def init_state(self):
        self._offset = 0.0
        self.state.update(temp_c=float(self.cfg.get("base_c", 21)), humidity_pct=self.cfg.get("humidity", 45) + self.r(-5, 5),
                          rssi_dbm=self.r(-88, -55))
        self.init_battery()

    def update(self, dt, env):
        s = self.state
        # an independent sensor measures the observed device's TRUE physical value, never its report
        src = self.peer(self.cfg.get("observes") or self.cfg.get("follows"))
        seen = get_path(src.state, self.cfg.get("observes_metric", "temp_c")) if src is not None else None
        if is_number(seen):
            target = seen
        elif self.cfg.get("source") == "inlet":
            target = env["inlet_c"] + 0.5
        elif "base_c" in self.cfg:
            target = self.cfg["base_c"]
        else:
            target = env["indoor_c"]
        if "sensor_drift" in self.faults:
            self._offset = min(6.0, self._offset + 0.01 * dt)
        s["temp_c"] = approach(s["temp_c"], target + self._offset, 0.3, dt) + self.r(-0.03, 0.03)
        s["humidity_pct"] = clamp(s["humidity_pct"] + self.r(-0.2, 0.2), 15, 95)
        s["rssi_dbm"] = clamp(s["rssi_dbm"] + self.r(-0.5, 0.5), -100, -40)
        self.drain(dt)

    def checks(self):
        out = self.battery_checks()
        t = self.state["temp_c"]
        if "max_c" in self.cfg and t > self.cfg["max_c"]:
            out.append(("max", "warning", f"Temperature {t:.1f}°C above limit {self.cfg['max_c']}°C"))
        if "min_c" in self.cfg and t < self.cfg["min_c"]:
            out.append(("min", "warning", f"Temperature {t:.1f}°C below limit {self.cfg['min_c']}°C"))
        return out

    def display(self):
        s = self.state
        return [["Temp", f"{s['temp_c']:.1f} °C"], ["Humidity", f"{s['humidity_pct']:.0f}%"], ["Battery", f"{s['battery_pct']:.0f}%"]]

    def cmd_calibrate(self):
        self._offset = 0.0
        self.clear_fault("sensor_drift", "calibrated")


# =========================================================== climate
class Radiator(BatteryMixin, Device):
    """Radiator with a smart thermostatic valve (TRV)."""
    TYPE = "radiator"; CATEGORY = "Climate"; ICON = "♨️"
    COMMANDS = {
        "set_target": {"label": "Set room temperature", "params": {"value": {"type": "number", "default": 21, "min": 5, "max": 28, "unit": "°C"}}},
        "set_mode": {"label": "Set mode", "params": {"mode": {"type": "select", "options": ["auto", "comfort", "eco", "off"], "default": "auto"}}},
        "boost": {"label": "Boost heat (10 min)"},
        "calibrate_valve": {"label": "Calibrate valve"},
        "replace_battery": {"label": "Replace battery"},
    }
    FAULTS = {"valve_stuck": {"rate": 0.02, "severity": "warning", "message": "Valve motor stuck", "fix": "calibrate_valve"},
              "link_down": RADIO_LOST}

    def init_state(self):
        self.state.update(mode="auto", comfort_c=self.cfg.get("comfort_c", 21.0), eco_c=self.cfg.get("eco_c", 17.0),
                          target_c=21.0, room_c=19 + self.r(-1, 2), valve_pct=0.0, window_open=False, radiator_c=30.0)
        self.init_battery()
        self._i = 30.0
        self._boost_until = 0.0
        self._window_close = 0.0

    def update(self, dt, env):
        s, now = self.state, self.now()
        occupied = env["occupancy"] > 0.2 or self.cfg.get("always_occupied")
        s["target_c"] = {"comfort": s["comfort_c"], "eco": s["eco_c"], "off": 7.0}.get(
            s["mode"], s["comfort_c"] if occupied else s["eco_c"])
        if s["window_open"] and now > self._window_close:
            s["window_open"] = False
        elif not s["window_open"] and self.chance(1.5 * env["occupancy"], dt):
            s["window_open"] = True
            self._window_close = now + self.r(60, 400)
        err = s["target_c"] - s["room_c"]
        self._i = clamp(self._i + err * 0.4 * dt, 0, 100)
        if "valve_stuck" in self.faults:
            pass
        elif now < self._boost_until:
            s["valve_pct"] = 100.0
        elif s["window_open"]:
            s["valve_pct"] = 0.0
        else:
            s["valve_pct"] = clamp(err * 40 + self._i, 0, 100)
        out = env["outdoor_c"]
        d = s["valve_pct"] / 100 * 0.006 - 0.00025 * (s["room_c"] - out) - (0.002 * (s["room_c"] - out) if s["window_open"] else 0)
        s["room_c"] += d * dt
        s["radiator_c"] = approach(s["radiator_c"], 22 + s["valve_pct"] * 0.45, 0.02, dt)
        self.drain(dt)

    def fault_message(self, name, fd):
        return f"Valve motor stuck at {self.state['valve_pct']:.0f}%" if name == "valve_stuck" else fd["message"]

    def checks(self):
        return self.battery_checks()

    def display(self):
        s = self.state
        return [["Room", f"{s['room_c']:.1f} °C"], ["Target", f"{s['target_c']:.1f} °C"], ["Valve", f"{s['valve_pct']:.0f}%"],
                ["Mode", s["mode"]], ["Window", onoff(s["window_open"], "OPEN", "closed")]]

    def cmd_set_target(self, value):
        self.state.update(mode="comfort", comfort_c=round(value, 1))

    def cmd_set_mode(self, mode):
        self.state["mode"] = mode

    def cmd_boost(self):
        self._boost_until = self.now() + 600

    def cmd_calibrate_valve(self):
        self.clear_fault("valve_stuck", "valve recalibrated")


class Thermostat(Device):
    TYPE = "thermostat"; CATEGORY = "Climate"; ICON = "🌡️"
    COMMANDS = {
        "set_setpoint": {"label": "Set setpoint", "params": {"value": {"type": "number", "default": 21, "min": 10, "max": 28}}},
        "set_mode": {"label": "Set HVAC mode", "params": {"mode": {"type": "select", "options": ["auto", "heat", "cool", "off"], "default": "auto"}}},
    }
    FAULTS = {"link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(mode="auto", setpoint_c=self.cfg.get("setpoint_c", 21.0), room_c=20 + self.r(-1, 1),
                          humidity_pct=self.r(30, 50), demand="idle", zone=self.cfg.get("zone", "Zone"))

    def update(self, dt, env):
        s = self.state
        sp = s["setpoint_c"] if (env["occupancy"] > 0.2 or self.cfg.get("always_occupied")) else s["setpoint_c"] - 3
        t = s["room_c"]
        if s["mode"] in ("auto", "heat") and t < sp - 0.5:
            s["demand"] = "heating"
        elif s["mode"] in ("auto", "cool") and t > sp + 1.5:
            s["demand"] = "cooling"
        elif abs(t - sp) < 0.2 or s["mode"] == "off":
            s["demand"] = "idle"
        d = -0.00025 * (t - env["outdoor_c"]) + 0.0003 * env["occupancy"]
        d += 0.007 if s["demand"] == "heating" else -0.006 if s["demand"] == "cooling" else 0
        s["room_c"] = t + d * dt
        s["humidity_pct"] = clamp(s["humidity_pct"] + self.r(-.1, .1), 20, 70)

    def display(self):
        s = self.state
        return [["Room", f"{s['room_c']:.1f} °C"], ["Setpoint", f"{s['setpoint_c']:.1f} °C"], ["Mode", s["mode"]], ["Demand", s["demand"]]]

    def cmd_set_setpoint(self, value):
        self.state["setpoint_c"] = round(value, 1)

    def cmd_set_mode(self, mode):
        self.state["mode"] = mode


class HvacUnit(Device):
    """Air handling unit (AHU)."""
    TYPE = "hvac_unit"; CATEGORY = "Climate"; ICON = "🌀"
    BOOT_SECONDS = (20, 40)
    COMMANDS = {"set_fan": {"label": "Set fan speed", "params": {"speed": {"type": "select", "options": ["auto", "20", "40", "60", "80", "100"], "default": "auto"}}},
                "reset_filter": {"label": "Filter replaced - reset counter"}}
    FAULTS = {
        "belt_slip": {"rate": 0.02, "severity": "warning", "message": "Supply fan belt slipping - airflow reduced"},
        "freeze_protection": {"rate": 0.02, "severity": "critical", "message": "Frost thermostat tripped - supply fan stopped", "auto": (60, 200)},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        self.state.update(fan_pct=30.0, fan_mode="auto", supply_c=19.0, return_c=21.0, filter_life_pct=self.r(5, 100),
                          co2_ppm=500.0, power_kw=0.5, air_changes_h=self.cfg.get("air_changes_h", 6))

    def update(self, dt, env):
        s = self.state
        if "freeze_protection" in self.faults:
            target = 0
        elif s["fan_mode"] != "auto":
            target = float(s["fan_mode"])
        else:
            target = self.cfg.get("min_fan", 15) + 70 * env["occupancy"]
        s["fan_pct"] = approach(s["fan_pct"], target, 0.1, dt)
        eff = s["fan_pct"] * (0.7 if "belt_slip" in self.faults else 1.0)
        s["supply_c"] = approach(s["supply_c"], self.cfg.get("supply_c", 19) if eff > 5 else env["outdoor_c"], 0.05, dt)
        s["return_c"] = env["indoor_c"] + self.r(-0.3, 0.3)
        s["co2_ppm"] = approach(s["co2_ppm"], 420 + 1100 * env["occupancy"] * (1 - eff / 140), 0.01, dt)
        s["filter_life_pct"] = max(0.0, s["filter_life_pct"] - eff / 100 * 0.0003 * dt)
        s["power_kw"] = 0.2 + self.cfg.get("fan_kw", 7.5) * (s["fan_pct"] / 100) ** 3

    def checks(self):
        s, out = self.state, []
        if s["filter_life_pct"] < 10:
            out.append(("filter", "warning", f"Air filter at {s['filter_life_pct']:.0f}% life - replace"))
        if s["co2_ppm"] > 1400:
            out.append(("co2", "warning", f"Return air CO2 {s['co2_ppm']:.0f} ppm"))
        return out

    def display(self):
        s = self.state
        return [["Fan", f"{s['fan_pct']:.0f}%"], ["Supply", f"{s['supply_c']:.1f} °C"], ["CO2", f"{s['co2_ppm']:.0f} ppm"],
                ["Filter", f"{s['filter_life_pct']:.0f}%"], ["Power", f"{s['power_kw']:.1f} kW"]]

    def cmd_set_fan(self, speed):
        self.state["fan_mode"] = speed

    def cmd_reset_filter(self):
        self.state["filter_life_pct"] = 100.0


class CracUnit(Device):
    """Precision cooling unit for server rooms."""
    TYPE = "crac_unit"; CATEGORY = "Climate"; ICON = "🌬️"
    COMMANDS = {"set_setpoint": {"label": "Set supply air temp", "params": {"value": {"type": "number", "default": 20, "min": 16, "max": 27}}},
                "reset_alarm": {"label": "Reset high-pressure alarm"},
                "maintenance_mode": {"label": "Enter maintenance mode (unit stops cooling)"},
                "resume_cooling": {"label": "Leave maintenance mode"}}
    FAULTS = {
        "high_head_pressure": {"rate": 0.02, "severity": "critical", "message": "High head pressure - compressor locked out", "fix": "reset_alarm"},
        "water_detected": {"rate": 0.005, "severity": "critical", "message": "Water detected under unit - condensate pump failure"},
        "link_down": LINK_DOWN,
    }

    def init_state(self):
        self.state.update(setpoint_c=self.cfg.get("setpoint_c", 20.0), supply_c=20.0, return_c=30.0, cooling_kw=10.0,
                          fan_pct=60.0, humidity_pct=45.0, capacity_kw=self.cfg.get("capacity_kw", 60), maintenance=False)

    def update(self, dt, env):
        s = self.state
        failed = self.has("high_head_pressure", "water_detected")
        load = env["it_load_kw"] / max(1, env["crac_ok"])
        self.standby = bool(s.get("maintenance"))
        if failed or s.get("maintenance"):
            s["cooling_kw"] = 0.0
            s["supply_c"] = approach(s["supply_c"], s["return_c"], 0.02, dt)
        else:
            s["cooling_kw"] = min(s["capacity_kw"], load * self.r(0.95, 1.05))
            s["supply_c"] = approach(s["supply_c"], s["setpoint_c"], 0.05, dt)
        s["return_c"] = s["supply_c"] + 8 + 6 * min(1, load / s["capacity_kw"])
        s["fan_pct"] = clamp(30 + 60 * load / s["capacity_kw"], 30, 100)
        s["humidity_pct"] = clamp(s["humidity_pct"] + self.r(-.2, .2), 35, 60)

    def checks(self):
        if self.state["supply_c"] > 25:
            return [("supply", "warning", f"Supply air {self.state['supply_c']:.1f}°C")]
        return []

    def display(self):
        s = self.state
        return [["Supply", f"{s['supply_c']:.1f} °C"], ["Return", f"{s['return_c']:.1f} °C"],
                ["Cooling", f"{s['cooling_kw']:.1f}/{s['capacity_kw']} kW"], ["Fan", f"{s['fan_pct']:.0f}%"]]

    def cmd_set_setpoint(self, value):
        self.state["setpoint_c"] = round(value, 1)

    def cmd_maintenance_mode(self):
        self.state["maintenance"] = True
        return {"maintenance": True, "note": "unit stopped - remaining units carry the room"}

    def cmd_resume_cooling(self):
        self.state["maintenance"] = False
        return {"maintenance": False}

    def cmd_reset_alarm(self):
        if not self.clear_fault("high_head_pressure", "alarm reset"):
            raise CommandError("No active high-pressure alarm")


class AirQualitySensor(BatteryMixin, Device):
    TYPE = "air_quality"; CATEGORY = "Sensors"; ICON = "🍃"
    DRAIN_PCT_PER_H = 0.02
    COMMANDS = {"replace_battery": {"label": "Replace battery"}}
    FAULTS = {"link_down": RADIO_LOST}

    def init_state(self):
        self.state.update(co2_ppm=450.0, pm25_ugm3=5.0, voc_ppb=100.0, temp_c=21.0, humidity_pct=40.0)
        self.init_battery()

    def update(self, dt, env):
        s = self.state
        occ = env["occupancy"] * self.cfg.get("crowding", 1.0)
        s["co2_ppm"] = approach(s["co2_ppm"], 420 + 1000 * occ * self.r(0.8, 1.3), 0.005, dt)
        s["pm25_ugm3"] = clamp(approach(s["pm25_ugm3"], 4 + 8 * occ, 0.01, dt) + self.r(-0.3, 0.3), 0, 200)
        s["voc_ppb"] = clamp(approach(s["voc_ppb"], 80 + 300 * occ, 0.01, dt) + self.r(-3, 3), 0, 3000)
        s["temp_c"] = approach(s["temp_c"], env["indoor_c"] + occ, 0.01, dt)
        s["humidity_pct"] = clamp(s["humidity_pct"] + self.r(-.1, .1), 20, 70)
        self.drain(dt)

    def checks(self):
        s, out = self.state, self.battery_checks()
        if s["co2_ppm"] > 1200:
            out.append(("co2", "warning", f"CO2 {s['co2_ppm']:.0f} ppm - ventilate the room"))
        return out

    def display(self):
        s = self.state
        return [["CO2", f"{s['co2_ppm']:.0f} ppm"], ["PM2.5", f"{s['pm25_ugm3']:.0f} µg/m³"], ["VOC", f"{s['voc_ppb']:.0f} ppb"], ["Temp", f"{s['temp_c']:.1f} °C"]]


# =========================================================== lighting, plugs, amenities
class SmartLight(Device):
    TYPE = "smart_light"; CATEGORY = "Lighting"; ICON = "💡"
    COMMANDS = {"turn_on": {"label": "Turn on"}, "turn_off": {"label": "Turn off"},
                "set_brightness": {"label": "Set brightness", "params": {"value": {"type": "number", "default": 80, "min": 1, "max": 100, "unit": "%"}}},
                "auto_mode": {"label": "Return to automatic schedule"}}
    FAULTS = {"driver_failure": {"rate": 0.01, "severity": "warning", "message": "LED driver failure - fixture flickering"}, "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(on=False, brightness_pct=0.0, color_temp_k=4000, power_w=0.0, energy_kwh=self.r(10, 900),
                          manual=False, fixtures=self.cfg.get("fixtures", 6))

    def update(self, dt, env):
        s = self.state
        if not s["manual"]:
            h = env["now"].hour
            if self.cfg.get("always_on"):
                on = True
            else:
                on = env["occupancy"] > 0.15 or (self.cfg.get("night_light") and (h >= 20 or h < 7))
            daylight = max(0.0, math.sin((h - 6) / 12 * math.pi)) if 6 <= h <= 18 else 0
            s["on"] = bool(on)
            s["brightness_pct"] = (clamp(100 - 50 * daylight, 30, 100) if on else 0) if not self.cfg.get("night_light") or 7 <= h < 20 else (20 if on else 0)
            s["color_temp_k"] = 5000 if 8 <= h < 17 else 3000
        watts = self.cfg.get("watts_per_fixture", 36) * s["fixtures"]
        s["power_w"] = watts * s["brightness_pct"] / 100 if s["on"] else 0.0
        s["energy_kwh"] += s["power_w"] * dt / 3.6e6
        self.standby = not s["on"]

    def display(self):
        s = self.state
        return [["Light", f"{s['brightness_pct']:.0f}%" if s["on"] else "off"], ["CCT", f"{s['color_temp_k']} K"],
                ["Power", f"{s['power_w']:.0f} W"], ["Mode", "manual" if s["manual"] else "auto"]]

    DATA_HINT = '{"on": true, "brightness_pct": 60, "color_temp_k": 3000}'

    def on_data(self, payload):
        if not isinstance(payload, dict):
            raise CommandError('Send JSON like {"on": true, "brightness_pct": 60}')
        s = self.state
        if "on" in payload:
            s["on"] = bool(payload["on"])
        if "brightness_pct" in payload:
            s["brightness_pct"] = clamp(float(payload["brightness_pct"]), 0, 100)
            s["on"] = s["brightness_pct"] > 0
        if "color_temp_k" in payload:
            s["color_temp_k"] = int(clamp(float(payload["color_temp_k"]), 2200, 6500))
        if not s["on"]:
            s["brightness_pct"] = 0.0
        s["manual"] = True
        return {"on": s["on"], "brightness_pct": s["brightness_pct"], "color_temp_k": s["color_temp_k"]}

    def cmd_turn_on(self):
        self.state.update(on=True, brightness_pct=max(self.state["brightness_pct"], 80.0), manual=True)

    def cmd_turn_off(self):
        self.state.update(on=False, brightness_pct=0.0, manual=True)

    def cmd_set_brightness(self, value):
        self.state.update(on=True, brightness_pct=value, manual=True)

    def cmd_auto_mode(self):
        self.state["manual"] = False


class SmartPlug(Device):
    TYPE = "smart_plug"; CATEGORY = "Power"; ICON = "🔌"
    COMMANDS = {"turn_on": {"label": "Turn on"}, "turn_off": {"label": "Turn off"}, "toggle": {"label": "Toggle"}}
    FAULTS = {"overcurrent": {"rate": 0.01, "severity": "warning", "message": "Overcurrent protection tripped - relay opened", "auto": (60, 300)},
              "link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(on=True, power_w=0.0, energy_kwh=self.r(1, 300), load=self.cfg.get("load", "Device"))
        self._manual = None

    def update(self, dt, env):
        s = self.state
        sched = self.cfg.get("schedule")
        if "overcurrent" in self.faults:
            s["on"] = False
        elif self._manual is not None:
            s["on"] = self._manual
        elif sched == "office":
            s["on"] = env["occupancy"] > 0.1
        else:
            s["on"] = True
        w = self.cfg.get("load_w", 60)
        duty = self.cfg.get("duty", 1.0)
        s["power_w"] = (w * self.r(0.9, 1.1) if self.rng.random() < duty else w * 0.02) if s["on"] else 0.0
        s["energy_kwh"] += s["power_w"] * dt / 3.6e6
        self.standby = not s["on"]

    def display(self):
        s = self.state
        return [["Load", s["load"]], ["State", onoff(s["on"])], ["Power", f"{s['power_w']:.0f} W"], ["Energy", f"{s['energy_kwh']:.1f} kWh"]]

    def cmd_turn_on(self):
        self._manual = True

    def cmd_turn_off(self):
        self._manual = False

    def cmd_toggle(self):
        self._manual = not self.state["on"]


class CoffeeMachine(Device):
    TYPE = "coffee_machine"; CATEGORY = "Amenities"; ICON = "☕"
    DRINKS = ["espresso", "americano", "cappuccino", "latte", "flat white", "hot water"]
    COMMANDS = {"brew": {"label": "Brew a drink", "params": {"drink": {"type": "select", "options": DRINKS, "default": "americano"}}},
                "refill_beans": {"label": "Refill beans"}, "refill_water": {"label": "Refill water"},
                "empty_grounds": {"label": "Empty grounds bin"}, "descale": {"label": "Run descaling (90 s)"}}
    FAULTS = {"grinder_blocked": {"rate": 0.02, "severity": "warning", "message": "Grinder blocked"}, "link_down": LINK_DOWN}
    DAILY = ("cups_today",)

    def init_state(self):
        self.state.update(status="idle", beans_pct=self.r(10, 100), water_pct=self.r(10, 100), grounds=self.rng.randint(0, 25),
                          grounds_max=30, cups_today=0, cups_total=self.rng.randint(2000, 40000),
                          since_descale=self.rng.randint(0, 480), boiler_c=92.0, last_drink=None)
        self._busy_until = 0.0

    def update(self, dt, env):
        s, now = self.state, self.now()
        if now < self._busy_until:
            return
        if s["status"] in ("brewing", "descaling"):
            if s["status"] == "descaling":
                s["since_descale"] = 0
            s["status"] = "idle"
        h = env["now"].hour + env["now"].minute / 60
        peak = 2.5 if 8.5 <= h < 10 or 12.5 <= h < 13.5 else 1.0
        if self.chance(self.cfg.get("cups_per_hour", 12) * env["occupancy"] * peak, dt):
            self.brew(self.rng.choice(self.DRINKS[:5]))
        s["boiler_c"] = approach(s["boiler_c"], 92 if env["occupancy"] > 0.05 else 60, 0.01, dt)
        self.standby = env["occupancy"] <= 0.05 and s["status"] == "idle"

    def brew(self, drink):
        s = self.state
        if s["beans_pct"] < 2 or s["water_pct"] < 2 or s["grounds"] >= s["grounds_max"] or "grinder_blocked" in self.faults:
            return False
        s.update(status="brewing", last_drink=drink)
        s["beans_pct"] -= 0 if drink == "hot water" else self.r(0.6, 1.0)
        s["water_pct"] -= self.r(1.0, 2.0)
        s["grounds"] += 0 if drink == "hot water" else 1
        s["cups_today"] += 1; s["cups_total"] += 1; s["since_descale"] += 1
        self._busy_until = self.now() + 25
        return True

    def checks(self):
        s, out = self.state, []
        if s["beans_pct"] < 10: out.append(("beans", "warning", f"Beans low ({s['beans_pct']:.0f}%)"))
        if s["water_pct"] < 10: out.append(("water", "warning", f"Water tank low ({s['water_pct']:.0f}%)"))
        if s["grounds"] >= s["grounds_max"]: out.append(("grounds", "warning", "Grounds bin full - empty it"))
        if s["since_descale"] > 500: out.append(("descale", "warning", "Descaling required"))
        return out

    def display(self):
        s = self.state
        return [["Status", s["status"]], ["Beans", f"{s['beans_pct']:.0f}%"], ["Water", f"{s['water_pct']:.0f}%"],
                ["Grounds", f"{s['grounds']}/{s['grounds_max']}"], ["Cups today", s["cups_today"]]]

    def cmd_brew(self, drink):
        if self.now() < self._busy_until:
            raise CommandError("Machine is busy")
        if not self.brew(drink):
            raise CommandError("Cannot brew - check beans, water, grounds bin and grinder")
        return {"drink": drink, "ready_in_s": 25}

    def cmd_refill_beans(self): self.state["beans_pct"] = 100.0
    def cmd_refill_water(self): self.state["water_pct"] = 100.0
    def cmd_empty_grounds(self): self.state["grounds"] = 0

    def cmd_descale(self):
        self.state["status"] = "descaling"
        self._busy_until = self.now() + 90
        self.clear_fault("grinder_blocked", "service cycle")


class VendingMachine(Device):
    TYPE = "vending_machine"; CATEGORY = "Amenities"; ICON = "🥤"
    ITEMS = [("Water 0.5l", 3.5), ("Cola 0.33l", 5.0), ("Orange juice", 5.5), ("Choco bar", 4.0), ("Crisps", 5.0),
             ("Protein bar", 7.0), ("Sandwich", 12.0), ("Energy drink", 7.5), ("Apple", 2.5), ("Gum", 3.0)]
    COMMANDS = {"restock": {"label": "Restock all slots"}}
    FAULTS = {"coin_jam": {"rate": 0.03, "severity": "warning", "message": "Coin mechanism jammed - card payments only"},
              "cooling_fault": {"rate": 0.01, "severity": "warning", "message": "Cooling compartment above 10°C"}, "link_down": LINK_DOWN}
    DAILY = ("sales_today", "revenue_today_pln")

    def init_state(self):
        self.state.update(slots={name: self.rng.randint(0, 12) for name, _ in self.ITEMS}, slot_capacity=12,
                          sales_today=0, revenue_today_pln=0.0, temp_c=6.0, last_sale=None)

    def update(self, dt, env):
        s = self.state
        s["temp_c"] = approach(s["temp_c"], 13 if "cooling_fault" in self.faults else 6, 0.01, dt) + self.r(-.05, .05)
        if self.chance(self.cfg.get("sales_per_hour", 8) * env["occupancy"], dt):
            name, price = self.rng.choice(self.ITEMS)
            if s["slots"][name] > 0:
                s["slots"][name] -= 1
                s["sales_today"] += 1
                s["revenue_today_pln"] += price
                s["last_sale"] = name

    def checks(self):
        empty = [k for k, v in self.state["slots"].items() if v == 0]
        if len(empty) >= 3:
            return [("stock", "warning", f"{len(empty)} slots empty")]
        return []

    def display(self):
        s = self.state
        stock = sum(s["slots"].values())
        return [["Stock", f"{stock}/{len(s['slots']) * s['slot_capacity']}"], ["Sales today", s["sales_today"]],
                ["Revenue", f"{s['revenue_today_pln']:.2f} PLN"], ["Temp", f"{s['temp_c']:.1f} °C"]]

    def cmd_restock(self):
        for k in self.state["slots"]:
            self.state["slots"][k] = self.state["slot_capacity"]


class MeetingDisplay(Device):
    TYPE = "meeting_display"; CATEGORY = "Amenities"; ICON = "📺"
    TITLES = ["Weekly sync", "Client call", "Project kickoff", "Budget review", "1:1", "Sprint planning", "Design review",
              "All-hands prep", "Interview", "Retrospective", "Vendor demo", "Quarterly planning"]
    COMMANDS = {"power_on": {"label": "Power on"}, "power_off": {"label": "Power off"},
                "switch_input": {"label": "Switch input", "params": {"input": {"type": "select", "options": ["HDMI 1", "HDMI 2", "USB-C", "Wireless share"], "default": "HDMI 1"}}}}
    FAULTS = {"link_down": LINK_DOWN}

    def init_state(self):
        self.state.update(power="standby", input="HDMI 1", in_meeting=False, meeting=None, participants=0,
                          room=self.cfg.get("room", "Meeting room"), seats=self.cfg.get("seats", 8))
        self._override = None

    def update(self, dt, env):
        s, now = self.state, env["now"]
        rnd = random.Random(f"{self.id}{now:%Y%m%d%H}")
        busy = now.weekday() < 5 and 8 <= now.hour < 18 and rnd.random() < 0.55 and now.minute < rnd.choice([30, 45, 60])
        s["in_meeting"] = busy
        s["meeting"] = rnd.choice(self.TITLES) if busy else None
        s["participants"] = rnd.randint(2, s["seats"]) if busy else 0
        if s.get("message") and self.now() > getattr(self, "_msg_until", 0):
            s["message"] = None
        s["power"] = self._override or ("on" if busy or s.get("message") else "standby")
        self.standby = s["power"] != "on"

    def display(self):
        s = self.state
        out = [["Room", s["room"]], ["Meeting", s["meeting"] or "free"], ["People", s["participants"]], ["Screen", s["power"]]]
        if s.get("message"):
            out.append(["Message", s["message"]])
        return out

    DATA_HINT = '{"message": "Lunch is served in the kitchen!", "seconds": 120}'

    def on_data(self, payload):
        msg = payload.get("message") if isinstance(payload, dict) else str(payload)
        secs = payload.get("seconds", 120) if isinstance(payload, dict) else 120
        self.state["message"] = str(msg)[:200]
        self._msg_until = self.now() + float(secs)
        return {"showing": self.state["message"], "for_s": secs}

    def cmd_power_on(self): self._override = "on"
    def cmd_power_off(self): self._override = "standby"
    def cmd_switch_input(self, input): self.state["input"] = input


class Elevator(Device):
    TYPE = "elevator"; CATEGORY = "Building"; ICON = "🛗"
    COMMANDS = {"call": {"label": "Call to floor", "params": {"floor": {"type": "number", "default": 0, "min": 0, "max": 6}}},
                "out_of_service": {"label": "Set out of service"}, "return_to_service": {"label": "Return to service"}}
    FAULTS = {"door_fault": {"rate": 0.03, "severity": "critical", "message": "Door obstruction fault - car stopped", "auto": (60, 240)},
              "leveling_error": {"rate": 0.02, "severity": "warning", "message": "Leveling error > 15 mm at landing"}, "link_down": LINK_DOWN}
    DAILY = ("trips_today",)

    def init_state(self):
        self.state.update(floor=0, target=0, direction="idle", doors="closed", load_kg=0, trips_today=0,
                          in_service=True, floors=self.cfg.get("floors", 5))
        self._t = 0.0

    def update(self, dt, env):
        s = self.state
        if not s["in_service"] or "door_fault" in self.faults:
            s["direction"] = "stopped"
            return
        self._t += dt
        if s["floor"] == s["target"]:
            s["direction"] = "idle"
            s["doors"] = "open" if self._t < 6 else "closed"
            if self._t > 8 and self.chance(90 * (0.2 + env["activity"]), dt):
                s["target"] = self.rng.randint(0, s["floors"] - 1)
                s["load_kg"] = self.rng.randint(0, 9) * 75
                self._t = 0.0
        elif self._t > 2.5:
            s["doors"] = "closed"
            step = 1 if s["target"] > s["floor"] else -1
            s["direction"] = "up" if step > 0 else "down"
            s["floor"] += step
            self._t = 0.0
            if s["floor"] == s["target"]:
                s["trips_today"] += 1

    def display(self):
        s = self.state
        return [["Floor", s["floor"]], ["Moving", s["direction"]], ["Doors", s["doors"]], ["Load", f"{s['load_kg']} kg"], ["Trips", s["trips_today"]]]

    def cmd_call(self, floor):
        self.state["target"] = int(clamp(floor, 0, self.state["floors"] - 1))

    def cmd_out_of_service(self):
        self.state["in_service"] = False

    def cmd_return_to_service(self):
        self.state["in_service"] = True
        self.clear_fault("leveling_error", "re-levelled")


# =========================================================== security & safety
class IpCamera(Device):
    TYPE = "ip_camera"; CATEGORY = "Security"; ICON = "📷"
    COMMANDS = {"toggle_recording": {"label": "Start/stop recording"}, "snapshot": {"label": "Take snapshot"}}
    FAULTS = {"stream_lost": {"rate": 0.04, "severity": "offline", "message": "Video stream lost", "auto": (20, 120)},
              "lens_obstructed": {"rate": 0.015, "severity": "warning", "message": "Image obstructed or out of focus (tamper detection)"},
              "link_down": LINK_DOWN}
    DAILY = ("motion_events_today",)

    def init_state(self):
        self.state.update(recording=True, resolution=self.cfg.get("resolution", "2688x1520"), fps=self.cfg.get("fps", 20),
                          bitrate_mbps=4.0, night_mode=False, motion_events_today=0, last_motion=None, retention_days=self.cfg.get("retention_days", 30))

    def update(self, dt, env):
        s = self.state
        h = env["now"].hour
        s["night_mode"] = h >= 17 or h < 7
        if self.chance(40 * (0.1 + env["activity"]), dt):
            s["motion_events_today"] += 1
            s["last_motion"] = env["now"].strftime("%H:%M:%S")
        s["bitrate_mbps"] = (self.r(2.5, 6) if s["recording"] else 0.0)

    def display(self):
        s = self.state
        return [["Recording", onoff(s["recording"], "REC", "stopped")], ["Mode", "night IR" if s["night_mode"] else "day"],
                ["Motion today", s["motion_events_today"]], ["Bitrate", f"{s['bitrate_mbps']:.1f} Mb/s"]]

    def cmd_toggle_recording(self):
        self.state["recording"] = not self.state["recording"]
        return {"recording": self.state["recording"]}

    def cmd_snapshot(self):
        return {"file": f"/nvr/snapshots/{self.id}_{int(self.now())}.jpg"}


class DoorAccess(Device):
    TYPE = "door_access"; CATEGORY = "Security"; ICON = "🚪"
    COMMANDS = {"unlock": {"label": "Unlock (5 s pulse)"}, "hold_unlocked": {"label": "Hold unlocked"},
                "lock": {"label": "Lock / normal mode"}, "lockdown": {"label": "Lockdown"}, "acknowledge": {"label": "Acknowledge alarm"}}
    FAULTS = {"door_forced": {"rate": 0.01, "severity": "critical", "message": "DOOR FORCED OPEN", "fix": "acknowledge"},
              "held_open": {"rate": 0.06, "severity": "warning", "message": "Door held open > 60 s", "auto": (30, 150)},
              "link_down": LINK_DOWN}
    DAILY = ("granted_today", "denied_today")

    def init_state(self):
        self.state.update(mode="normal", locked=True, door_open=False, granted_today=0, denied_today=0,
                          last_badge=None, door=self.cfg.get("door", "Door"))
        self._relock = 0.0

    def update(self, dt, env):
        s, now = self.state, self.now()
        if s["mode"] == "unlocked":
            s["locked"] = False
        elif s["mode"] == "lockdown":
            s["locked"] = True
        elif not s["locked"] and now > self._relock:
            s["locked"] = True
        if self.chance(self.cfg.get("swipes_per_hour", 40) * env["activity"], dt):
            people = self.company.people or [{"name": "Unknown", "badge": "00000"}]
            p = self.rng.choice(people)
            ok = s["mode"] != "lockdown" and self.rng.random() > 0.04
            s["last_badge"] = {"name": p["name"], "badge": p["badge"], "result": "granted" if ok else "denied",
                               "time": env["now"].strftime("%H:%M:%S")}
            if ok:
                s["granted_today"] += 1
                s["locked"] = False
                self._relock = now + 5
            else:
                s["denied_today"] += 1
        s["door_open"] = (not s["locked"] and now < self._relock) or self.has("held_open", "door_forced")

    def display(self):
        s = self.state
        lb = s["last_badge"]
        return [["Door", s["door"]], ["Lock", "unlocked" if not s["locked"] else "locked"], ["Mode", s["mode"]],
                ["Last badge", f"{lb['name']} ({lb['result']})" if lb else "-"], ["Granted", s["granted_today"]]]

    def cmd_unlock(self):
        self.state["locked"] = False
        self._relock = self.now() + 5

    def cmd_hold_unlocked(self): self.state["mode"] = "unlocked"

    def cmd_lock(self):
        self.state.update(mode="normal", locked=True)

    def cmd_lockdown(self):
        self.state.update(mode="lockdown", locked=True)

    def cmd_acknowledge(self):
        if not self.clear_fault("door_forced", "acknowledged by security"):
            raise CommandError("No active alarm")


class SmokeDetector(BatteryMixin, Device):
    TYPE = "smoke_detector"; CATEGORY = "Safety"; ICON = "🔥"
    DRAIN_PCT_PER_H = 0.01
    COMMANDS = {"test": {"label": "Run alarm test"}, "silence": {"label": "Silence alarm"}, "replace_battery": {"label": "Replace battery"},
                "disable": {"label": "Isolate detector (maintenance - no fire detection)"}, "enable": {"label": "Return detector to service"}}
    FAULTS = {"alarm": {"rate": 0.004, "severity": "critical", "message": "SMOKE ALARM - smoke detected", "auto": (40, 120), "fix": "silence"},
              "dirty_chamber": {"rate": 0.005, "severity": "warning", "message": "Sensing chamber dirty - clean or replace"},
              "link_down": RADIO_LOST}

    def init_state(self):
        self.state.update(obscuration_pct_m=0.1, co_ppm=0.0, alarm=False, last_test=None, disabled=False)
        self.init_battery()

    def update(self, dt, env):
        s = self.state
        smoke = "alarm" in self.faults
        s["alarm"] = smoke and not s.get("disabled")          # an isolated detector cannot raise the alarm
        self.standby = bool(s.get("disabled"))
        s["obscuration_pct_m"] = approach(s["obscuration_pct_m"], 4.5 if smoke else 0.1, 0.2, dt) + self.r(0, 0.02)
        s["co_ppm"] = max(0.0, self.r(-1, 2))
        self.drain(dt)

    def checks(self):
        out = self.battery_checks()
        if self.state["alarm"] and "alarm" not in self.faults:     # controller reports an alarm of its own
            out.append(("alarm", "critical", self.FAULTS["alarm"]["message"]))
        return out

    def display(self):
        s = self.state
        return [["Alarm", onoff(s["alarm"], "ALARM", "normal")], ["Smoke", f"{s['obscuration_pct_m']:.1f} %/m"], ["Battery", f"{s['battery_pct']:.0f}%"]]

    def cmd_test(self):
        self.state["last_test"] = self.company.clock.strftime("%Y-%m-%d %H:%M")
        return {"test": "passed"}

    def cmd_silence(self):
        self.clear_fault("alarm", "silenced - false alarm confirmed")

    def cmd_disable(self):
        self.state["disabled"] = True
        return {"disabled": True, "note": "detector isolated - no fire detection from this head"}

    def cmd_enable(self):
        self.state["disabled"] = False
        return {"disabled": False}


class DoorContact(BatteryMixin, Device):
    """Independent magnetic door contact. Reports the TRUE open/closed state of the door it observes
    (config.observes = door_access id), so a manipulated access reader can be cross-checked."""
    TYPE = "door_contact"; CATEGORY = "Security"; ICON = "🧲"
    DRAIN_PCT_PER_H = 0.01
    COMMANDS = {"replace_battery": {"label": "Replace battery"}}
    FAULTS = {"tamper": {"rate": 0.004, "severity": "warning", "message": "Contact cover opened (tamper switch)"},
              "link_down": RADIO_LOST}
    DAILY = ("openings_today",)

    def init_state(self):
        self.state.update(door_open=False, openings_today=0, rssi_dbm=self.r(-85, -55))
        self.init_battery()

    def update(self, dt, env):
        s = self.state
        src = self.peer(self.cfg.get("observes"))
        is_open = bool(src.state.get(self.cfg.get("observes_metric", "door_open"))) if src is not None else False
        if is_open and not s["door_open"]:
            s["openings_today"] += 1
        s["door_open"] = is_open
        s["rssi_dbm"] = clamp(s["rssi_dbm"] + self.r(-0.5, 0.5), -100, -40)
        self.drain(dt)

    def checks(self):
        return self.battery_checks()

    def display(self):
        s = self.state
        return [["Door", onoff(s["door_open"], "OPEN", "closed")], ["Openings today", s["openings_today"]],
                ["Battery", f"{s['battery_pct']:.0f}%"]]


class MotionSensor(BatteryMixin, Device):
    TYPE = "motion_sensor"; CATEGORY = "Sensors"; ICON = "👁️"
    COMMANDS = {"replace_battery": {"label": "Replace battery"}}
    FAULTS = {"link_down": RADIO_LOST}
    DAILY = ("events_today",)

    def init_state(self):
        self.state.update(motion=False, last_motion=None, events_today=0, lux=100.0)
        self.init_battery()

    def update(self, dt, env):
        s = self.state
        s["motion"] = self.rng.random() < 0.6 * env["occupancy"]
        if s["motion"]:
            s["events_today"] += 1
            s["last_motion"] = env["now"].strftime("%H:%M:%S")
        h = env["now"].hour
        s["lux"] = (400 if env["occupancy"] > 0.15 else 5) + 300 * max(0.0, math.sin((h - 6) / 12 * math.pi)) * (6 <= h <= 18)
        self.drain(dt)

    def checks(self):
        return self.battery_checks()

    def display(self):
        s = self.state
        return [["Motion", onoff(s["motion"], "yes", "no")], ["Last", s["last_motion"] or "-"], ["Lux", f"{s['lux']:.0f}"], ["Battery", f"{s['battery_pct']:.0f}%"]]


class WaterLeakSensor(BatteryMixin, Device):
    TYPE = "water_leak"; CATEGORY = "Safety"; ICON = "💧"
    DRAIN_PCT_PER_H = 0.01
    COMMANDS = {"acknowledge": {"label": "Acknowledge (leak fixed)"}, "replace_battery": {"label": "Replace battery"}}
    FAULTS = {"leak": {"rate": 0.006, "severity": "critical", "message": "WATER LEAK DETECTED", "fix": "acknowledge"}, "link_down": RADIO_LOST}

    def init_state(self):
        self.state.update(leak=False, temp_c=19.0)
        self.init_battery()

    def update(self, dt, env):
        self.state["leak"] = "leak" in self.faults
        self.state["temp_c"] = approach(self.state["temp_c"], env["indoor_c"] - 2, 0.01, dt)
        self.drain(dt)

    def checks(self):
        return self.battery_checks()

    def display(self):
        s = self.state
        return [["Leak", onoff(s["leak"], "LEAK", "dry")], ["Temp", f"{s['temp_c']:.1f} °C"], ["Battery", f"{s['battery_pct']:.0f}%"]]

    def cmd_acknowledge(self):
        if not self.clear_fault("leak", "acknowledged, area dried"):
            raise CommandError("No leak alarm active")
