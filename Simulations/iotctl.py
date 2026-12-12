"""Command-line client for the simulated devices (talks to the HTTP API).

    python iotctl.py companies
    python iotctl.py list company2 [--category Production] [--status critical]
    python iotctl.py get company3 SA-MON-001
    python iotctl.py cmd company1 BO-PRN-001 refill_paper
    python iotctl.py cmd company1 BO-RAD-003 set_target value=23
    python iotctl.py send company1 BO-PRN-001 '{"title": "hello", "document": "Printed from iotctl"}'
    python iotctl.py shell company2 KF-CNC-001            (interactive)
    python iotctl.py watch company3 SA-MON-001            (live stream)
    python iotctl.py events company3
    python iotctl.py fault company2 KF-ROB-001 [fault-name]
    python iotctl.py outage company3 120
Options: --url http://127.0.0.1:8000  (use 8001/8002/8003 for a single-company run.py)
"""
import argparse
import json
import sys
import urllib.error
import urllib.request


def call(base, path, body=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(base + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error")
        except ValueError:
            msg = str(e)
        sys.exit(f"Error {e.code}: {msg}")
    except urllib.error.URLError as e:
        sys.exit(f"Cannot reach {base} - is the simulation running? ({e.reason})")


def show(o):
    print(json.dumps(o, indent=2, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="FakeIoT device client", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("action", choices=["companies", "list", "get", "cmd", "send", "shell", "watch", "events", "fault", "outage"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--category")
    ap.add_argument("--status")
    a = ap.parse_args()
    base, args = a.url.rstrip("/"), a.args
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    if a.action == "companies":
        for c in call(base, "/api/companies"):
            print(f"{c['id']:<10} {c['name']:<34} {c['devices']:>4} devices  {c['by_status']}")
    elif a.action == "list":
        q = "&".join(f"{k}={v}" for k, v in (("category", a.category), ("status", a.status)) if v)
        for d in call(base, f"/api/{args[0]}/devices" + (f"?{q}" if q else "")):
            print(f"{d['id']:<14} {d['status']:<11} {d['type']:<16} {d['ip']:<13} {d['name']}")
    elif a.action == "get":
        d = call(base, f"/api/{args[0]}/devices/{args[1]}")
        print(f"{d['name']} [{d['status']}]  {d['manufacturer']} {d['model']}  {d['ip']}")
        for k, v in d["display"]:
            print(f"  {k:<14} {v}")
        for al in d["alerts"]:
            print(f"  ! {al['severity']:<8} {al['message']}")
        print("  actions:", ", ".join(d["commands"]))
    elif a.action == "cmd":
        params = dict(p.split("=", 1) for p in args[3:] if "=" in p)
        show(call(base, f"/api/{args[0]}/devices/{args[1]}/command", {"action": args[2], "params": params})["result"])
    elif a.action == "send":
        raw = " ".join(args[2:])
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        show(call(base, f"/api/{args[0]}/devices/{args[1]}/data", body))
    elif a.action == "shell":
        cid, did = args[0], args[1]
        print(f"Connected to {did}. Type 'exit' to leave.")
        while True:
            try:
                line = input(f"{did.lower()}> ")
            except (EOFError, KeyboardInterrupt):
                break
            if line.strip() in ("exit", "quit"):
                break
            print(call(base, f"/api/{cid}/devices/{did}/shell", {"line": line})["output"])
    elif a.action == "watch":
        with urllib.request.urlopen(f"{base}/api/{args[0]}/devices/{args[1]}/stream") as r:
            try:
                for raw in r:
                    line = raw.decode().strip()
                    if line.startswith("data:"):
                        d = json.loads(line[5:])
                        print(f"[{d['status']:<9}] " + " | ".join(f"{k}: {v}" for k, v in d["display"]))
            except KeyboardInterrupt:
                pass
    elif a.action == "events":
        for e in reversed(call(base, f"/api/{args[0]}/events?limit=40")):
            print(f"{e['time']} {e['severity']:<8} {e['device_id'] or 'SITE':<14} {e['message']}")
    elif a.action == "fault":
        show(call(base, f"/api/{args[0]}/devices/{args[1]}/fault", {"inject": args[2] if len(args) > 2 else None}))
    elif a.action == "outage":
        show(call(base, f"/api/{args[0]}/outage", {"seconds": float(args[1]) if len(args) > 1 else 90}))


if __name__ == "__main__":
    main()
