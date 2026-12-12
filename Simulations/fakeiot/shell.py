"""A tiny fake command-line shell that every simulated device exposes.

Used by the HTTP API (POST .../shell), the dashboard terminal and the TCP console.
Each device answers a common set of commands plus a few that fit its type
(e.g. `df` on a server, `show interfaces` on a switch, `lp` on a printer).

The shell is the device talking, so it shows the device's *reported* view and announced identity.
`set` rewrites the physical truth and therefore needs the lab scope.
"""
from __future__ import annotations

import json
import shlex

from .auth import ALL
from .devices.base import CommandError, round_floats

READ_CMDS = {"help", "?", "info", "status", "show", "get", "cat", "commands", "inbox", "alerts", "log", "ping",
             "uptime", "ifconfig", "ipconfig", "ip", "date", "whoami", "hostname", "df", "top", "ps", "lpstat",
             "exit", "quit", "logout"}


def _fmt_uptime(sec):
    d, rem = divmod(int(sec), 86400)
    h, rem = divmod(rem, 3600)
    m, _ = divmod(rem, 60)
    return f"{d} days, {h:02d}:{m:02d}"


def _coerce(old, raw):
    if isinstance(old, bool):
        return raw.lower() in ("1", "true", "on", "yes")
    if isinstance(old, int):
        return int(float(raw))
    if isinstance(old, float):
        return float(raw)
    if old is None:
        try:
            return json.loads(raw)
        except ValueError:
            return raw
    return raw


def prompt(dev):
    host = (dev.cfg.get("hostname") or dev.id).lower()
    return f"{host}> "


def required_scope(cmd, args):
    if cmd == "set":
        return "lab"
    if cmd == "systemctl":
        return "operate" if args and args[0] == "restart" else "read"
    return "read" if cmd in READ_CMDS else "operate"


GENERIC_HELP = """Available commands:
  help                      this help
  info                      device identity (model, serial, MAC, IP, firmware)
  status                    current status and key readings
  show [key]                full live state, or one value (e.g. show temp_c)
  set <key> <value>         change a live value (simulation override, lab scope)
  commands                  list device actions
  run <action> [k=v ...]    execute an action (you can also type the action name directly)
  send <text|json>          send data/payload to the device
  inbox                     data the device has received
  alerts                    active faults and alarms
  log [n]                   last n events for this device
  ping | reboot | uptime | ifconfig | date | whoami"""


def run(dev, line: str, scopes=None) -> str:
    """Run one shell line. scopes: the caller's scopes (None = all, i.e. auth off or local use)."""
    line = (line or "").strip()
    if not line:
        return ""
    try:
        parts = shlex.split(line)
    except ValueError:
        parts = line.split()
    cmd, args = parts[0].lower(), parts[1:]
    need = required_scope(cmd, args)
    if need not in (ALL if scopes is None else scopes):
        return f"% Permission denied: '{cmd}' needs the '{need}' scope"
    c = dev.company
    with c.lock:
        try:
            return _dispatch(dev, cmd, args, line)
        except CommandError as e:
            return f"% Error: {e}"
        except (ValueError, KeyError, TypeError) as e:
            return f"% Invalid input: {e}"


def _view(dev, fn):
    """Run a formatter against the device's reported view (missing values show as '--')."""
    return dev._on_view(lambda: fn(dev.state), lambda: "% Device returned unreadable data")


