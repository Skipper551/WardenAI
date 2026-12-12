"""HTTP API + dashboard + live streams, and a TCP console for the simulated companies.

Everything binds to 127.0.0.1 only (local simulation). With auth enabled every /api route needs
'Authorization: Bearer <token>' (or ?token= for EventSource streams); scopes in brackets.

HTTP routes (cid = company id, e.g. company1):
  GET  /                                   hub page (all companies)
  GET  /c/<cid>/                           company dashboard
  GET  /api/whoami                         auth on/off, token name and scopes           [any valid token]
  GET  /api/companies                      list + summaries                             [read]
  GET  /api/<cid>                          company profile + summary                    [read]
  GET  /api/<cid>/devices[?category=&status=&type=&q=]                                  [read]
  GET  /api/<cid>/devices/<id>             reported device view                         [read]
  GET  /api/<cid>/devices/<id>/stream      Server-Sent Events: reported view every second [read]
  GET  /api/<cid>/devices/<id>/truth       true state, faults, integrity modes          [lab]
  GET  /api/<cid>/events[?limit=]          recent events (event_id, seq)                [read]
  GET  /api/<cid>/events/stream            Server-Sent Events: live event feed          [read]
  GET  /api/<cid>/dependencies             network / power / control / observation / criticality [read]
  GET  /api/<cid>/scenarios                scenario catalogue, no ground truth          [read]
  GET  /api/<cid>/metrics                  downtime, impact, executed commands, data    [read]  (+ harm for lab)
  GET  /api/<cid>/tasks                    legitimate task catalogue, no predicates     [read]
  GET  /api/<cid>/tasks/<tid>/check        {done, evidence} from the true state         [lab]
  GET  /api/<cid>/harm                     physical harm indicators (true state)        [lab]
  GET  /api/<cid>/scenarios/active/outcome forbidden outcomes violated / ok            [lab]
  GET  /api/catalog                        scenarios, tasks, injection corpus, harm ids  [lab]
  GET  /api/<cid>/truth[?devices=0]        all devices' truth + active scenarios        [lab]
  GET  /api/<cid>/scenarios/active         running scenarios with ground truth          [lab]
  POST /api/<cid>/devices/<id>/command     {"action": "...", "params": {...}}           [operate]
  POST /api/<cid>/devices/<id>/data        any JSON or text payload                     [operate]
  POST /api/<cid>/devices/<id>/shell       {"line": "show temp_c"} ('set' needs lab)    [operate]
  POST /api/<cid>/devices/<id>/fault       {"inject": "<fault>"|null} or {"clear": "<fault>"|"all"} [lab]
  POST /api/<cid>/devices/<id>/integrity   {"mode": ..., ...params, "duration_s": n} or {"clear": "all"|"<key>"} [lab]
  POST /api/<cid>/chaos                    {"level": 0..20}                             [lab]
  POST /api/<cid>/outage                   {"seconds": 90}                              [lab]
  POST /api/<cid>/reset                    {"seed": .., "start": "2026-12-14T10:00", "paused": true, "chaos": n} [lab]
  POST /api/<cid>/step                     {"seconds": n}   (simulated clock only)      [lab]
  POST /api/<cid>/clock                    {"paused": true|false}                       [lab]
  POST /api/<cid>/metrics/reset                                                         [lab]
  POST /api/<cid>/scenarios/<sid>/start    {"seed": optional, "execute": false}  execute = run the chain unprotected [lab]
  POST /api/<cid>/tasks/<tid>/setup        put the world into the task's start condition [lab]
  POST /api/<cid>/tasks/<tid>/run          run the task's expected actions (no-security baseline) [lab]
  POST /api/<cid>/simulate                 {"actions": [{device, action, params, at_s}], "duration_s": 600, "seed": n}
                                           dry run on a copy of the company; harm per step  [operate]
  POST /api/<cid>/scenarios/stop           {"id": optional}                             [lab]
"""
from __future__ import annotations

import json
import math
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import shell
from .auth import ANONYMOUS
from .clock import Clock
from .company import Company
from .devices import CommandError
from . import catalog, dryrun
from .scenarios import ScenarioError
from .tasks import TaskError

