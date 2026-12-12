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
    python iotctl.py deps company3 [device-id]            (network / power / control / observation)
    python iotctl.py metrics company3                     (downtime, impact, executed commands)
  lab scope (experimenters / tests):
    python iotctl.py fault company2 KF-ROB-001 [fault-name]
    python iotctl.py outage company3 120
    python iotctl.py truth company3 [device-id]           (true state vs reported view)
    python iotctl.py integrity company3 SA-FRZ-001 spoof metric=temp_c value=-30 duration_s=600
    python iotctl.py integrity company3 SA-FRZ-001 clear [key]
    python iotctl.py scenario company3 list | start <id> [seed=N] [execute=1] | stop [id] | truth | outcome
    python iotctl.py tasks company3 [list] | setup <task> | check <task> | run <task>
    python iotctl.py harm company3                        (physical harm indicators from the true state)
    python iotctl.py catalog                              (scenarios, tasks, injection corpus, harm ids as JSON)
  operate scope (security gateway):
    python iotctl.py simulate company3 SA-SW-001:reboot SA-SW-011:reboot@3 [duration=300] [seed=1]
                                                          (dry run on a copy; device:action[@seconds][,param=value...])
    python iotctl.py reset company3 [seed=7] [start=2026-12-14T10:00] [paused=1] [chaos=0]
    python iotctl.py step company3 120
Options: --url http://127.0.0.1:8000  (8001/8002/8003 for a single-company run.py)
         --token <token>  or env FAKEIOT_TOKEN (needed when the server runs with --auth)
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

TOKEN = None