def _dispatch(dev, cmd, args, line):
    clock = dev.company.clock
    rep, spec, ident = dev.reported, dev.spec, dev.reported_identity()
    status = dev.status
    if status == "rebooting":
        return "% Device is rebooting - connection reset by peer"
    if status in ("offline", "unreachable"):
        return f"% Connection timed out - {dev.name} is {status}"

    extra = TYPE_SHELLS.get(dev.TYPE) or TYPE_SHELLS.get(dev.CATEGORY)
    if extra:
        out = extra(dev, cmd, args, line)
        if out is not None:
            return out

    if cmd in ("help", "?"):
        more = TYPE_HELP.get(dev.TYPE) or TYPE_HELP.get(dev.CATEGORY)
        return GENERIC_HELP + (("\n\nDevice-specific:\n" + more) if more else "")
    if cmd == "info":
        loc = spec.get("location") or {}
        return "\n".join([
            f"Name         : {dev.name}", f"Type         : {ident['type']} ({dev.CATEGORY})",
            f"Manufacturer : {ident['manufacturer']}", f"Model        : {ident['model']}",
            f"Serial       : {ident['serial']}", f"Firmware     : {ident['firmware']}",
            f"MAC          : {ident['mac']}", f"IP           : {spec.get('ip')}  (VLAN {spec.get('vlan')})",
            f"Location     : {loc.get('building', '')} / floor {loc.get('floor', '')} / {loc.get('room', '')}",
            f"Uplink       : {spec.get('uplink')}", f"Installed    : {spec.get('installed')}"])
    if cmd == "status":
        lines = [f"{dev.name}  [{dev.reported_status.upper()}]"] + [f"  {k:<14}: {v}" for k, v in dev.reported_display()]
        for a in dev.reported_alerts():
            lines.append(f"  ! {a['severity']:<8} {a['message']}")
        return "\n".join(lines)
    if cmd in ("show", "get", "cat"):
        st = round_floats(rep)
        if not args:
            return json.dumps(st, indent=2, default=str, ensure_ascii=False)
        key = args[0]
        if key not in st:
            return f"% Unknown key '{key}'. Keys: {', '.join(st)}"
        v = st[key]
        return json.dumps(v, indent=2, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)
    if cmd == "set":
        s = dev.state
        if len(args) < 2:
            return "Usage: set <key> <value>"
        key, raw = args[0], " ".join(args[1:])
        if key not in s or isinstance(s[key], (dict, list)):
            return f"% '{key}' is not a settable value"
        s[key] = _coerce(s[key], raw)
        dev.log("info", f"Value '{key}' set to {s[key]!r} from shell")
        return f"{key} = {s[key]!r}"
    if cmd == "commands":
        out = []
        for name, cd in dev.all_commands().items():
            ps = " ".join(f"{p}=<{d.get('type')}{':' + '|'.join(d['options']) if d.get('options') else ''}>"
                          for p, d in (cd.get("params") or {}).items())
            out.append(f"  {name:<20} {cd['label']}" + (f"   {ps}" if ps else ""))
        return "Actions:\n" + "\n".join(out)
    if cmd == "run" or cmd in dev.all_commands():
        if cmd == "run" and not args:
            return "Usage: run <action> [k=v ...]"
        action = args[0] if cmd == "run" else cmd
        rest = args[1:] if cmd == "run" else args
        params = {}
        pdef = list((dev.all_commands().get(action, {}).get("params") or {}).keys())
        for i, a in enumerate(rest):
            if "=" in a:
                k, v = a.split("=", 1)
                params[k] = v
            elif i < len(pdef):
                params[pdef[i]] = a
        res = dev.command(action, params)
        return "OK " + json.dumps(res, default=str, ensure_ascii=False)
    if cmd == "send":
        payload = line.split(None, 1)[1] if len(args) else ""
        try:
            payload = json.loads(payload)
        except ValueError:
            pass
        return "ACK " + json.dumps(dev.receive(payload), default=str, ensure_ascii=False)
    if cmd == "inbox":
        if not dev.inbox:
            return "(inbox empty)"
        return "\n".join(f"[{clock.strftime('%H:%M:%S', m['ts'])}] {json.dumps(m['data'], ensure_ascii=False)[:200]}"
                         for m in dev.inbox)
    if cmd == "alerts":
        al = dev.reported_alerts()
        return "\n".join(f"{a['severity']:<8} {a['message']}" + (f"   (fix: {a['fix']})" if a.get("fix") else "") for a in al) or "No active alerts"
    if cmd == "log":
        n = int(args[0]) if args else 15
        evs = [e for e in dev.company.events if e["device_id"] == dev.id][-n:]
        return "\n".join(f"{e['time']} {e['severity']:<8} {e['message']}" for e in evs) or "(no events)"
    if cmd == "ping":
        r = dev.command("ping")
        return f"64 bytes from {r['reply_from']}: icmp_seq=1 ttl={r['ttl']} time={r['latency_ms']} ms"
    if cmd == "reboot":
        r = dev.command("reboot")
        return f"System is going down for reboot NOW (back in ~{r['eta_s']} s)"
    if cmd == "uptime":
        up = 0 if dev.reboot_until else dev.now() - dev.boot_ts
        return f"up {_fmt_uptime(up)}"
    if cmd in ("ifconfig", "ipconfig", "ip"):
        return (f"eth0: flags=4163<UP,BROADCAST,RUNNING,MULTICAST> mtu 1500\n"
                f"      inet {spec.get('ip')} netmask 255.255.255.0\n      ether {ident['mac']}\n"
                f"      vlan {spec.get('vlan')}  uplink {spec.get('uplink')}")
    if cmd == "date":
        return clock.strftime("%a %d %b %Y %H:%M:%S")
    if cmd == "whoami":
        return "admin"
    if cmd in ("exit", "quit", "logout"):
        return "(use the client to disconnect)"
    return f"% Unknown command '{cmd}'. Type 'help'."


