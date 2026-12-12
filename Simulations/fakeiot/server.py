"""HTTP API + dashboard + live streams, and a TCP console for the simulated companies.

Everything binds to 127.0.0.1 only (local simulation).

HTTP routes (cid = company id, e.g. company1):
  GET  /                                   hub page (all companies)
  GET  /c/<cid>/                           company dashboard
  GET  /api/companies                      list + summaries
  GET  /api/<cid>                          company profile + summary
  GET  /api/<cid>/devices[?category=&status=&type=&q=]
  GET  /api/<cid>/devices/<id>             full device state
  GET  /api/<cid>/devices/<id>/stream      Server-Sent Events: live device data every second
  GET  /api/<cid>/events[?limit=]          recent events
  GET  /api/<cid>/events/stream            Server-Sent Events: live event feed
  POST /api/<cid>/devices/<id>/command     {"action": "...", "params": {...}}
  POST /api/<cid>/devices/<id>/data        any JSON or text payload -> device receives it
  POST /api/<cid>/devices/<id>/shell       {"line": "show temp_c"} -> {"output": "..."}
  POST /api/<cid>/devices/<id>/fault       {"inject": "<fault>"|null} or {"clear": "<fault>"|"all"}
  POST /api/<cid>/chaos                    {"level": 0..20}
  POST /api/<cid>/outage                   {"seconds": 90}   simulate a utility power failure
"""
from __future__ import annotations

import json
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import shell
from .devices import CommandError

WEB = Path(__file__).parent / "web"