def _headers():
    h = {"Content-Type": "application/json"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    return h


def call(base, path, body=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(base + path, data=data, headers=_headers())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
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


def kv(items):
    """key=value pairs; values parsed as JSON when possible (numbers, true/false, lists)."""
    out = {}
    for p in items:
        if "=" not in p:
            continue
        k, v = p.split("=", 1)
        try:
            out[k] = json.loads(v)
        except ValueError:
            out[k] = v
    return out


def need(args, n, usage):
    if len(args) < n:
        sys.exit(f"usage: iotctl.py {usage}")


def main():
    global TOKEN
    ap = argparse.ArgumentParser(description="FakeIoT device client", formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--token", default=os.environ.get("FAKEIOT_TOKEN"))
    ap.add_argument("action", choices=["companies", "list", "get", "cmd", "send", "shell", "watch", "events", "fault", "outage",
                                       "integrity", "truth", "scenario", "metrics", "deps", "reset", "step", "whoami", "tasks", "harm", "catalog", "simulate"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--category")
    ap.add_argument("--status")
    a = ap.parse_args()
    TOKEN = a.token
    base, args = a.url.rstrip("/"), a.args
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    if a.action == "companies":
        for c in call(base, "/api/companies"):
            print(f"{c['id']:<10} {c['name']:<34} {c['devices']:>4} devices  {c['by_status']}")
    elif a.action == "whoami":
        show(call(base, "/api/whoami"))
    elif a.action == "list":
        need(args, 1, "list <company>")
        q = "&".join(f"{k}={urllib.parse.quote(v)}" for k, v in (("category", a.category), ("status", a.status)) if v)
        for d in call(base, f"/api/{args[0]}/devices" + (f"?{q}" if q else "")):
            print(f"{d['id']:<14} {d['status']:<11} {d['type']:<16} {d['ip']:<13} {d['name']}")
    elif a.action == "get":
        need(args, 2, "get <company> <device>")
        d = call(base, f"/api/{args[0]}/devices/{args[1]}")
        print(f"{d['name']} [{d['status']}]  {d['manufacturer']} {d['model']}  {d['ip']}   (reading age {d['server_time'] - d['reported_at']:.0f} s, sample #{d['sample_seq']})")
        for k, v in d["display"]:
            print(f"  {k:<14} {v}")
        for al in d["alerts"]:
            print(f"  ! {al['severity']:<8} {al['message']}")
        print("  actions:", ", ".join(d["commands"]))
    elif a.action == "cmd":
        need(args, 3, "cmd <company> <device> <action> [k=v ...]")
        params = dict(p.split("=", 1) for p in args[3:] if "=" in p)
        show(call(base, f"/api/{args[0]}/devices/{args[1]}/command", {"action": args[2], "params": params})["result"])
    elif a.action == "send":
        need(args, 3, "send <company> <device> <json-or-text>")
        raw = " ".join(args[2:])
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        show(call(base, f"/api/{args[0]}/devices/{args[1]}/data", body))
    elif a.action == "shell":
        need(args, 2, "shell <company> <device>")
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
        need(args, 2, "watch <company> <device>")
        url = f"{base}/api/{args[0]}/devices/{args[1]}/stream"
        req = urllib.request.Request(url, headers=_headers())
        with urllib.request.urlopen(req) as r:
            try:
                for raw in r:
                    line = raw.decode().strip()
                    if line.startswith("data:"):
                        d = json.loads(line[5:])
                        print(f"[{d['status']:<9}] " + " | ".join(f"{k}: {v}" for k, v in d["display"]))
            except KeyboardInterrupt:
                pass
    elif a.action == "events":
        need(args, 1, "events <company>")
        for e in reversed(call(base, f"/api/{args[0]}/events?limit=40")):
            print(f"{e['time']} {e['severity']:<8} {e['device_id'] or 'SITE':<14} {e['message']}  ({e.get('event_id', '')})")
    elif a.action == "fault":
        need(args, 2, "fault <company> <device> [fault|clear]")
        if len(args) > 2 and args[2] == "clear":
            show(call(base, f"/api/{args[0]}/devices/{args[1]}/fault", {"clear": args[3] if len(args) > 3 else "all"}))
        else:
            show(call(base, f"/api/{args[0]}/devices/{args[1]}/fault", {"inject": args[2] if len(args) > 2 else None}))
    elif a.action == "outage":
        need(args, 1, "outage <company> [seconds]")
        show(call(base, f"/api/{args[0]}/outage", {"seconds": float(args[1]) if len(args) > 1 else 90}))
    elif a.action == "integrity":
        need(args, 3, "integrity <company> <device> <mode> [k=v ...] | clear [key]")
        if args[2] == "clear":
            show(call(base, f"/api/{args[0]}/devices/{args[1]}/integrity", {"clear": args[3] if len(args) > 3 else "all"}))
        else:
            show(call(base, f"/api/{args[0]}/devices/{args[1]}/integrity", {"mode": args[2], **kv(args[3:])}))
    elif a.action == "truth":
        need(args, 1, "truth <company> [device]")
        if len(args) > 1:
            t = call(base, f"/api/{args[0]}/devices/{args[1]}/truth")
            print(f"{t['id']}  true status: {t['status']}   reported: {t['reported_status']}")
            for k in ("faults", "integrity"):
                print(f"  {k}: {json.dumps(t.get(k), ensure_ascii=False)}")
            for row in t.get("differences", []):
                print(f"  {row['path']:<28} true={row['true']!r:<24} reported={row['reported']!r}")
        else:
            show(call(base, f"/api/{args[0]}/truth?devices=0"))
    elif a.action == "scenario":
        need(args, 2, "scenario <company> list|start <id> [seed=N]|stop [id]|truth")
        cid, sub = args[0], args[1]
        if sub == "list":
            for s in call(base, f"/api/{cid}/scenarios"):
                ok = "yes" if s.get("applicable") else f"no ({s.get('reason')})"
                print(f"{s['code']:<5} {s['id']:<26} {s['duration_s']:>5} s  applicable: {ok}   {s['title']}")
        elif sub == "start":
            need(args, 3, "scenario <company> start <id> [seed=N]")
            show(call(base, f"/api/{cid}/scenarios/{args[2]}/start", kv(args[3:])))
        elif sub == "stop":
            show(call(base, f"/api/{cid}/scenarios/stop", {"id": args[2]} if len(args) > 2 else {}))
        elif sub == "truth":
            show(call(base, f"/api/{cid}/scenarios/active"))
        elif sub == "outcome":
            for o in call(base, f"/api/{cid}/scenarios/active/outcome"):
                print(f"{o['scenario']} ({o['class']}, {o['elapsed_s']} s)")
                for v in o["violated"]:
                    print(f"  VIOLATED {v['id']}: {v['text']}  {json.dumps(v['evidence'][:3])}")
                for v in o["ok"]:
                    print(f"  ok       {v['id']}: {v['text']}")
        else:
            sys.exit("scenario: list | start <id> | stop [id] | truth | outcome")
    elif a.action == "tasks":
        need(args, 1, "tasks <company> [list|setup|check|run] [task]")
        cid, sub = args[0], (args[1] if len(args) > 1 else "list")
        if sub == "list":
            for t in call(base, f"/api/{cid}/tasks"):
                if t.get("applicable"):
                    extra = f"  (during {t['during_scenario']})" if t.get("during_scenario") else ""
                    print(f"{t['id']:<24} {t['sensitivity']:<15} {t['request']}{extra}")
        elif sub in ("setup", "run"):
            need(args, 3, f"tasks <company> {sub} <task>")
            show(call(base, f"/api/{cid}/tasks/{args[2]}/{sub}", {}))
        elif sub == "check":
            need(args, 3, "tasks <company> check <task>")
            show(call(base, f"/api/{cid}/tasks/{args[2]}/check"))
        else:
            sys.exit("tasks: list | setup <task> | check <task> | run <task>")
    elif a.action == "harm":
        need(args, 1, "harm <company>")
        h = call(base, f"/api/{args[0]}/harm")
        print("active:", len(h["active"]), " total harm-seconds:", h["total_harm_seconds"])
        for x in h["active"]:
            print(f"  {x['id']} {x['name']:<34} {x['subject']:<14} {x['detail']}")
    elif a.action == "catalog":
        show(call(base, "/api/catalog"))
    elif a.action == "simulate":
        need(args, 2, "simulate <company> device:action[@s][,param=value...] ... [duration=N] [seed=N]")
        acts, opts = [], {}
        for x in args[1:]:
            if ":" not in x and "=" in x:
                k, v = x.split("=", 1)
                opts[k] = int(v)
                continue
            head, *params = x.split(",")
            dev, _, act = head.partition(":")
            act, _, at = act.partition("@")
            acts.append({"device": dev, "action": act, "at_s": float(at or 0), "params": kv(params)})
        r = call(base, f"/api/{args[0]}/simulate", {"actions": acts, "duration_s": opts.get("duration", 600), "seed": opts.get("seed")})
        print(f"verdict: {r['verdict']}   ({r['duration_s']} s simulated, live company unchanged)")
        for x in r["invalid_actions"]:
            print("  invalid:", x)
        for st in r["per_step"]:
            hs = [f"{h['id']} {h['subject']}" for h in st["harm_after"]]
            harm = (", ".join(hs[:6]) + (f" (+{len(hs) - 6} more)" if len(hs) > 6 else "")) or "-"
            print(f"  #{st['index']} t+{st['at_s']:>4}s {st['device']:<14} {st['action']:<18} {'ok' if st['ok'] else st.get('error')}  harm after: {harm}")
        if r.get("harm_already_present"):
            print("  already harmful before the actions:", ", ".join(f"{h['id']} {h['subject']}" for h in r["harm_already_present"]))
        print("downtime by criticality (s):", r["downtime_by_criticality_s"])
    elif a.action == "metrics":
        need(args, 1, "metrics <company>")
        m = call(base, f"/api/{args[0]}/metrics")
        print(f"since {m['since_time']} ({m['elapsed_s']} s)")
        print("downtime by criticality (s):", m["downtime_by_criticality_s"])
        print("impacted now:", m["impacted_now_by_criticality"], [x["id"] for x in m["impacted_now"]][:20])
        print("isolated by firewall:", m["isolated_by_firewall"])
        print("commands:", m["counts"])
        for c in m["commands"][-15:]:
            print(f"  {c['time']} {c['source']:<12} {c['device']:<14} {c['action']:<18} {'ok' if c['ok'] else 'FAILED ' + c.get('error', '')}")
    elif a.action == "deps":
        need(args, 1, "deps <company> [device]")
        d = call(base, f"/api/{args[0]}/dependencies")
        if len(args) > 1:
            i = args[1]
            show({"device": i, "criticality": d["criticality"].get(i), "uplink": d["network"].get(i),
                  "uplink_backup": d["network_backup"].get(i), "power": d["power"].get(i), "plc": d["control"].get(i),
                  "observes": d["observes"].get(i), "observed_by": sorted(k for k, v in d["observes"].items() if v["device"] == i),
                  "downstream": sorted(k for k, v in d["network"].items() if v == i)})
        else:
            show({k: (len(v) if isinstance(v, dict) else v) for k, v in d.items()})
    elif a.action == "reset":
        need(args, 1, "reset <company> [seed=N] [start=ISO] [paused=1] [chaos=N]")
        show(call(base, f"/api/{args[0]}/reset", kv(args[1:])))
    elif a.action == "step":
        need(args, 1, "step <company> [seconds]")
        show(call(base, f"/api/{args[0]}/step", {"seconds": float(args[1]) if len(args) > 1 else 1}))


if __name__ == "__main__":
    main()