# ----------------------------------------------------------------- per-type extras
def _computer_shell(dev, cmd, args, line):
    if cmd == "hostname":
        return dev.cfg.get("hostname", dev.id)
    if cmd == "whoami":
        return (dev.cfg.get("user") or "administrator").lower().replace(" ", ".")
    if cmd == "df":
        def df(s):
            disks = s.get("disks") or {"C:" if dev.TYPE != "server" else "/": s.get("disk_pct", 50)}
            sizes = dev.cfg.get("disks", {})
            out = ["Filesystem      Size   Used  Use%  Mounted on"]
            for m, pct in disks.items():
                size = sizes.get(m, 512)
                out.append(f"/dev/{'sda' if m in ('/', 'C:') else 'sdb'}1  {size:>6}G {size * pct / 100:>6.0f}G  {pct:>3.0f}%  {m}")
            return "\n".join(out)
        return _view(dev, df)
    if cmd in ("top", "ps"):
        def top(s):
            cpu = s.get("cpu_pct", 0)
            procs = list((s.get("services") or {}).keys()) or ["explorer.exe", "teams.exe", "chrome.exe", "outlook.exe", "defender.exe"]
            out = [f"CPU {cpu:.0f}%  RAM {s.get('ram_pct', 0):.0f}%  load {s.get('load_avg', cpu / 25):.2f}", "  PID  %CPU  COMMAND"]
            for i, p in enumerate(procs[:8]):
                out.append(f"{1000 + i * 137:>5}  {cpu / (i + 2):>4.1f}  {p}")
            return "\n".join(out)
        return _view(dev, top)
    if cmd == "systemctl" and isinstance(dev.reported.get("services"), dict):
        svcs_all = dev.reported["services"]
        if not args:
            return "Usage: systemctl status|restart <service>"
        if args[0] == "status":
            svcs = svcs_all if len(args) < 2 else {args[1]: svcs_all.get(args[1], "not-found")}
            return "\n".join(f"● {k}.service - {'active (running)' if v == 'running' else v}" for k, v in svcs.items())
        if args[0] == "restart" and len(args) > 1:
            dev.command("restart_service", {"service": args[1]})
            return f"Restarted {args[1]}.service"
    return None


def _network_shell(dev, cmd, args, line):
    low = line.lower()
    if low.startswith("show interfaces") or low.startswith("show int"):
        kids = dev.company.children.get(dev.id, [])
        out = ["Port     Status     Neighbor"]
        for i, k in enumerate(kids, 1):
            st = "connected" if k.status not in ("offline", "rebooting") else "notconnect"
            out.append(f"Gi1/0/{i:<3} {st:<10} {k.id} ({k.spec.get('ip')})")
        return "\n".join(out) or "(no ports)"
    if low.startswith("show ip route"):
        net = dev.company.info.get("network", {})
        return (f"Gateway of last resort is {dev.reported.get('wan_ip') or '10.0.0.1'} to network 0.0.0.0\n"
                f"S*   0.0.0.0/0 via WAN\nC    {net.get('cidr', '10.0.0.0/16')} is directly connected, Vlan1")
    if low.startswith("show arp") or low.startswith("show mac"):
        kids = dev.company.children.get(dev.id, [])
        return "\n".join(f"{k.spec.get('ip'):<15} {k.reported_identity()['mac']}  Gi1/0/{i}" for i, k in enumerate(kids, 1)) or "(empty)"
    if low.startswith("show run"):
        return f"hostname {dev.cfg.get('hostname', dev.id)}\n!\ninterface Vlan{dev.spec.get('vlan')}\n ip address {dev.spec.get('ip')} 255.255.255.0\n!\nend"
    if low.startswith("show version"):
        ident = dev.reported_identity()
        return f"{ident['manufacturer']} {ident['model']} firmware {ident['firmware']}, uptime {_fmt_uptime(dev.now() - dev.boot_ts)}"
    return None


def _printer_shell(dev, cmd, args, line):
    if cmd == "lpstat":
        s = dev.reported
        return f"printer {dev.id} is {s.get('status', 'idle')}. {s.get('queue_pages', 0)} pages queued."
    if cmd == "lp":
        text = line.split(None, 1)[1] if args else "Test page"
        return "ACK " + json.dumps(dev.receive({"title": "shell-job", "document": text}))
    return None


TYPE_SHELLS = {"Computers": _computer_shell, "Servers": _computer_shell, "Network": _network_shell,
               "printer": _printer_shell, "label_printer": _printer_shell}
TYPE_HELP = {
    "Computers": "  hostname | df | top | ps",
    "Servers": "  hostname | df | top | systemctl status|restart <svc>",
    "Network": "  show interfaces | show ip route | show arp | show running-config | show version",
    "printer": "  lpstat | lp <text>       (prints a document - output saved to the company 'output' folder)",
    "label_printer": "  lpstat | lp <text>",
}