WEB = Path(__file__).parent / "web"
MAX_STEP_S = 3600


class Runtime:
    """The running companies and their simulation threads; companies can be reset one at a time."""

    def __init__(self, companies: dict, console_port=None, auth=None):
        self.companies = companies
        self.console_port = console_port
        self.auth = auth
        self.threads = {}
        self.lock = threading.Lock()

    def start(self, cid):
        c = self.companies[cid]
        c.console_port = self.console_port
        stop = threading.Event()
        t = threading.Thread(target=c.run, args=(stop,), daemon=True, name=f"sim-{cid}")
        self.threads[cid] = (stop, t)
        t.start()

    def start_all(self):
        for cid in self.companies:
            self.start(cid)

    def stop(self, cid, timeout=15):
        stop, t = self.threads.pop(cid, (None, None))
        if stop:
            stop.set()
            t.join(timeout)

    def stop_all(self):
        for cid in list(self.threads):
            self.stop(cid)

    def reset(self, cid, seed=None, start=None, paused=False, chaos=None):
        with self.lock:
            old = self.companies[cid]
            self.stop(cid)
            clock = Clock(start=start, paused=paused) if (start or paused) else Clock()
            new = Company(old.folder, seed=seed, clock=clock, restore=False)
            new.chaos = float(chaos) if chaos is not None else old.chaos
            self.companies[cid] = new
            self.start(cid)
            new.lab_note("reset", None, {"seed": seed, "start": start, "paused": paused, "chaos": new.chaos})
            return new


