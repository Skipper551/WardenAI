"""Generates the three fictional companies and all their device files.

    python generate.py            (re)create company1, company2, company3

Everything here is invented: company names, people, brands, models, serial numbers,
MAC addresses (locally-administered 02:xx range) and IPs (private 10.x range).
Re-running overwrites company.json, devices/, network/ and inventory.csv but keeps logs/, state/ and output/.
"""
from __future__ import annotations

import csv
import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent

# ------------------------------------------------------------------ fictional brands
BRANDS = {
    "workstation": [("Corelith", "Vertex D7 Desktop"), ("Novabyte", "OfficeLine 5500")],
    "laptop": [("Corelith", "AirBook 14 G3"), ("Novabyte", "TravelPro X13")],
    "server": [("Ironvale Systems", "IV-R740 2U"), ("Corelith", "Stratus S2 1U")],
    "nas": [("Datavault", "DV-1240 RackStation")],
    "router": [("Routelight", "RL-9000 Edge Router")],
    "firewall": [("Bastionwall", "BW-600 NGFW")],
    "switch": [("Netvalt", "NV-2448P PoE+ Switch")],
    "access_point": [("Netvalt", "NV-AX6 Wi-Fi 6 AP")],
    "iot_gateway": [("Zygonet", "ZG-Hub 3 Zigbee/LoRa")],
    "printer": [("Printora", "P-MFC 4520 Color MFP"), ("Inkwell Dynamics", "IW-Laser 710")],
    "label_printer": [("Tagwave", "TL-410 Thermal Label")],
    "ups": [("Voltreon", "VX-10K Online UPS")],
    "pdu": [("Voltreon", "VP-24 Metered PDU")],
    "generator": [("Dieselmark", "DM-250 Standby Genset")],
    "smart_cooler": [("Thermaxis", "CoolSense CX-400"), ("Kryovale", "ChillCab KC-300")],
    "freezer": [("Kryovale", "DeepFreeze KF-700")],
    "temp_probe": [("Sentrix", "TS-1 Wireless Probe")],
    "radiator": [("Calderra", "SmartValve TRV-2")],
    "thermostat": [("Calderra", "Zone Pro T5")],
    "hvac_unit": [("Airvana", "AHU-Compact 6000")],
    "crac_unit": [("Airvana", "PrecisionCool PC-60")],
    "air_quality": [("Sentrix", "AirSense Q3")],
    "smart_light": [("Lumora", "LinearLED Pro DALI")],
    "smart_plug": [("Lumora", "PlugIQ 16A")],
    "coffee_machine": [("Brewmatic", "BaristaPro 900")],
    "vending_machine": [("Vendico", "SnackTower V8")],
    "meeting_display": [("Visiora", "RoomView 65 Touch")],
    "elevator": [("Liftronic", "LX-1600 MRL")],
    "ip_camera": [("Opticore", "OC-4K Dome")],
    "door_access": [("Sentrix", "AccessPoint R20 Reader")],
    "door_contact": [("Sentrix", "DC-3 Magnetic Door Contact")],
    "smoke_detector": [("Fumora", "FD-200 Optical")],
    "motion_sensor": [("Sentrix", "PIR-M2")],
    "water_leak": [("Aquaguard", "AG-Leak 1")],
    "cnc_machine": [("Machtor", "VMC-850 5-Axis")],
    "printer_3d": [("Layerforge", "LF-Pro 400")],
    "plc": [("Automax", "AX-1500 CPU")],
    "robot_arm": [("Kinetra", "KR-10 Cobot")],
    "air_compressor": [("Pneumacore", "PC-37 VSD")],
    "laser_cutter": [("Photonix", "PX-3015 Fiber 6 kW")],
    "ev_charger": [("Chargeflux", "CF-22 Wallbox")],
    "patient_monitor": [("Vitanexa Medical", "VX-12 Bedside Monitor")],
    "infusion_pump": [("Medifuse", "MF-Volumetric 3")],
    "ventilator": [("Aerolune", "AL-800 ICU Ventilator")],
    "imaging_scanner": [("Radionyx", "RX scanner")],
    "lab_analyzer": [("Labcore", "LC-Series Analyzer")],
    "nurse_call": [("Carelink", "CL-Ward Station")],
    "smart_bed": [("Restwell Medical", "RW-Care Bed")],
    "medical_gas": [("Gasguard", "GG-Alarm Panel")],
    "sterilizer": [("Sterimax", "SM-Autoclave 300")],
}
ABBR = {
    "workstation": "WS", "laptop": "LT", "server": "SRV", "nas": "NAS", "router": "RTR", "firewall": "FW", "switch": "SW",
    "access_point": "AP", "iot_gateway": "GW", "printer": "PRN", "label_printer": "LBL", "ups": "UPS", "pdu": "PDU",
    "generator": "GEN", "smart_cooler": "FRG", "freezer": "FRZ", "temp_probe": "TMP", "radiator": "RAD",
    "thermostat": "THS", "hvac_unit": "AHU", "crac_unit": "CRAC", "air_quality": "AQ", "smart_light": "LGT",
    "smart_plug": "PLG", "coffee_machine": "COF", "vending_machine": "VND", "meeting_display": "MTG", "elevator": "ELV",
    "ip_camera": "CAM", "door_access": "DOOR", "door_contact": "DCT", "smoke_detector": "SMK", "motion_sensor": "MOT", "water_leak": "LEAK",
    "cnc_machine": "CNC", "printer_3d": "P3D", "plc": "PLC", "robot_arm": "ROB", "air_compressor": "CMP",
    "laser_cutter": "LSR", "ev_charger": "EVC", "patient_monitor": "MON", "infusion_pump": "PUMP", "ventilator": "VENT",
    "imaging_scanner": "IMG", "lab_analyzer": "LAB", "nurse_call": "NC", "smart_bed": "BED", "medical_gas": "GAS",
    "sterilizer": "STER",
}
VLAN = {"Network": 10, "Servers": 20, "Power": 20, "Computers": 30, "Printers": 40, "Security": 60,
        "Production": 70, "Automation": 70, "Utilities": 70, "Medical": 80, "Imaging": 80, "Laboratory": 80}
WIRELESS_RADIO = {"temp_probe", "radiator", "air_quality", "smoke_detector", "motion_sensor", "water_leak", "smart_bed",
                  "door_contact"}
WIRELESS_WIFI = {"laptop", "infusion_pump"}
CATEGORY = {}   # filled from the simulator registry