def make_handler(companies: dict):
    class Handler(BaseHTTPRequestHandler):
        server_version = "FakeIoT/1.0"
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        # ------------------------------------------------------------ helpers
        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            if not isinstance(body, (bytes, bytearray)):
                body = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8") if "json" in ctype else str(body).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _err(self, code, msg):
            self._send(code, {"error": msg})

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

        def _company_device(self, parts):
            c = companies.get(parts[1]) if len(parts) > 1 else None
            if not c:
                return None, None
            d = c.devices.get(parts[3]) if len(parts) > 3 else None
            return c, d

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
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
                if len(parts) == 2 and parts[1] == "companies":
                    return self._send(200, [c.summary() for c in companies.values()])
                c = companies.get(parts[1]) if len(parts) > 1 else None
                if not c:
                    return self._err(404, "Unknown company")
                if len(parts) == 2:
                    return self._send(200, {**c.summary(), "profile": c.info})
                if parts[2] == "devices" and len(parts) == 3:
                    with c.lock:
                        devs = [d.to_dict() for d in c.devices.values()]
                    for key in ("category", "status", "type"):
                        if q.get(key):
                            devs = [d for d in devs if d[key] == q[key]]
                    if q.get("q"):
                        needle = q["q"].lower()
                        devs = [d for d in devs if needle in json.dumps(d, ensure_ascii=False).lower()]
                    return self._send(200, devs)
                if parts[2] == "devices" and len(parts) >= 4:
                    d = c.devices.get(parts[3])
                    if not d:
                        return self._err(404, "Unknown device")
                    if len(parts) == 5 and parts[4] == "stream":
                        return self._stream(c, lambda: d.to_dict(full=True))
                    with c.lock:
                        return self._send(200, d.to_dict(full=True))
                if parts[2] == "events":
                    if len(parts) == 4 and parts[3] == "stream":
                        return self._event_stream(c)
                    n = int(q.get("limit", 100))
                    with c.lock:
                        evs = list(c.events)[-n:]
                    return self._send(200, evs[::-1])
                return self._err(404, "Not found")
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def _sse_start(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        def _stream(self, c, producer):
            self._sse_start()
            try:
                while True:
                    with c.lock:
                        data = json.dumps(producer(), ensure_ascii=False, default=str)
                    self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return

        def _event_stream(self, c):
            self._sse_start()
            last = time.time()
            try:
                while True:
                    with c.lock:
                        new = [e for e in c.events if e["ts"] > last]
                    for e in new:
                        last = max(last, e["ts"])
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
            try:
                body = self._body()
                if len(parts) < 3 or parts[0] != "api" or parts[1] not in companies:
                    return self._err(404, "Not found")
                c = companies[parts[1]]
                if parts[2] == "chaos":
                    with c.lock:
                        c.chaos = max(0.0, min(20.0, float(body.get("level", 3))))
                        c.log_event(None, "info", f"Chaos level set to {c.chaos:g}")
                    return self._send(200, {"chaos": c.chaos})
                if parts[2] == "outage":
                    with c.lock:
                        secs = c.start_outage(float(body.get("seconds", 90)) if isinstance(body, dict) else 90)
                    return self._send(200, {"outage_s": round(secs)})
                if parts[2] != "devices" or len(parts) != 5:
                    return self._err(404, "Not found")
                d = c.devices.get(parts[3])
                if not d:
                    return self._err(404, "Unknown device")
                action = parts[4]
                if action == "shell":
                    line = body.get("line", "") if isinstance(body, dict) else str(body)
                    return self._send(200, {"prompt": shell.prompt(d), "output": shell.run(d, line)})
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
                        if isinstance(body, dict) and "clear" in body:
                            names = list(d.faults) if body["clear"] in ("all", None) else [body["clear"]]
                            n = sum(d.clear_fault(x, "fixed by technician") for x in names)
                            return self._send(200, {"ok": True, "cleared": n})
                        name = body.get("inject") if isinstance(body, dict) else None
                        if not name:
                            free = [f for f in d.FAULTS if f not in d.faults]
                            if not free:
                                return self._err(409, "All faults already active")
                            name = d.rng.choice(free)
                        d.raise_fault(name)
                        return self._send(200, {"ok": True, "injected": name})
                return self._err(404, "Not found")
            except CommandError as e:
                return self._err(409, str(e))
            except (ValueError, TypeError) as e:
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


def make_console(companies: dict):
    class Console(socketserver.StreamRequestHandler):
        def out(self, text):
            self.wfile.write((text.replace("\r\n", "\n").replace("\n", "\r\n")).encode("utf-8"))

        def handle(self):
            company = next(iter(companies.values())) if len(companies) == 1 else None
            dev = None
            self.out(BANNER.format(name=company.name if company else "all companies"))
            if not company:
                self.out("Companies: " + ", ".join(companies) + "   (use: company <id>)\n")
            while True:
                p = shell.prompt(dev) if dev else (f"{company.id}$ " if company else "fakeiot$ ")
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
                if dev and low in ("exit", "logout", "disconnect"):
                    self.out(f"Connection to {dev.id} closed.\n")
                    dev = None
                    continue
                if dev:
                    self.out(shell.run(dev, line) + "\n")
                    continue
                parts = line.split()
                if parts[0] == "company" and len(parts) > 1:
                    company = companies.get(parts[1])
                    self.out(("Using " + company.name if company else "Unknown company") + "\n")
                elif parts[0] == "devices" and company:
                    flt = " ".join(parts[1:]).lower()
                    with company.lock:
                        rows = [f"{d.id:<16} {d.status:<11} {d.TYPE:<16} {d.spec.get('ip', ''):<14} {d.name}"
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
                    dev = d
                    self.out(f"Connected to {d.name} ({d.spec.get('model')}, {d.spec.get('ip')}). Type 'help', 'exit' to leave.\n")
                elif parts[0] == "help":
                    self.out("devices [filter] - list devices\nconnect <id|ip>  - open a device shell\ncompany <id>     - switch company\nquit             - disconnect\n")
                else:
                    self.out("% Unknown command. Try 'help'.\n")

    return Console


class _TCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve(companies: dict, http_port: int, console_port: int | None = None, host="127.0.0.1"):
    """Start simulation threads, the HTTP server and (optionally) the TCP console. Blocks until Ctrl+C."""
    stop = threading.Event()
    for c in companies.values():
        c.console_port = console_port
        threading.Thread(target=c.run, args=(stop,), daemon=True, name=f"sim-{c.id}").start()
    httpd = ThreadingHTTPServer((host, http_port), make_handler(companies))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    con = None
    if console_port:
        con = _TCPServer((host, console_port), make_console(companies))
        threading.Thread(target=con.serve_forever, daemon=True).start()
    print(f"  Dashboard / API : http://{host}:{http_port}/")
    if con:
        print(f"  Device console  : {host}:{console_port}   (python console.py --port {console_port})")
    print("  Press Ctrl+C to stop.\n", flush=True)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("Stopping... saving state.")
    finally:
        stop.set()
        httpd.shutdown()
        if con:
            con.shutdown()
        time.sleep(1.2)