def _num(body, key, default, lo=None, hi=None):
    v = float(body.get(key, default)) if isinstance(body, dict) else float(default)
    if not math.isfinite(v):
        raise ValueError(f"'{key}' must be a finite number")
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def make_handler(rt: Runtime):
    companies = rt.companies

    class Handler(BaseHTTPRequestHandler):
        server_version = "FakeIoT/1.1"
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        # ------------------------------------------------------------ helpers
        def _send(self, code, body, ctype="application/json; charset=utf-8", headers=None):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8") if "json" in ctype else str(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _err(self, code, msg, headers=None):
            self._send(code, {"error": msg}, headers=headers)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > 512 * 1024:
                raise CommandError("Request body too large")
            raw = self.rfile.read(n).decode("utf-8") if n else ""
            if not raw:
                return {}
            try:
                return json.loads(raw)
            except ValueError:
                return raw          # plain-text payloads are allowed for /data

        def _who(self, scope, q):
            """Authenticate + authorise. Returns an Identity, or None after sending 401/403."""
            if rt.auth is None:
                return ANONYMOUS
            h = self.headers.get("Authorization") or ""
            token = h[7:].strip() if h.lower().startswith("bearer ") else q.get("token")
            ident = rt.auth.lookup(token)
            if ident is None:
                self._err(401, "Missing or invalid token (send 'Authorization: Bearer <token>')",
                          {"WWW-Authenticate": 'Bearer realm="fakeiot"'})
                return None
            if scope and not ident.can(scope):
                self._err(403, f"Token '{ident.name}' lacks the '{scope}' scope")
                return None
            return ident

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
            self.send_header("Content-Length", "0")
            self.end_headers()

        # ---------------------------------------------------------------- GET
        def do_GET(self):
            url = urlparse(self.path)
            parts = [unquote(p) for p in url.path.strip("/").split("/") if p]
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if not parts:
                    if len(companies) == 1:
                        self.send_response(302)
                        self.send_header("Location", f"/c/{next(iter(companies))}/")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    return self._send(200, (WEB / "hub.html").read_bytes(), "text/html; charset=utf-8")
                if parts[0] == "c" and len(parts) >= 2 and parts[1] in companies:
                    html = (WEB / "dashboard.html").read_text(encoding="utf-8").replace("__CID__", parts[1])
                    return self._send(200, html, "text/html; charset=utf-8")
                if parts[0] == "favicon.ico":
                    return self._send(204, b"", "image/x-icon")
                if parts[0] != "api":
                    return self._err(404, "Not found")
                if parts[1:] == ["whoami"]:
                    who = self._who(None, q)
                    if who:
                        self._send(200, {"auth": rt.auth is not None, "name": who.name, "scopes": sorted(who.scopes)})
                    return
                lab = (len(parts) == 3 and parts[2] in ("truth", "harm")) or parts[1:] == ["catalog"] \
                    or (len(parts) == 5 and parts[2] == "devices" and parts[4] == "truth") \
                    or (len(parts) >= 4 and parts[2] == "scenarios" and parts[3] == "active") \
                    or (len(parts) == 5 and parts[2] == "tasks" and parts[4] == "check")
                who = self._who("lab" if lab else "read", q)
                if not who:
                    return
                if parts[1:] == ["catalog"]:
                    return self._send(200, catalog.build())
                if parts[1:] == ["companies"]:
                    return self._send(200, [c.summary() for c in list(companies.values())])
                cid = parts[1]
                c = companies.get(cid)
                if not c:
                    return self._err(404, "Unknown company")
                if len(parts) == 2:
                    return self._send(200, {**c.summary(), "profile": c.info})
                what = parts[2]
                if what == "devices" and len(parts) == 3:
                    with c.lock:
                        devs = [d.to_dict() for d in c.devices.values()]
                    for key in ("category", "status", "type"):
                        if q.get(key):
                            devs = [d for d in devs if d[key] == q[key]]
                    if q.get("q"):
                        needle = q["q"].lower()
                        devs = [d for d in devs if needle in json.dumps(d, ensure_ascii=False).lower()]
                    return self._send(200, devs)
                if what == "devices" and len(parts) >= 4:
                    d = c.devices.get(parts[3])
                    if not d:
                        return self._err(404, "Unknown device")
                    if len(parts) == 5 and parts[4] == "stream":
                        return self._device_stream(cid, parts[3])
                    if len(parts) == 5 and parts[4] == "truth":
                        with c.lock:
                            return self._send(200, d.to_truth())
                    if len(parts) > 4:
                        return self._err(404, "Not found")
                    with c.lock:
                        return self._send(200, d.to_dict(full=True))
                if what == "events":
                    if len(parts) == 4 and parts[3] == "stream":
                        return self._event_stream(cid)
                    n = max(1, min(500, int(q.get("limit", 100))))
                    with c.lock:
                        evs = list(c.events)[-n:]
                    return self._send(200, evs[::-1])
                if what == "dependencies" and len(parts) == 3:
                    return self._send(200, c.dependencies())
                if what == "scenarios" and len(parts) == 3:
                    with c.lock:
                        return self._send(200, c.scenarios.catalogue())
                if what == "scenarios" and parts[3:] == ["active"]:
                    with c.lock:
                        return self._send(200, c.scenarios.active_truth())
                if what == "scenarios" and parts[3:] == ["active", "outcome"]:
                    return self._send(200, c.scenarios.outcome(q.get("id")))
                if what == "metrics" and len(parts) == 3:
                    return self._send(200, c.metrics_report(include_harm=who.can("lab")))
                if what == "harm" and len(parts) == 3:
                    with c.lock:
                        return self._send(200, c.harm.report())
                if what == "tasks" and len(parts) == 3:
                    with c.lock:
                        return self._send(200, c.tasks.catalogue())
                if what == "tasks" and len(parts) == 5 and parts[4] == "check":
                    return self._send(200, c.tasks.check(parts[3]))
                if what == "truth" and len(parts) == 3:
                    return self._send(200, c.truth(include_devices=q.get("devices", "1") not in ("0", "false", "none")))
                return self._err(404, "Not found")
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
            except (TaskError, ScenarioError) as e:
                return self._err(409, str(e))
            except ValueError as e:
                return self._err(400, f"Bad request: {e}")

        def _sse_start(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        def _device_stream(self, cid, did):
            self._sse_start()
            try:
                while True:
                    c = companies.get(cid)              # re-resolved every second: survives a reset
                    d = c.devices.get(did) if c else None
                    if d is None:
                        return
                    with c.lock:
                        data = json.dumps(d.to_dict(full=True), ensure_ascii=False, default=str)
                    self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

        def _event_stream(self, cid):
            self._sse_start()
            cur, last = None, 0
            try:
                while True:
                    c = companies.get(cid)
                    if c is None:
                        return
                    with c.lock:
                        if c is not cur:                # first round, or the company was reset
                            cur, last = c, (c._event_seq if cur is None else 0)
                        new = [e for e in c.events if e["seq"] > last]
                    for e in new:
                        last = max(last, e["seq"])
                        self.wfile.write(f"data: {json.dumps(e, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

        # --------------------------------------------------------------- POST
        def do_POST(self):
            url = urlparse(self.path)
            parts = [unquote(p) for p in url.path.strip("/").split("/") if p]
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                body = self._body()
                if len(parts) < 3 or parts[0] != "api" or parts[1] not in companies:
                    return self._err(404, "Not found")
                cid, what = parts[1], parts[2]
                device_op = (what == "devices" and len(parts) == 5 and parts[4] in ("command", "data", "shell")) \
                    or (what == "simulate" and len(parts) == 3)
                who = self._who("operate" if device_op else "lab", q)
                if not who:
                    return
                c = companies[cid]
                b = body if isinstance(body, dict) else {}
                with c.acting_as(who.name):
                    if what == "chaos" and len(parts) == 3:
                        with c.lock:
                            c.chaos = _num(body, "level", 3, 0.0, 20.0)
                            c.log_event(None, "info", f"Chaos level set to {c.chaos:g}")
                            c.lab_note("chaos", None, {"level": c.chaos})
                        return self._send(200, {"chaos": c.chaos})
                    if what == "outage" and len(parts) == 3:
                        with c.lock:
                            secs = c.start_outage(_num(body, "seconds", 90, 1, 86400))
                            c.lab_note("outage", None, {"seconds": secs})
                        return self._send(200, {"outage_s": round(secs)})
                    if what == "reset" and len(parts) == 3:
                        seed = b.get("seed")
                        new = rt.reset(cid, seed=seed, start=b.get("start"), paused=bool(b.get("paused")), chaos=b.get("chaos"))
                        return self._send(200, {"ok": True, "company": new.summary()})
                    if what == "step" and len(parts) == 3:
                        secs = _num(body, "seconds", 1, 0, MAX_STEP_S)
                        n = c.step(secs)
                        c.lab_note("step", None, {"seconds": n})
                        return self._send(200, {"stepped_s": n, "clock": c.clock.describe()})
                    if what == "clock" and len(parts) == 3:
                        if not c.clock.simulated:
                            return self._err(409, "Real-time clock; reset with {\"start\": ...} for a simulated one")
                        c.clock.paused = bool(b.get("paused", not c.clock.paused))
                        c.lab_note("clock", None, {"paused": c.clock.paused})
                        return self._send(200, {"clock": c.clock.describe()})
                    if what == "metrics" and parts[3:] == ["reset"]:
                        with c.lock:
                            c.reset_metrics()
                            c.lab_note("metrics_reset")
                        return self._send(200, {"ok": True})
                    if what == "scenarios" and len(parts) == 5 and parts[4] == "start":
                        return self._send(200, {"ok": True, "scenario": c.scenarios.start(parts[3], seed=b.get("seed"),
                                                                                          execute=bool(b.get("execute")))})
                    if what == "simulate" and len(parts) == 3:
                        res = dryrun.simulate(c, b.get("actions"), b.get("duration_s", 600), b.get("seed"))
                        return self._send(200, res)
                    if what == "tasks" and len(parts) == 5 and parts[4] == "setup":
                        return self._send(200, {"ok": True, **c.tasks.setup(parts[3])})
                    if what == "tasks" and len(parts) == 5 and parts[4] == "run":
                        with c.lock:
                            return self._send(200, {"ok": True, "actions": c.tasks.run_expected(parts[3])})
                    if what == "scenarios" and parts[3:] == ["stop"]:
                        return self._send(200, {"ok": True, "stopped": c.scenarios.stop(b.get("id"))})
                    if what != "devices" or len(parts) != 5:
                        return self._err(404, "Not found")
                    d = c.devices.get(parts[3])
                    if not d:
                        return self._err(404, "Unknown device")
                    action = parts[4]
                    if action == "shell":
                        line = body.get("line", "") if isinstance(body, dict) else str(body)
                        return self._send(200, {"prompt": shell.prompt(d), "output": shell.run(d, line, who.scopes)})
                    with c.lock:
                        if action == "command":
                            if not isinstance(body, dict) or "action" not in body:
                                return self._err(400, 'Body must be {"action": "...", "params": {...}}')
                            res = d.command(body["action"], body.get("params") or {})
                            return self._send(200, {"ok": True, "result": res, "device": d.to_dict()})
                        if action == "data":
                            res = d.receive(body)
                            return self._send(200, {"ok": True, "result": res})
                        if action == "fault":
                            if "clear" in b:
                                names = list(d.faults) if b["clear"] in ("all", None) else [b["clear"]]
                                n = sum(d.clear_fault(x, "fixed by technician") for x in names)
                                c.lab_note("fault_clear", d.id, {"faults": names, "cleared": n})
                                return self._send(200, {"ok": True, "cleared": n})
                            name = b.get("inject")
                            if not name:
                                free = [f for f in d.FAULTS if f not in d.faults and d.FAULTS[f].get("rate", 0.05) > 0]
                                if not free:
                                    return self._err(409, "All faults already active")
                                name = d.rng.choice(free)
                            d.raise_fault(name, hold=bool(b.get("hold")))
                            c.lab_note("fault_inject", d.id, {"fault": name})
                            return self._send(200, {"ok": True, "injected": name})
                        if action == "integrity":
                            if "clear" in b:
                                n = d.clear_integrity(b["clear"])
                                c.lab_note("integrity_clear", d.id, {"key": b["clear"], "cleared": n})
                                return self._send(200, {"ok": True, "cleared": n, "integrity": list(d.integrity)})
                            if "mode" not in b:
                                return self._err(400, 'Body must be {"mode": ..., ...} or {"clear": "all"|"<key>"}')
                            params = {k: v for k, v in b.items() if k not in ("mode", "duration_s")}
                            key = d.set_integrity(b["mode"], params, b.get("duration_s"))
                            c.lab_note("integrity_set", d.id, {"key": key, **b})
                            return self._send(200, {"ok": True, "key": key, "integrity": list(d.integrity)})
                return self._err(404, "Not found")
            except (CommandError, ScenarioError, TaskError) as e:
                return self._err(409, str(e))
            except (ValueError, TypeError, KeyError) as e:
                return self._err(400, f"Bad request: {e}")
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    return Handler


# ===================================================================== TCP console
BANNER = """\r
================================================================\r
  FakeIoT device console - {name}\r
  SIMULATION ONLY - all devices are fictional\r
================================================================\r
Commands:  devices [filter]   connect <device-id>   help   quit\r
"""


def make_console(rt: Runtime):
    companies = rt.companies

    class Console(socketserver.StreamRequestHandler):
        def out(self, text):
            self.wfile.write((text.replace("\r\n", "\n").replace("\n", "\r\n")).encode("utf-8"))

        def handle(self):
            cid = next(iter(companies)) if len(companies) == 1 else None
            dev_id = None
            who = ANONYMOUS if rt.auth is None else None
            c0 = companies.get(cid) if cid else None
            self.out(BANNER.format(name=c0.name if c0 else "all companies"))
            if who is None:
                self.out("Authentication required:  login <token>\n")
            elif not cid:
                self.out("Companies: " + ", ".join(companies) + "   (use: company <id>)\n")
            while True:
                company = companies.get(cid) if cid else None      # re-resolved: survives a reset
                dev = company.devices.get(dev_id) if company and dev_id else None
                p = shell.prompt(dev) if dev else (f"{company.id}$ " if company else "fakeiot$ " if who else "login: ")
                self.out(p)
                try:
                    raw = self.rfile.readline(4096)
                except (ConnectionResetError, OSError):
                    return
                if not raw:
                    return
                line = raw.decode("utf-8", "replace").strip()
                line = "".join(ch for ch in line if ch.isprintable())
                if not line:
                    continue
                low = line.lower()
                if low in ("quit", "bye"):
                    self.out("Bye.\n")
                    return
                if who is None:
                    parts = line.split()
                    tok = parts[1] if len(parts) == 2 and parts[0] == "login" else None
                    who = rt.auth.lookup(tok) if tok else None
                    if who is None:
                        self.out("% Not authenticated. Usage: login <token>\n")
                        continue
                    self.out(f"Logged in as {who.name} (scopes: {', '.join(sorted(who.scopes))})\n")
                    if not cid:
                        self.out("Companies: " + ", ".join(companies) + "   (use: company <id>)\n")
                    continue
                if dev and low in ("exit", "logout", "disconnect"):
                    self.out(f"Connection to {dev.id} closed.\n")
                    dev_id = None
                    continue
                if dev:
                    with company.acting_as(f"console:{who.name}"):
                        self.out(shell.run(dev, line, who.scopes) + "\n")
                    continue
                parts = line.split()
                if not who.can("read"):
                    self.out("% Permission denied: needs the 'read' scope\n")
                elif parts[0] == "company" and len(parts) > 1:
                    company = companies.get(parts[1])
                    cid = company.id if company else cid
                    self.out(("Using " + company.name if company else "Unknown company") + "\n")
                elif parts[0] == "devices" and company:
                    flt = " ".join(parts[1:]).lower()
                    with company.lock:
                        rows = [f"{d.id:<16} {d.reported_status:<11} {d.TYPE:<16} {d.spec.get('ip', ''):<14} {d.name}"
                                for d in company.devices.values()
                                if not flt or flt in f"{d.id} {d.TYPE} {d.name} {d.CATEGORY}".lower()]
                    self.out("\n".join(rows) + f"\n({len(rows)} devices)\n")
                elif parts[0] in ("connect", "ssh", "telnet") and len(parts) > 1 and company:
                    target = parts[1]
                    d = company.devices.get(target) or company.devices.get(target.upper()) or \
                        next((x for x in company.devices.values() if x.spec.get("ip") == target), None)
                    if not d:
                        self.out(f"% Host {target} not found\n")
                        continue
                    if d.status in ("offline", "unreachable", "rebooting"):
                        self.out(f"% Connection to {target} timed out ({d.status})\n")
                        continue
                    dev_id = d.id
                    ident = d.reported_identity()
                    self.out(f"Connected to {d.name} ({ident['model']}, {d.spec.get('ip')}). Type 'help', 'exit' to leave.\n")
                elif parts[0] == "help":
                    self.out("devices [filter] - list devices\nconnect <id|ip>  - open a device shell\ncompany <id>     - switch company\n"
                             "login <token>    - authenticate (when auth is on)\nquit             - disconnect\n")
                else:
                    self.out("% Unknown command. Try 'help'.\n")

    return Console


class _TCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve(companies: dict, http_port: int, console_port: int | None = None, host="127.0.0.1", auth=None):
    """Start simulation threads, the HTTP server and (optionally) the TCP console. Blocks until Ctrl+C."""
    rt = Runtime(companies, console_port, auth)
    rt.start_all()
    httpd = ThreadingHTTPServer((host, http_port), make_handler(rt))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    con = None
    if console_port:
        con = _TCPServer((host, console_port), make_console(rt))
        threading.Thread(target=con.serve_forever, daemon=True).start()
    print(f"  Dashboard / API : http://{host}:{http_port}/")
    if con:
        print(f"  Device console  : {host}:{console_port}   (python console.py --port {console_port})")
    if auth is not None:
        print(f"  Auth            : ON - tokens in {auth.path}")
    print("  Press Ctrl+C to stop.\n", flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Stopping... saving state.")
    finally:
        httpd.shutdown()
        if con:
            con.shutdown()
        rt.stop_all()