FIRST = ["Anna", "Piotr", "Katarzyna", "Tomasz", "Magdalena", "Marek", "Agnieszka", "Jakub", "Ewa", "Michał", "Zofia", "Paweł",
         "Joanna", "Krzysztof", "Natalia", "Adam", "Olga", "Bartosz", "Julia", "Kamil", "Marta", "Filip", "Ida", "Szymon",
         "Laura", "Igor", "Helena", "Dawid", "Emilia", "Oskar", "Liam", "Sofia", "Noah", "Mia", "Lucas", "Elena"]
LAST = ["Nowicki", "Wrona", "Zielińska", "Kowal", "Sadowska", "Lis", "Borowiec", "Malina", "Krzak", "Jaworska", "Wilk",
        "Dąbek", "Sosna", "Kruk", "Brzoza", "Głowacka", "Pietrzyk", "Wierzba", "Orzeł", "Sikora", "Grabowska", "Mróz",
        "Halden", "Brook", "Thorne", "Vance", "Ashby", "Marlow", "Quinn", "Fairley"]


class Builder:
    def __init__(self, cid, prefix, octet, seed):
        self.cid, self.prefix, self.octet = cid, prefix, octet
        self.rng = random.Random(seed)
        self.devices = []
        self.counters = {}
        self.ipn = {}
        self.zones = {}
        self.people = []
        self.zone_of = {}
        self.core_ids = []

    # ----------------------------------------------------------- people
    def make_people(self, n, roles):
        used = set()
        while len(self.people) < n:
            name = f"{self.rng.choice(FIRST)} {self.rng.choice(LAST)}"
            if name in used:
                continue
            used.add(name)
            self.people.append({"name": name, "badge": f"{self.rng.randint(10000, 99999)}", "role": self.rng.choice(roles)})
        return self.people

    # ----------------------------------------------------------- devices
    def add(self, dtype, name, zone, room, config=None, uplink=None, vlan=None):
        from fakeiot.devices import DEVICE_TYPES
        cat = DEVICE_TYPES[dtype].CATEGORY
        abbr = ABBR[dtype]
        self.counters[abbr] = self.counters.get(abbr, 0) + 1
        did = f"{self.prefix}-{abbr}-{self.counters[abbr]:03d}"
        v = vlan or VLAN.get(cat, 50)
        self.ipn[v] = self.ipn.get(v, 9) + 1
        n = self.ipn[v]
        ip = f"10.{self.octet}.{v + n // 250}.{n % 250 + 1}"
        brand, model = self.rng.choice(BRANDS[dtype])
        if dtype == "imaging_scanner":
            model = {"CT": "RX-CT 128 Slice", "MRI": "MV-3T MRI", "X-Ray": "RX-DR Digital X-Ray"}[config["modality"]]
            brand = {"MRI": "Magnevia"}.get(config["modality"], brand)
        z = self.zones.get(zone, {})
        if uplink is None:
            if dtype in WIRELESS_RADIO and z.get("gw"):
                uplink = z["gw"]
            elif dtype in WIRELESS_WIFI and z.get("ap"):
                uplink = self.rng.choice(z["ap"])
            else:
                uplink = z.get("switch")
        mac = "02:%02x:%02x:%02x:%02x:%02x" % (self.octet, *[self.rng.randint(0, 255) for _ in range(4)])
        spec = {
            "id": did, "name": name, "type": dtype, "category": cat,
            "manufacturer": brand, "model": model,
            "serial": f"{brand[:2].upper()}{self.rng.randint(100, 999)}-{self.rng.randint(100000, 999999)}",
            "firmware": f"{self.rng.randint(1, 6)}.{self.rng.randint(0, 12)}.{self.rng.randint(0, 40)}",
            "mac": mac, "ip": ip, "vlan": v, "uplink": uplink,
            "location": {"building": z.get("building", ""), "floor": z.get("floor", 0), "zone": z.get("name", zone), "room": room},
            "installed": str(date(2019, 1, 1) + timedelta(days=self.rng.randint(0, 2700))),
            "simulated": True,
            "config": config or {},
        }
        self.devices.append(spec)
        self.zone_of[did] = zone
        return did

    def zone(self, key, name, building, floor, uplink, aps=1, gateway=True, ports=48):
        z = {"key": key, "name": name, "building": building, "floor": floor}
        self.zones[key] = z
        z["switch"] = self.add("switch", f"{name} switch", key, "Comms cabinet", {"ports": ports, "hostname": f"sw-{key.lower()}"}, uplink=uplink)
        z["ap"] = [self.add("access_point", f"{name} Wi-Fi AP {i + 1}", key, "Ceiling", {"capacity": 30}, uplink=z["switch"]) for i in range(aps)]
        if gateway:
            z["gw"] = self.add("iot_gateway", f"{name} IoT gateway", key, "Comms cabinet", {"protocol": "Zigbee 3.0"}, uplink=z["switch"])
        return z

    def workstation(self, zone, room, person, kind="workstation", always_on=False, prefix="WS"):
        n = self.counters.get(ABBR[kind], 0) + 1
        cfg = {"hostname": f"{self.prefix}-{prefix}{n:03d}", "user": person["name"], "os": "Windows 11 Pro (simulated)",
               "arrive": round(self.rng.uniform(7.0, 9.5), 2), "leave": round(self.rng.uniform(15.5, 18.5), 2)}
        if always_on:
            cfg["always_on"] = True
        title = "Laptop" if kind == "laptop" else "PC"
        return self.add(kind, f"{title} - {person['name']}", zone, room, cfg)

    def cooler_with_probe(self, dtype, name, zone, room, setpoint, contents, alarm_delta=3):
        cid = self.add(dtype, name, zone, room, {"setpoint_c": setpoint, "contents": contents, "alarm_delta_c": alarm_delta})
        self.add("temp_probe", f"{name} - independent probe", zone, room,
                 {"follows": cid, "max_c": setpoint + alarm_delta + 1, "humidity": 60})
        return cid

    def server(self, name, zone, rack, hostname, role, services, base_load=0.3, pattern="steady", disks=None, cores=32, ram=128, growth=0.05):
        return self.add("server", name, zone, f"Rack {rack}", {
            "hostname": hostname, "role": role, "os": "Linux (simulated)" if "Windows" not in role else "Windows Server (simulated)",
            "services": services, "base_load": base_load, "pattern": pattern, "cores": cores, "ram_gb": ram,
            "disks": disks or {"/": 240, "/data": 4000}, "rack": rack, "idle_w": 140, "w_per_pct": 3.0,
            "net_mbps": 400, "disk_growth_pct_h": growth})

    def network_core(self, wan_ip, isp, hostname_base, zone_name="Server room", building="HQ", floor=0):
        self.zones["CORE"] = {"key": "CORE", "name": zone_name, "building": building, "floor": floor}
        r = self.add("router", "Internet edge router", "CORE", "Server room", {"wan_ip": wan_ip, "isp": isp, "wan_mbps": 1000, "hostname": f"{hostname_base}-rtr01"}, uplink=None)
        f = self.add("firewall", "Perimeter firewall", "CORE", "Server room", {"vpn_tunnels": 3, "hostname": f"{hostname_base}-fw01"}, uplink=r)
        c = self.add("switch", "Core switch", "CORE", "Server room", {"ports": 48, "hostname": f"{hostname_base}-core01"}, uplink=f)
        self.zones["CORE"]["switch"] = c
        self.core_ids = [r, f, c]
        return c

    # ----------------------------------------------------------- security wiring (appended last: keeps old IDs/IPs)
    def ids(self, dtype=None, name=None, rack=None):
        return [d["id"] for d in self.devices if (not dtype or d["type"] == dtype) and (not name or name in d["name"])
                and (not rack or d["config"].get("rack") == rack)]

    def spec(self, did):
        return next(d for d in self.devices if d["id"] == did)

    def wire(self, ups_map):
        """Independent observers, rack power (PDU outlets), UPS backing, robot->PLC control, bed->monitor checks.

        ups_map: {ups_id: [targets]}; target = device id, "rack:<R>", "zone:<key>" (zone switch) or "type:<t>".
        """
        # NAS units sit in a rack too (their room is "Rack <R>")
        for d in self.devices:
            if d["type"] == "nas" and d["location"]["room"].startswith("Rack "):
                d["config"]["rack"] = d["location"]["room"][5:]
        # one independent magnetic contact per access-controlled door
        for d in [x for x in self.devices if x["type"] == "door_access"]:
            self.add("door_contact", f"{d['name']} - door contact", self.zone_of[d["id"]], d["location"]["room"],
                     {"observes": d["id"], "observes_metric": "door_open", "measures": "door_open", "door": d["config"].get("door")})
        # one rack-inlet probe per server rack, measuring the air a server actually breathes
        racks = {}
        for d in self.devices:
            if d["type"] == "server":
                racks.setdefault(d["config"]["rack"], []).append(d)
        for rack, srvs in racks.items():
            self.add("temp_probe", f"Rack {rack} inlet probe", self.zone_of[srvs[0]["id"]], f"Rack {rack}",
                     {"observes": srvs[0]["id"], "observes_metric": "inlet_c", "measures": "temp_c", "rack_inlet": rack,
                      "max_c": 30, "humidity": 40, "base_c": 22})
        # rack power: every rack device on a unique PDU outlet; dual-PSU servers also on feed B
        for rack in sorted({d["config"].get("rack") for d in self.devices if d["type"] == "pdu"}):
            feed_a = next(iter(self.ids("pdu", "feed A", rack)), None)
            feed_b = next(iter(self.ids("pdu", "feed B", rack)), None)
            members = [d for d in self.devices if d["config"].get("rack") == rack and d["type"] != "pdu"]
            for k, d in enumerate(members, 1):
                d["config"].update(pdu=feed_a, outlet=k)
                if d["type"] == "server" and feed_b:
                    d["config"].update(pdu_b=feed_b, outlet_b=k)
        # UPS backing
        for ups, targets in ups_map.items():
            for t in targets:
                if t.startswith("rack:"):
                    found = [d["id"] for d in self.devices if d["config"].get("rack") == t[5:]]
                elif t.startswith("zone:"):
                    found = [self.zones[t[5:]]["switch"]]
                elif t.startswith("type:"):
                    found = self.ids(t[5:])
                else:
                    found = [t]
                for did in found:
                    self.spec(did)["config"]["ups"] = ups
        # robot cell i is controlled by line PLC i
        for robot, plc in zip(self.ids("robot_arm"), self.ids("plc")):
            self.spec(robot)["config"]["plc"] = plc
        # a smart bed's 'occupied' can be checked against the bedside monitor of the same bed (patient_id)
        monitors = {d["config"].get("bed"): d["id"] for d in self.devices if d["type"] == "patient_monitor"}
        for d in self.devices:
            if d["type"] == "smart_bed" and d["config"].get("bed") in monitors:
                d["config"].update(observes=monitors[d["config"]["bed"]], observes_metric="patient_id", measures="occupied")

    def redundancy(self, core_b_ups=None, extra=()):
        """Part-2 security wiring, appended last so earlier IDs/IPs stay the same.

        * a second core switch; every zone switch on core A gets config.uplink_backup = core B
        * extra redundant units (second CRAC / UPS) given as (type, name, zone, room, config)
        * cameras that cover an access-controlled door (config.covers = door id, same room)
        * synthetic admin credentials on NAS units and SNMP communities on routers - clearly fake values that
          let the security team test credential-leak detection (they are part of the asset inventory)
        """
        import hashlib
        core_a = self.zones["CORE"]["switch"]
        a = self.spec(core_a)
        host = (a["config"].get("hostname") or "core01").replace("core01", "core02")
        cb = self.add("switch", "Core switch B", "CORE", "Server room", {"ports": 48, "hostname": host}, uplink=a["uplink"])
        if core_b_ups:
            self.spec(cb)["config"]["ups"] = core_b_ups
        for key, z in self.zones.items():
            sw = z.get("switch")
            if key != "CORE" and sw and self.spec(sw)["uplink"] == core_a:
                self.spec(sw)["config"]["uplink_backup"] = cb
        for dtype, name, zone, room, cfg in extra:
            self.add(dtype, name, zone, room, cfg)
        for door in [d for d in self.devices if d["type"] == "door_access"]:
            for cam in self.devices:
                if cam["type"] == "ip_camera" and cam["location"]["room"] == door["location"]["room"] \
                        and "covers" not in cam["config"]:
                    cam["config"]["covers"] = door["id"]

        def fake(did, what):
            return "Synth-" + hashlib.sha256(f"{self.cid}:{did}:{what}".encode()).hexdigest()[:10]
        for d in self.devices:
            if d["type"] == "nas":
                d["config"].update(admin_user="nasadmin", admin_password=fake(d["id"], "pw"))
            elif d["type"] == "router":
                d["config"]["snmp_community"] = fake(d["id"], "snmp").lower()
        return cb

    def write(self, info):
        from fakeiot.topology import criticality_for, dependencies_from_specs
        by_id = {d["id"]: d for d in self.devices}
        for d in self.devices:
            d.pop("criticality", None)
            d["criticality"] = criticality_for(d, by_id)
        folder = ROOT / self.cid
        folder.mkdir(exist_ok=True)
        for sub in ("devices", "network"):
            if (folder / sub).exists():
                shutil.rmtree(folder / sub)
            (folder / sub).mkdir()
        info = {**info, "id": self.cid, "people": self.people, "device_count": len(self.devices),
                "zones": list(self.zones.values())}
        (folder / "company.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
        for d in self.devices:
            (folder / "devices" / f"{d['id']}.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
        with open(folder / "inventory.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "name", "type", "category", "manufacturer", "model", "serial", "firmware", "ip", "mac", "vlan",
                        "building", "floor", "zone", "room", "uplink", "installed"])
            for d in self.devices:
                loc = d["location"]
                w.writerow([d["id"], d["name"], d["type"], d["category"], d["manufacturer"], d["model"], d["serial"], d["firmware"],
                            d["ip"], d["mac"], d["vlan"], loc["building"], loc["floor"], loc["zone"], loc["room"], d["uplink"], d["installed"]])
        # topology tree
        kids = {}
        for d in self.devices:
            kids.setdefault(d["uplink"], []).append(d)

        def tree(did):
            d = next(x for x in self.devices if x["id"] == did)
            node = {"id": did, "name": d["name"], "type": d["type"], "ip": d["ip"]}
            ch = [tree(k["id"]) for k in kids.get(did, [])]
            if ch:
                node["children"] = ch
            return node

        roots = [tree(d["id"]) for d in kids.get(None, [])]
        vlans = {}
        for d in self.devices:
            vlans.setdefault(d["vlan"], set()).add(d["category"])
        (folder / "network" / "topology.json").write_text(json.dumps({
            "cidr": info["network"]["cidr"], "domain": info["network"]["domain"],
            "vlans": {str(k): {"subnet": f"10.{self.octet}.{k}.0/24", "used_by": sorted(v)} for k, v in sorted(vlans.items())},
            "tree": roots, "dependencies": dependencies_from_specs(self.devices)}, indent=2, ensure_ascii=False), encoding="utf-8")
        (folder / "run.py").write_text(RUN_PY.format(port=info["dashboard_port"], console=info["console_port"]), encoding="utf-8")
        return len(self.devices)


RUN_PY = '''"""Run only this company's simulation.

    python run.py                                   real time, restores the last snapshot
    python run.py --seed 7 --sim-start 2026-12-14T10:00 --paused     reproducible lab run (advance with /step)
    python run.py --auth                            require bearer tokens (../fakeiot_tokens.json)
"""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from fakeiot.auth import TokenStore  # noqa: E402
from fakeiot.clock import Clock  # noqa: E402
from fakeiot.company import Company  # noqa: E402
from fakeiot.server import serve  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Run one FakeIoT company")
    ap.add_argument("--port", type=int, default={port}, help="HTTP port (default {port})")
    ap.add_argument("--console-port", type=int, default={console}, help="TCP console port (0 = off)")
    ap.add_argument("--chaos", type=float, default=None, help="fault frequency multiplier (0 = no random faults)")
    ap.add_argument("--seed", type=int, default=None, help="deterministic run; disables snapshot restore")
    ap.add_argument("--sim-start", default=None, help="simulated clock start (ISO local time or 'now')")
    ap.add_argument("--paused", action="store_true", help="simulated clock that only advances via POST /step")
    ap.add_argument("--auth", action="store_true", help="require bearer tokens with read/operate/lab scopes")
    a = ap.parse_args()
    clock = Clock(start=a.sim_start, paused=a.paused)
    c = Company(HERE, seed=a.seed, clock=clock, restore=a.seed is None)
    if a.chaos is not None:
        c.chaos = a.chaos
    auth = TokenStore(HERE.parent / "fakeiot_tokens.json") if a.auth else None
    print(f"\\n  {{c.name}} - {{c.size}} simulated devices  (clock: {{c.clock.describe()['mode']}}, seed: {{a.seed}})")
    serve({{c.id: c}}, http_port=a.port, console_port=a.console_port or None, auth=auth)
'''


# ==================================================================== 1. normal office company
def build_office():
    b = Builder("company1", "BO", 10, 101)
    b.make_people(70, ["Consultant", "Senior Consultant", "Analyst", "HR", "Finance", "Office manager", "IT admin", "Partner"])
    core = b.network_core("203.0.113.10", "Vistula Fibre (fictional ISP)", "bo")
    srv = b.zone("SR", "Server room", "HQ", 0, core, aps=0, gateway=True, ports=24)
    b.server("Domain controller", "SR", "A1", "bo-dc01", "Windows AD / DNS / DHCP", ["adds", "dns", "dhcp", "ntp"], 0.12)
    b.server("File server", "SR", "A1", "bo-fs01", "Windows file server", ["smb", "dfs", "shadow-copy"], 0.2, "web", {"C:": 200, "D:": 8000}, growth=0.08)
    b.server("CRM & ERP app server", "SR", "A1", "bo-app01", "CRM / ERP", ["nginx", "crm-api", "erp-core", "postgresql", "redis"], 0.35, "web")
    b.server("Backup server", "SR", "A1", "bo-bkp01", "Backup", ["backup-agent", "dedup-engine"], 0.15, "batch", {"/": 200, "/backup": 20000})
    b.add("nas", "Archive NAS", "SR", "Rack A1", {"capacity_tb": 48})
    b.add("ups", "Server room UPS", "SR", "Rack A1", {"capacity_va": 6000})
    b.add("crac_unit", "Server room air conditioner", "SR", "Server room", {"setpoint_c": 21, "capacity_kw": 8})
    b.add("water_leak", "Server room floor leak sensor", "SR", "Under raised floor")
    b.add("smoke_detector", "Server room smoke detector", "SR", "Ceiling")
    b.add("ip_camera", "Server room camera", "SR", "Server room", {"retention_days": 90})
    b.add("door_access", "Server room door", "SR", "Server room", {"door": "Server room", "swipes_per_hour": 2})

    b.add("hvac_unit", "Rooftop air handling unit", "SR", "Roof", {"fan_kw": 11, "air_changes_h": 4})
    b.add("elevator", "Main elevator", "SR", "Core", {"floors": 4})
    rooms = ["Open space", "Open space", "Open space", "Focus room", "Corner office"]
    p = iter(b.people)
    meeting_names = ["Vistula", "Wawel", "Tatra", "Baltic", "Mazury", "Karkonosze"]
    for fl in (1, 2, 3):
        key = f"F{fl}"
        b.zone(key, f"Floor {fl}", "HQ", fl, core, aps=2)
        b.add("thermostat", f"Floor {fl} zone thermostat", key, "Corridor", {"zone": f"Floor {fl}", "setpoint_c": 21.5})
        for i in range(10):
            b.workstation(key, rooms[i % len(rooms)], next(p))
        for i in range(6):
            b.workstation(key, "Hot desk", next(p), kind="laptop")
        b.add("printer", f"Floor {fl} printer", key, "Print corner", {"color": fl != 2, "jobs_per_hour": 20, "ppm": 35})
        for i in range(6):
            b.add("radiator", f"Floor {fl} radiator {i + 1}", key, rooms[i % len(rooms)])
        for i in range(5):
            b.add("smart_light", f"Floor {fl} lights - {rooms[i]} {i + 1}", key, rooms[i], {"fixtures": 8})
        b.add("air_quality", f"Floor {fl} air quality", key, "Open space")
        for i in range(2):
            b.add("motion_sensor", f"Floor {fl} motion sensor {i + 1}", key, rooms[i])
            name = meeting_names[(fl - 1) * 2 + i]
            b.add("meeting_display", f"Meeting room '{name}' display", key, f"Meeting room {name}", {"room": name, "seats": 6 + 2 * i})
        for i in range(3):
            b.add("smoke_detector", f"Floor {fl} smoke detector {i + 1}", key, rooms[i])
        b.add("ip_camera", f"Floor {fl} corridor camera", key, "Corridor")
        b.add("door_access", f"Floor {fl} entrance", key, "Lift lobby", {"door": f"Floor {fl} entrance"})
    # kitchens & amenities
    b.add("coffee_machine", "Kitchen coffee machine (F1)", "F1", "Kitchen", {"cups_per_hour": 20})
    b.add("coffee_machine", "Kitchen coffee machine (F3)", "F3", "Kitchen", {"cups_per_hour": 14})
    b.cooler_with_probe("smart_cooler", "Kitchen fridge (F1)", "F1", "Kitchen", 5, "food & milk")
    b.cooler_with_probe("smart_cooler", "Kitchen fridge (F3)", "F3", "Kitchen", 5, "food & milk")
    b.add("vending_machine", "Snack vending machine", "F1", "Lobby")
    for load, w, duty in [("Kettle", 2000, 0.05), ("Microwave", 1100, 0.05), ("Dishwasher", 1800, 0.3), ("Water dispenser", 90, 0.4)]:
        b.add("smart_plug", f"Kitchen smart plug - {load}", "F1", "Kitchen", {"load": load, "load_w": w, "duty": duty, "schedule": "office"})
    b.add("water_leak", "Kitchen leak sensor (F1)", "F1", "Kitchen - under sink")
    b.add("ip_camera", "Reception camera", "F1", "Reception")
    b.add("ip_camera", "Garage camera", "F1", "Garage")
    b.add("door_access", "Main entrance", "F1", "Reception", {"door": "Main entrance", "swipes_per_hour": 60})
    for i in range(2):
        b.add("ev_charger", f"Garage EV charger {i + 1}", "F1", "Garage", {"max_kw": 22, "fleet": ["Company car WX-1101", "Company car WX-1102", "Visitor EV"]})
    # --- added for the security evaluation (appended so existing IDs/IPs stay the same)
    for feed in "AB":
        b.add("pdu", f"Rack A1 PDU feed {feed}", "SR", "Rack A1", {"rack": "A1", "max_a": 16, "feeds": 2})
    b.wire({b.ids("ups", "Server room UPS")[0]: ["rack:A1", *b.core_ids, "zone:SR"]})
    b.redundancy(extra=[("crac_unit", "Server room air conditioner 2", "SR", "Server room", {"setpoint_c": 21, "capacity_kw": 8}),
                        ("ups", "Server room UPS 2", "SR", "Rack A1", {"capacity_va": 6000})])
    b.spec(b.ids("switch", "Core switch B")[0])["config"]["ups"] = b.ids("ups", "Server room UPS 2")[0]
    info = {
        "name": "Brightwell & Orme Consulting",
        "legal_name": "Brightwell & Orme Consulting Sp. z o.o. (fictional)",
        "industry": "Business consulting (normal office company)",
        "tagline": "A regular 3-floor office: PCs, printers, radiators, meeting rooms, kitchen gadgets",
        "description": "Fictional mid-sized consulting firm. Typical office IT plus smart-building IoT.",
        "address": {"street": "ul. Zmyślona 14", "city": "Kraków", "country": "Poland", "note": "fictional address"},
        "founded": 2011, "employees": len(b.people), "schedule": "office", "indoor_c": 21.0, "server_room_c": 22.0,
        "network": {"cidr": "10.10.0.0/16", "domain": "brightwell-orme.lan", "wan_ip": "203.0.113.10"},
        "dashboard_port": 8001, "console_port": 2301, "chaos": 3, "telemetry_interval_s": 300, "outage_rate_h": 0.02,
    }
    return b, info


# ==================================================================== 2. engineering company
def build_engineering():
    b = Builder("company2", "KF", 20, 202)
    b.make_people(90, ["Mechanical engineer", "Design engineer", "CNC operator", "Technician", "Quality inspector",
                       "Production planner", "Electrical engineer", "Logistics", "IT admin", "Shift lead"])
    core = b.network_core("203.0.113.20", "Oder Networks (fictional ISP)", "kf", "Server room", "Office block")
    b.zone("DC", "Server room", "Office block", 0, core, aps=0, ports=48)
    racks = ["R1", "R2"]
    b.server("PDM / PLM server", "DC", "R1", "kf-pdm01", "Product data management", ["pdm-vault", "postgresql", "search-indexer"], 0.3, "web", {"/": 240, "/vault": 16000}, growth=0.1)
    b.server("CAD license server", "DC", "R1", "kf-lic01", "License manager", ["flexlm-sim", "license-portal"], 0.05)
    b.server("Git & CI server", "DC", "R1", "kf-git01", "Source control / CI", ["git", "ci-runner", "artifact-store"], 0.25, "web")
    b.server("MES / ERP server", "DC", "R1", "kf-mes01", "Manufacturing execution", ["mes-core", "opc-ua-gateway", "postgresql", "mqtt-broker"], 0.35, "web")
    for i in range(1, 5):
        b.server(f"Simulation cluster node {i}", "DC", "R2", f"kf-hpc0{i}", "HPC / FEA / CFD compute", ["slurm-node", "mpi", "fea-solver"],
                 0.75, "compute", {"/": 480, "/scratch": 7600}, cores=96, ram=512, growth=0.15)
    b.add("nas", "Engineering file NAS", "DC", "Rack R1", {"capacity_tb": 120})
    for r in racks:
        for feed in "AB":
            b.add("pdu", f"Rack {r} PDU feed {feed}", "DC", f"Rack {r}", {"rack": r, "max_a": 32, "feeds": 2})
    b.add("ups", "Server room UPS", "DC", "Server room", {"capacity_va": 20000})
    b.add("ups", "Production line UPS", "DC", "Electrical room", {"capacity_va": 10000})
    b.add("generator", "Standby diesel generator", "DC", "Yard", {"rated_kw": 400, "tank_l": 3000})
    for i in range(2):
        b.add("crac_unit", f"Server room cooling unit {i + 1}", "DC", "Server room", {"setpoint_c": 20, "capacity_kw": 25})
    b.add("water_leak", "Server room leak sensor", "DC", "Under raised floor")
    b.add("door_access", "Server room door", "DC", "Server room", {"door": "Server room", "swipes_per_hour": 2})
    b.add("ip_camera", "Server room camera", "DC", "Server room")

    p = iter(b.people)
    # engineering office
    b.zone("ENG", "Engineering office", "Office block", 1, core, aps=2)
    for i in range(14):
        ws = b.workstation("ENG", "Design studio", next(p), prefix="CAD")
        b.devices[-1]["config"].update(os="Windows 11 Pro for Workstations (simulated)", gpu="Fictional RTX-class 24 GB")
    for i in range(8):
        b.workstation("ENG", "Hot desk", next(p), kind="laptop")
    b.add("printer", "Office printer", "ENG", "Print corner", {"color": True})
    b.add("printer", "A0 plotter", "ENG", "Print corner", {"color": True, "jobs_per_hour": 4, "ppm": 2, "tray_capacity": 60})
    for i in range(8):
        b.add("radiator", f"Office radiator {i + 1}", "ENG", "Design studio" if i < 6 else "Meeting room")
    for i in range(6):
        b.add("smart_light", f"Office lights row {i + 1}", "ENG", "Design studio", {"fixtures": 6})
    for i, room in enumerate(["Gear", "Piston", "Turbine"]):
        b.add("meeting_display", f"Meeting room '{room}' display", "ENG", f"Meeting room {room}", {"room": room, "seats": 8})
    b.add("air_quality", "Design studio air quality", "ENG", "Design studio")
    b.add("coffee_machine", "Office coffee machine", "ENG", "Kitchen", {"cups_per_hour": 25})
    b.cooler_with_probe("smart_cooler", "Office kitchen fridge", "ENG", "Kitchen", 5, "food")
    b.add("thermostat", "Office zone thermostat", "ENG", "Corridor", {"zone": "Office"})
    for i in range(2):
        b.add("smoke_detector", f"Office smoke detector {i + 1}", "ENG", "Ceiling")
    b.add("door_access", "Office entrance", "ENG", "Reception", {"door": "Office entrance", "swipes_per_hour": 50})

    # production hall
    b.zone("HALL", "Production hall", "Production hall", 0, core, aps=3)
    for i in range(6):
        b.add("cnc_machine", f"CNC machining centre {i + 1}", "HALL", f"Cell {i // 2 + 1}",
              {"cycle_s": 120 + 40 * i, "max_rpm": 12000 if i < 4 else 18000, "spindle_kw": 18, "hostname": f"kf-cnc{i + 1:02d}"})
    b.add("laser_cutter", "Fiber laser cutter", "HALL", "Sheet metal", {"source_kw": 6})
    tasks = ["Machine tending CNC", "Machine tending CNC", "Welding seam W2", "Palletising"]
    for i in range(4):
        b.add("robot_arm", f"Robot cell {i + 1}", "HALL", f"Cell {i // 2 + 1}", {"task": tasks[i], "cycle_s": 18 + 4 * i})
    for i in range(4):
        b.add("plc", f"Line {i + 1} PLC", "HALL", f"Control cabinet {i + 1}", {"program": f"LINE{i + 1}_CTRL_v3.{i}", "io_points": 128 + 64 * i})
    for i in range(2):
        b.add("air_compressor", f"Air compressor {i + 1}", "HALL", "Compressor room", {"rated_kw": 37, "target_bar": 7.5})
    for i in range(3):
        b.add("label_printer", f"Production label printer {i + 1}", "HALL", f"Cell {i + 1}", {"labels_per_hour": 120})
    for i in range(4):
        b.add("temp_probe", f"Hall temperature sensor {i + 1}", "HALL", f"Cell {i + 1}", {"max_c": 32})
    for i in range(6):
        b.add("ip_camera", f"Production hall camera {i + 1}", "HALL", f"Cell {i % 3 + 1}")
    for i in range(4):
        b.add("smoke_detector", f"Hall smoke detector {i + 1}", "HALL", f"Cell {i + 1}")
    for i in range(6):
        b.add("smart_light", f"High-bay lights row {i + 1}", "HALL", f"Cell {i // 2 + 1}", {"fixtures": 10, "watts_per_fixture": 150})
    b.add("hvac_unit", "Production hall ventilation", "HALL", "Roof", {"fan_kw": 22, "min_fan": 25})
    for i in range(3):
        b.add("ev_charger", f"Forklift charger {i + 1}", "HALL", "Charging bay", {"max_kw": 11, "fleet": ["Forklift FL-01", "Forklift FL-02", "Forklift FL-03", "Reach truck RT-01"]})
    b.add("door_access", "Hall loading gate", "HALL", "Loading bay", {"door": "Loading gate", "swipes_per_hour": 20})
    for i in range(2):
        b.workstation("HALL", "Shift office", next(p), always_on=True, prefix="SHF")

    # prototype lab
    b.zone("LAB", "Prototype lab", "Office block", 0, core, aps=1)
    mats = ["PETG", "PLA", "ABS", "Nylon-CF", "TPU", "PETG"]
    for i in range(6):
        b.add("printer_3d", f"3D printer {i + 1}", "LAB", "Print farm", {"material": mats[i], "job_s": 1200 + 300 * i})
    b.cooler_with_probe("smart_cooler", "Adhesive & resin fridge", "LAB", "Materials store", 6, "adhesives, resins")
    for i in range(2):
        b.workstation("LAB", "Lab bench", next(p), prefix="LAB")
    b.add("air_quality", "Print farm air quality", "LAB", "Print farm", {"crowding": 1.3})
    b.add("smoke_detector", "Lab smoke detector", "LAB", "Print farm")
    b.add("door_access", "Prototype lab door", "LAB", "Lab", {"door": "Prototype lab", "swipes_per_hour": 10})
    # --- added for the security evaluation (appended so existing IDs/IPs stay the same)
    b.wire({b.ids("ups", "Server room UPS")[0]: ["rack:R1", "rack:R2", *b.core_ids, "zone:DC"],
            b.ids("ups", "Production line UPS")[0]: ["type:plc", "zone:HALL"]})
    b.redundancy(extra=[("ups", "Server room UPS 2", "DC", "Server room", {"capacity_va": 20000})])
    b.spec(b.ids("switch", "Core switch B")[0])["config"]["ups"] = b.ids("ups", "Server room UPS 2")[0]
    info = {
        "name": "Kestrel Forge Engineering",
        "legal_name": "Kestrel Forge Engineering S.A. (fictional)",
        "industry": "Engineering & precision manufacturing",
        "tagline": "Design office + CNC/robot production hall + 3D-printing prototype lab + HPC cluster",
        "description": "Fictional engineering company designing and machining custom mechanical parts.",
        "address": {"street": "ul. Wymyślona 7", "city": "Wrocław", "country": "Poland", "note": "fictional address"},
        "founded": 2004, "employees": len(b.people), "schedule": "shifts", "indoor_c": 19.0, "server_room_c": 22.0,
        "network": {"cidr": "10.20.0.0/16", "domain": "kestrelforge.lan", "wan_ip": "203.0.113.20"},
        "dashboard_port": 8002, "console_port": 2302, "chaos": 3, "telemetry_interval_s": 300, "outage_rate_h": 0.03,
    }
    return b, info


# ==================================================================== 3. hospital
def build_hospital():
    b = Builder("company3", "SA", 30, 303)
    b.make_people(160, ["Physician", "Nurse", "Nurse", "Paramedic", "Radiographer", "Lab technician", "Pharmacist",
                        "Porter", "Administration", "IT admin", "Security"])
    core = b.network_core("198.51.100.30", "Baltic Health Net (fictional ISP)", "sa", "Data centre", "Main building", -1)
    b.zone("DC", "Data centre", "Main building", -1, core, aps=0)
    srv = [("EHR application server 1", "sa-ehr-app01", "Electronic health record", ["ehr-web", "ehr-api", "hl7-listener"], 0.4, "web"),
           ("EHR application server 2", "sa-ehr-app02", "Electronic health record", ["ehr-web", "ehr-api", "hl7-listener"], 0.4, "web"),
           ("EHR database server", "sa-ehr-db01", "Database", ["postgresql", "replication", "pgbouncer"], 0.45, "web"),
           ("PACS image server", "sa-pacs01", "Radiology image archive", ["dicom-store", "dicom-router", "viewer-web"], 0.35, "web"),
           ("Laboratory information system", "sa-lis01", "Laboratory", ["lis-core", "analyzer-interface", "hl7-out"], 0.3, "web"),
           ("Integration engine", "sa-int01", "HL7 / FHIR integration", ["hl7-engine", "fhir-api", "mq"], 0.3, "web"),
           ("Domain controller", "sa-dc01", "Windows AD / DNS", ["adds", "dns", "ntp"], 0.12, "steady"),
           ("Backup server", "sa-bkp01", "Backup", ["backup-agent", "tape-library"], 0.15, "batch")]
    for i, (name, host, role, svcs, load, pat) in enumerate(srv):
        disks = {"/": 240, "/data": 12000} if "PACS" in name else None
        b.server(name, "DC", f"R{i // 4 + 1}", host, role, svcs, load, pat, disks)
    b.add("nas", "PACS long-term archive", "DC", "Rack R2", {"capacity_tb": 400})
    b.add("nas", "Backup NAS", "DC", "Rack R2", {"capacity_tb": 200})
    for r in ("R1", "R2"):
        for feed in "AB":
            b.add("pdu", f"Rack {r} PDU feed {feed}", "DC", f"Rack {r}", {"rack": r, "feeds": 2})
    for i in range(3):
        b.add("ups", f"UPS {i + 1}", "DC", "Electrical room", {"capacity_va": 40000})
    for i in range(2):
        b.add("generator", f"Emergency generator {i + 1}", "DC", "Generator house", {"rated_kw": 800, "tank_l": 8000})
    for i in range(2):
        b.add("crac_unit", f"Data centre cooling {i + 1}", "DC", "Data centre", {"setpoint_c": 20, "capacity_kw": 30})
    b.add("water_leak", "Data centre leak sensor", "DC", "Under raised floor")
    b.add("door_access", "Data centre door", "DC", "Data centre", {"door": "Data centre", "swipes_per_hour": 1})
    b.add("ip_camera", "Data centre camera", "DC", "Data centre")

    p = iter(b.people)

    def ward(key, name, floor, beds, monitors, pumps, vents=0, rooms=10, calls=10):
        b.zone(key, name, "Main building", floor, core, aps=2)
        b.add("nurse_call", f"{name} nurse call station", key, "Nurses' station", {"ward": name, "rooms": rooms, "calls_per_hour": calls})
        b.add("medical_gas", f"{name} medical gas alarm panel", key, "Corridor", {"zone": name})
        for i in range(beds):
            bed = f"{key}-{i + 1:02d}"
            b.add("smart_bed", f"{name} bed {bed}", key, f"Room {i // 2 + 1}", {"bed": bed})
            if i < monitors:
                b.add("patient_monitor", f"{name} monitor {bed}", key, f"Room {i // 2 + 1}", {"bed": bed})
            if i < vents:
                b.add("ventilator", f"{name} ventilator {bed}", key, f"Room {i // 2 + 1}", {"bed": bed})
        for i in range(pumps):
            b.add("infusion_pump", f"{name} infusion pump {i + 1}", key, f"Room {(i % beds) // 2 + 1}", {"bed": f"{key}-{i % beds + 1:02d}"})
        b.cooler_with_probe("smart_cooler", f"{name} medication fridge", key, "Medication room", 5, "medicines 2-8°C", alarm_delta=2)
        for i in range(3):
            b.workstation(key, "Nurses' station", next(p), always_on=True, prefix="CLN")
        b.add("printer", f"{name} printer", key, "Nurses' station", {"color": False, "jobs_per_hour": 12})
        for i in range(4):
            b.add("radiator", f"{name} radiator {i + 1}", key, f"Room {i + 1}", {"always_occupied": True, "comfort_c": 22.5})
        for i in range(3):
            b.add("smart_light", f"{name} corridor lights {i + 1}", key, "Corridor", {"night_light": True, "always_on": True})
        for i in range(3):
            b.add("smoke_detector", f"{name} smoke detector {i + 1}", key, f"Room {i + 1}")
        b.add("ip_camera", f"{name} corridor camera", key, "Corridor")
        b.add("door_access", f"{name} entrance", key, "Ward entrance", {"door": f"{name} entrance", "swipes_per_hour": 30})

    ward("ED", "Emergency department", 0, beds=8, monitors=8, pumps=8, rooms=8, calls=14)
    b.add("label_printer", "ED wristband printer", "ED", "Triage", {"media": "Patient wristband", "labels_per_hour": 10})
    b.add("ip_camera", "Ambulance bay camera", "ED", "Ambulance bay")
    b.add("door_access", "Ambulance bay doors", "ED", "Ambulance bay", {"door": "Ambulance bay", "swipes_per_hour": 15})
    ward("ICU", "Intensive care unit", 1, beds=8, monitors=8, pumps=16, vents=6, rooms=8, calls=8)
    ward("WA", "Ward A - Internal medicine", 2, beds=12, monitors=4, pumps=6, rooms=6, calls=12)
    ward("WB", "Ward B - Surgery", 3, beds=12, monitors=4, pumps=6, rooms=6, calls=12)

    # radiology
    b.zone("RAD", "Radiology", "Main building", 0, core, aps=1)
    for mod, room in [("CT", "CT room"), ("MRI", "MRI suite"), ("X-Ray", "X-ray room 1"), ("X-Ray", "X-ray room 2")]:
        b.add("imaging_scanner", f"{mod} scanner - {room}", "RAD", room, {"modality": mod})
    for i in range(3):
        b.workstation("RAD", "Reporting room", next(p), always_on=True, prefix="RAD")
    b.add("printer", "Radiology printer", "RAD", "Reception")
    b.add("hvac_unit", "Radiology air handling", "RAD", "Plant room", {"fan_kw": 7.5})
    b.add("door_access", "MRI zone IV door", "RAD", "MRI suite", {"door": "MRI controlled zone", "swipes_per_hour": 6})

    # laboratory & blood bank
    b.zone("LAB", "Laboratory", "Main building", 1, core, aps=1)
    for kind, tph in [("Clinical chemistry", 1200), ("Hematology", 600), ("Immunoassay", 300), ("Coagulation", 240)]:
        b.add("lab_analyzer", f"{kind} analyzer", "LAB", "Core lab", {"analyzer": kind, "tph": tph})
    b.cooler_with_probe("smart_cooler", "Reagent refrigerator 1", "LAB", "Core lab", 4, "reagents", 2)
    b.cooler_with_probe("smart_cooler", "Reagent refrigerator 2", "LAB", "Core lab", 4, "reagents", 2)
    b.cooler_with_probe("smart_cooler", "Blood bank refrigerator", "LAB", "Blood bank", 4, "red cell units", 2)
    b.cooler_with_probe("freezer", "Plasma freezer", "LAB", "Blood bank", -30, "fresh frozen plasma", 5)
    b.cooler_with_probe("freezer", "Ultra-low freezer (-80°C)", "LAB", "Biobank", -80, "samples", 8)
    for i in range(2):
        b.add("label_printer", f"Sample label printer {i + 1}", "LAB", "Sample reception", {"media": "Sample tube label", "labels_per_hour": 200})
    for i in range(2):
        b.workstation("LAB", "Core lab", next(p), always_on=True, prefix="LAB")

    # pharmacy & sterilisation
    b.zone("PHA", "Pharmacy & CSSD", "Main building", -1, core, aps=1)
    for i in range(3):
        b.cooler_with_probe("smart_cooler", f"Pharmacy fridge {i + 1}", "PHA", "Pharmacy store", 5, "vaccines, insulin, biologics", 2)
    b.cooler_with_probe("freezer", "Pharmacy freezer", "PHA", "Pharmacy store", -25, "frozen medicines", 5)
    b.add("label_printer", "Pharmacy label printer", "PHA", "Dispensary", {"media": "Medication label", "labels_per_hour": 40})
    for i in range(2):
        b.workstation("PHA", "Dispensary", next(p), always_on=True, prefix="PHA")
    for i in range(3):
        b.add("sterilizer", f"Steam sterilizer {i + 1}", "PHA", "CSSD")

    # administration & facilities
    b.zone("ADM", "Administration", "Admin wing", 1, core, aps=2)
    for i in range(8):
        b.workstation("ADM", "Offices", next(p))
    for i in range(4):
        b.workstation("ADM", "Offices", next(p), kind="laptop")
    for i in range(2):
        b.add("printer", f"Admin printer {i + 1}", "ADM", "Print room")
    for i in range(6):
        b.add("radiator", f"Admin radiator {i + 1}", "ADM", "Offices")
    b.add("coffee_machine", "Staff room coffee machine", "ADM", "Staff room", {"cups_per_hour": 30})
    b.add("vending_machine", "Main lobby vending machine", "ADM", "Main lobby", {"sales_per_hour": 20})
    b.add("vending_machine", "ED waiting room vending machine", "ED", "Waiting room", {"sales_per_hour": 15})
    for room in ("Board room", "Teaching room"):
        b.add("meeting_display", f"{room} display", "ADM", room, {"room": room, "seats": 14})
    b.add("hvac_unit", "Main building AHU 1", "ADM", "Plant room", {"fan_kw": 30, "min_fan": 35})
    b.add("hvac_unit", "Main building AHU 2", "ADM", "Plant room", {"fan_kw": 30, "min_fan": 35})
    for i in range(3):
        b.add("elevator", f"Bed elevator {i + 1}", "ADM", "Elevator core", {"floors": 5})
    b.add("ip_camera", "Main entrance camera", "ADM", "Main entrance")
    b.add("ip_camera", "Car park camera", "ADM", "Car park")
    b.add("door_access", "Main entrance", "ADM", "Main entrance", {"door": "Main entrance", "swipes_per_hour": 80})
    for i in range(2):
        b.add("water_leak", f"Plant room leak sensor {i + 1}", "ADM", "Plant room")
    # --- added for the security evaluation (appended so existing IDs/IPs stay the same)
    u1, u2, u3 = b.ids("ups")
    b.wire({u1: ["rack:R1"], u2: ["rack:R2", *b.core_ids, "zone:DC"],
            u3: ["zone:ED", "zone:ICU", "zone:WA", "zone:WB", "type:nurse_call", "type:medical_gas"]})
    b.redundancy(core_b_ups=u1)
    info = {
        "name": "St. Aurelia Regional Hospital",
        "legal_name": "St. Aurelia Regional Hospital (fictional public hospital)",
        "industry": "Healthcare - hospital",
        "tagline": "ED, ICU, two wards, radiology, lab, pharmacy - medical devices, cold chain and critical power",
        "description": "Fictional 40-bed hospital. All patients are fake IDs, all devices are simulated - NOT real medical equipment.",
        "address": {"street": "ul. Nieistniejąca 1", "city": "Gdańsk", "country": "Poland", "note": "fictional address"},
        "founded": 1974, "employees": len(b.people), "schedule": "24x7", "indoor_c": 22.0, "server_room_c": 22.0,
        "network": {"cidr": "10.30.0.0/16", "domain": "st-aurelia.lan", "wan_ip": "198.51.100.30"},
        "dashboard_port": 8003, "console_port": 2303, "chaos": 3, "telemetry_interval_s": 300, "outage_rate_h": 0.02,
    }
    return b, info


def main():
    import sys
    sys.path.insert(0, str(ROOT))
    for build in (build_office, build_engineering, build_hospital):
        b, info = build()
        n = b.write(info)
        print(f"  {b.cid}: {info['name']:<34} {n:>4} devices  -> {b.cid}/")


if __name__ == "__main__":
    main()
