# FakeIoT – three fictional companies full of simulated devices

**Everything here is a simulation.** The companies, people, brands, models, serial numbers, MAC addresses (`02:xx…`) and IPs (`10.x`) are invented. No real hardware is involved, and every server binds to `127.0.0.1` only.

| Folder | Company | Kind | Devices | Own run | Dashboard |
|---|---|---|---|---|---|
| `company1/` | **Brightwell & Orme Consulting** (Kraków) | Normal office company | 164 | `python company1/run.py` | http://127.0.0.1:8001 |
| `company2/` | **Kestrel Forge Engineering** (Wrocław) | Engineering & manufacturing | 147 | `python company2/run.py` | http://127.0.0.1:8002 |
| `company3/` | **St. Aurelia Regional Hospital** (Gdańsk) | Hospital | 324 | `python company3/run.py` | http://127.0.0.1:8003 |

## Quick start (Python 3.10+, standard library only)

```powershell
python run_all.py
```
Open **http://127.0.0.1:8000/** for all three companies. Device console: `python console.py` (TCP port 2300).

## What's in each company folder

```
companyN/
  company.json        profile: name, address, network, schedule, people (fake), zones
  devices/*.json      one file per device: type, brand, model, serial, firmware, MAC, IP, VLAN, location, uplink, config
  inventory.csv       the whole asset list (open in Excel)
  network/topology.json  VLANs + device tree (router → firewall → core → zone switches/APs/IoT gateways → devices)
  run.py              run only this company
  logs/               (runtime) events.log + telemetry-YYYY-MM-DD.jsonl
  state/snapshot.json (runtime) full live state, saved every 15 s, restored on restart
  output/<device>/    (runtime) things devices "produce": printed documents, labels, uploaded G-code
```

### Device types (51)
- **IT:** workstations, laptops, servers (services, RAID, disks), NAS, routers, firewalls, switches, Wi-Fi APs, IoT gateways, printers, label printers, UPS, PDUs, diesel generators
- **Building:** smart coolers/fridges, freezers (down to −80 °C), temperature probes, radiators (smart TRVs), thermostats, air handling units, server-room cooling (CRAC), air-quality sensors, smart lights, smart plugs, coffee machines, vending machines, meeting-room displays, elevators, cameras, door access readers, smoke, motion and water-leak sensors
- **Engineering:** CNC machining centres, 3D printers, PLCs, robot cells, air compressors, fiber laser cutter, EV/forklift chargers
- **Hospital:** patient monitors, infusion pumps, ventilators, CT/MRI/X-ray scanners, lab analyzers, nurse-call stations, smart beds, medical-gas alarm panels, sterilizers. Patients are random IDs only.

### How the simulation behaves
- Every device updates once a second with simple physics: cooler temperatures, room heating, toner and paper use, CPU and disk usage, battery drain, infusion volumes, vital signs, compressor pressure, CNC cycles…
- It follows the real clock. Office PCs wake up when their (fake) user arrives in the morning, the factory runs two shifts, and the hospital is busy 24/7.
- Devices fail at random: paper jams, crashed services, degraded RAID, door left ajar, desaturation alarms, tool breakage, WAN outages… The **chaos** level (0–20) sets how often. Some faults clear by themselves, some need a command, some need the dashboard's 🔧 *Fix* button (a technician visit).
- Failures spread. If a switch or IoT gateway goes down, everything behind it becomes *unreachable*. In a power outage the UPS units switch to battery, and the generator starts after about 8 s and takes over.
- Devices affect each other: CRAC units set server inlet temperature, PDUs add up the power of the servers in their rack, independent probes follow their fridge, and PLC line pressure comes from the air compressors.

## Interacting with devices (send and receive data)

Every device can be read, commanded, sent data, and logged into through a shell.

**Dashboard.** Click any device to open these tabs:
- *Overview*: live readings and alerts, with a Fix button and an Inject-fault option
- *Actions*: buttons for the device's commands
- *Send / receive data*: send a payload, see the inbox, watch the live stream
- *Terminal*: the device shell
- *Raw state*: the full state as JSON

**CLI (`iotctl.py`)**
```powershell
python iotctl.py list company2 --category Production
python iotctl.py get company3 SA-MON-009
python iotctl.py cmd company1 BO-RAD-003 set_target value=23
python iotctl.py send company1 BO-PRN-001 '{"title":"Hello","document":"Printed by a fake printer"}'
python iotctl.py send company2 KF-CNC-001 '{"program":"O7777 TEST","gcode":"G21\nM30"}'
python iotctl.py send company3 SA-PUMP-003 '{"drug":"Glucose 5%","rate_ml_h":80,"vtbi_ml":500,"start":true}'
python iotctl.py shell company2 KF-SRV-001
python iotctl.py watch company3 SA-MON-009
python iotctl.py events company3
python iotctl.py outage company3 120
```
(With a single-company `run.py`, add `--url http://127.0.0.1:8001` / `8002` / `8003`.)

**TCP console**, like logging into real gear:
```
python console.py
fakeiot$ company company3
company3$ devices freezer
company3$ connect SA-FRZ-001        (or an IP address)
sa-frz-001> status | show | show temp_c | set setpoint_c -35 | commands | defrost | send {"note":"hi"} | inbox | log | exit
```
Some types have extra commands: servers have `df`, `top` and `systemctl status|restart <svc>`; network gear has `show interfaces`, `show ip route`, `show arp` and `show running-config`; printers have `lpstat` and `lp <text>`.

**HTTP API** (`cid` = company1/2/3)
```
GET  /api/companies
GET  /api/<cid>                                profile + summary
GET  /api/<cid>/devices?category=&status=&type=&q=
GET  /api/<cid>/devices/<id>                   full state, commands, faults, inbox
GET  /api/<cid>/devices/<id>/stream            Server-Sent Events, live data every second
GET  /api/<cid>/events   |  /api/<cid>/events/stream
POST /api/<cid>/devices/<id>/command           {"action":"refill_paper","params":{}}
POST /api/<cid>/devices/<id>/data              any JSON or text payload
POST /api/<cid>/devices/<id>/shell             {"line":"show temp_c"}
POST /api/<cid>/devices/<id>/fault             {"inject":"paper_jam"} | {"inject":null} | {"clear":"all"}
POST /api/<cid>/chaos                          {"level":5}
POST /api/<cid>/outage                         {"seconds":90}
```

What sending data does depends on the device: printers and label printers print it (a file appears in `output/`), meeting displays show the message, smart lights take `on`/`brightness_pct`/`color_temp_k`, infusion pumps accept an order, patient monitors accept `admit`/`discharge`, nurse-call stations create a call, and CNC machines and 3D printers load and start the uploaded G-code. Every other device stores the payload in its inbox.

## Changing things
- Edit a device file in `companyN/devices/` (name, config, location) and restart.
- Set `chaos`, `telemetry_interval_s` and `outage_rate_h` per company in `company.json`, or use `python run_all.py --chaos 0` for a calm run.
- `python generate.py` rebuilds all three companies from scratch. It overwrites `company.json`, `devices/`, `network/` and `inventory.csv`, and keeps `logs/`, `state/` and `output/`.
- Device behaviour lives in `fakeiot/devices/` (`it.py`, `building.py`, `industrial.py`, `medical.py`). To add a type, subclass `Device` and add it to `BRANDS`/`ABBR` in `generate.py`.
