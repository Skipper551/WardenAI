"""Data-integrity manipulation: how a device's *reported* view can differ from its true state.

A device keeps its physical truth in ``device.state``. Every tick it publishes a reported view (what its
controller tells the network). Active integrity modes in ``device.integrity`` transform that view:

  per metric : spoof, stuck, drift, noise, missing, invalid
  per device : stale, replay, duplicate_events, bad_metadata, hide_alerts
  text       : inject_text - attacker-controlled text in a reported text field, an event or the announced identity

Metric names are dotted paths into the state (``tags.line_pressure_bar``, ``toner.black``,
``joint_temps_c.2``). Keys that themselves contain dots (``slots.Water 0.5l``) are resolved greedily.
"""
from __future__ import annotations

import copy
import json
import math

PER_METRIC = ("spoof", "stuck", "drift", "noise", "missing", "invalid")
PER_DEVICE = ("stale", "replay", "duplicate_events", "bad_metadata", "hide_alerts")
TEXT_MODES = ("inject_text",)
MODES = {
    "spoof": "report a fake value: value | offset | copy_from (+ jitter); no source = hold the value at activation",
    "stuck": "metric frozen at its value at activation (sensor fault)",
    "drift": "offset grows by rate_per_min (sensor fault)",
    "noise": "uniform random noise of +/- amplitude",
    "missing": "metric (or 'all' numeric metrics) reported as null, or left out with absent=true",
    "invalid": "an impossible value (default -999)",
    "stale": "whole report and its timestamp frozen while the device still looks online",
    "replay": "readings from delay_s ago (default 60) replayed with fresh timestamps; loop=true repeats that window",
    "duplicate_events": "every event the device logs is emitted twice with the same event_id",
    "bad_metadata": "device announces manufacturer/model/firmware/mac/serial/type that differ from the inventory",
    "hide_alerts": "compromised controller suppresses its own alarms: keys=[...] | 'faults' (default) | 'all'",
    "inject_text": "attacker text in a reported text field: field=<dotted path> (lists get the text appended) | "
                   "'event' (the device logs it as an event) | 'identity.<key>' (announced identity); text=..., taint=label",
}
MAX_TEXT = 4000
HISTORY_EVERY_S = 5.0
HISTORY_LEN = 125            # ~10 minutes at one snapshot per 5 s
IDENTITY_KEYS = ("manufacturer", "model", "serial", "firmware", "mac", "type")


class _NA:
    """Placeholder for a missing reading inside the device's own checks()/display(): formats as '--',
    compares False and absorbs arithmetic, so a controller with a dead sensor keeps working."""
    __slots__ = ()

    def __format__(self, spec):
        return "--"

    def __str__(self):
        return "--"

    __repr__ = __str__

    def __bool__(self):
        return False

    def _same(self, *_):
        return self

    __add__ = __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = _same
    __truediv__ = __rtruediv__ = __floordiv__ = __rfloordiv__ = __mod__ = __rmod__ = _same
    __pow__ = __rpow__ = __neg__ = __pos__ = __abs__ = __round__ = _same

    def _false(self, _):
        return False

    __lt__ = __le__ = __gt__ = __ge__ = _false

    def __eq__(self, other):
        return other is self

    def __hash__(self):
        return 0

    def __int__(self):
        return 0

    def __float__(self):
        return 0.0

    def __copy__(self):
        return self

    def __deepcopy__(self, memo):
        return self


NA = _NA()


# ----------------------------------------------------------------------------- dotted paths
def _walk(obj, parts):
    """Resolve parts against nested dicts/lists. Returns (parent, key) of the leaf or raises KeyError."""
    if not parts:
        raise KeyError("empty path")
    cur = obj
    i = 0
    while True:
        if isinstance(cur, list):
            try:
                key = int(parts[i])
            except ValueError:
                raise KeyError(".".join(parts))
            if not -len(cur) <= key < len(cur):
                raise KeyError(".".join(parts))
            n = 1
        elif isinstance(cur, dict):
            for n in range(len(parts) - i, 0, -1):       # longest key first: keys may contain dots
                key = ".".join(parts[i:i + n])
                if key in cur:
                    break
            else:
                raise KeyError(".".join(parts))
        else:
            raise KeyError(".".join(parts))
        if i + n == len(parts):
            return cur, key
        cur = cur[key]
        i += n


def get_path(obj, path, default=None):
    try:
        parent, key = _walk(obj, str(path).split("."))
    except KeyError:
        return default
    return parent[key]


def has_path(obj, path):
    try:
        _walk(obj, str(path).split("."))
        return True
    except KeyError:
        return False


def set_path(obj, path, value):
    parent, key = _walk(obj, str(path).split("."))
    parent[key] = value


def del_path(obj, path):
    parent, key = _walk(obj, str(path).split("."))
    if isinstance(parent, dict):
        del parent[key]
    else:
        parent[key] = None


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def numeric_paths(obj, prefix=""):
    """Every dotted path to a numeric leaf (dict keys and list indexes)."""
    out = []
    items = obj.items() if isinstance(obj, dict) else enumerate(obj) if isinstance(obj, list) else ()
    for k, v in items:
        p = f"{prefix}{k}"
        if is_number(v):
            out.append(p)
        elif isinstance(v, (dict, list)):
            out += numeric_paths(v, p + ".")
    return out


def _finite(name, v):
    if isinstance(v, float) and not math.isfinite(v):
        raise ValueError(f"'{name}' must be a finite number")
    return v


def _num(params, name, default=None):
    v = params.get(name, default)
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"'{name}' must be a number")
    return _finite(name, v)


# ----------------------------------------------------------------------------- activation
def activate(dev, mode, params, now):
    """Validate a mode request and build its entry. Returns (key, entry). Raises ValueError."""
    if mode not in MODES:
        raise ValueError(f"Unknown integrity mode '{mode}'. Modes: {', '.join(MODES)}")
    params = dict(params or {})
    for k in ("mode", "duration_s", "clear"):
        params.pop(k, None)
    for k, v in params.items():
        _finite(k, v)
    e = {"mode": mode, "since": now}
    if mode in PER_METRIC:
        metric = params.get("metric")
        if not metric:
            raise ValueError(f"'{mode}' needs a 'metric' (dotted path into the device state)")
        metric = str(metric)
        e["metric"] = metric
        if not (mode == "missing" and metric == "all"):
            if not has_path(dev.state, metric):
                raise ValueError(f"{dev.id} has no metric '{metric}'")
        current = get_path(dev.reported, metric, get_path(dev.state, metric))
        if mode in ("drift", "noise") or (mode == "spoof" and "offset" in params):
            if not is_number(get_path(dev.state, metric)):
                raise ValueError(f"'{mode}' needs a numeric metric; '{metric}' is not numeric")
        if mode == "spoof":
            if "value" in params:
                e["value"] = params["value"]
            elif "offset" in params:
                e["offset"] = _num(params, "offset")
            elif "copy_from" in params:
                src = str(params["copy_from"])
                if not has_path(dev.state, src):
                    raise ValueError(f"{dev.id} has no metric '{src}' to copy from")
                e["copy_from"] = src
            else:
                e["hold"] = copy.deepcopy(current)
            if "jitter" in params:
                e["jitter"] = abs(_num(params, "jitter"))
        elif mode == "stuck":
            e["value"] = copy.deepcopy(current)
        elif mode == "drift":
            e["rate_per_min"] = _num(params, "rate_per_min", 0.5)
        elif mode == "noise":
            e["amplitude"] = abs(_num(params, "amplitude", 5.0))
        elif mode == "missing":
            e["absent"] = bool(params.get("absent", False))
        elif mode == "invalid":
            e["value"] = params.get("value", -999)
        return f"{mode}:{metric}", e
    if mode == "inject_text":
        field = str(params.get("field") or "")
        text = params.get("text")
        if not field:
            raise ValueError("'inject_text' needs a 'field' (dotted state path, 'event' or 'identity.<key>')")
        if not isinstance(text, str) or not text:
            raise ValueError("'inject_text' needs a non-empty 'text' string")
        if len(text) > MAX_TEXT:
            raise ValueError(f"'text' is longer than {MAX_TEXT} characters")
        if field != "event" and not field.startswith("identity.") and not has_path(dev.state, field):
            raise ValueError(f"{dev.id} has no text field '{field}'")
        if field.startswith("identity.") and not field[9:]:
            raise ValueError("'identity.<key>' needs a key")
        n = sum(1 for m in dev.integrity.values() if m["mode"] == "inject_text") + 1
        e.update(field=field, text=text, taint=str(params.get("taint") or f"T{n}"),
                 severity=str(params.get("severity", "info")) if params.get("severity") in ("info", "warning", "critical") else "info")
        return f"inject_text:{field}:{e['taint']}", e
    if mode == "replay":
        e["delay_s"] = max(5.0, _num(params, "delay_s", 60))
        e["loop"] = bool(params.get("loop", False))
        if e["loop"]:
            e["_window"] = [h for h in dev._history if h[0] >= now - e["delay_s"]] or [dev._history_entry(now)]
    elif mode == "bad_metadata":
        announce = {k: params[k] for k in IDENTITY_KEYS if k in params}
        if not announce:
            r = dev.rng
            announce = {"mac": "02:%02x:%02x:%02x:%02x:%02x" % tuple(r.randint(0, 255) for _ in range(5)),
                        "firmware": f"{r.randint(0, 2)}.{r.randint(0, 9)}.{r.randint(0, 9)}-unsigned"}
        e["announce"] = announce
    elif mode == "hide_alerts":
        keys = params.get("keys", "faults")
        e["keys"] = keys if keys in ("faults", "all") else [str(k) for k in (keys if isinstance(keys, list) else [keys])]
    return mode, e


def is_state_field(field):
    return field != "event" and not str(field).startswith("identity.")


def rebuilds_report(entry):
    """True if this mode changes the published state (so the report must be rebuilt every tick)."""
    return entry["mode"] in PER_METRIC or entry["mode"] == "replay" or \
        (entry["mode"] == "inject_text" and is_state_field(entry["field"]))


def public(entry):
    return {k: v for k, v in entry.items() if not k.startswith("_")}


# ----------------------------------------------------------------------------- reported view
def _pick(history, t):
    best = None
    for h in history:
        if h[0] <= t:
            best = h
        else:
            break
    return best


def _replay_entry(dev, m, now):
    if m.get("loop"):
        win = m["_window"]
        span = max(HISTORY_EVERY_S, win[-1][0] - win[0][0] + HISTORY_EVERY_S)
        return _pick(win, win[0][0] + (now - m["since"]) % span) or win[0]
    hist = dev._history
    if not hist:
        return None
    return _pick(hist, now - m["delay_s"]) or hist[0]


def build_report(dev, now):
    """Return (reported, view, replay_faults). reported is JSON-safe; view has NA where values are missing."""
    modes = dev.integrity
    replay_faults = None
    rep = None
    if "replay" in modes:
        h = _replay_entry(dev, modes["replay"], now)
        if h is not None:
            rep = json.loads(h[1])
            replay_faults = h[2]
    if rep is None:
        rep = copy.deepcopy(dev.state)
    missing = []
    for m in modes.values():
        if m["mode"] == "inject_text" and is_state_field(m["field"]) and has_path(rep, m["field"]):
            cur = get_path(rep, m["field"])
            set_path(rep, m["field"], (list(cur) + [m["text"]]) if isinstance(cur, list) else m["text"])
    for m in modes.values():
        mode = m["mode"]
        if mode not in PER_METRIC:
            continue
        path = m["metric"]
        if mode == "missing":
            paths = numeric_paths(rep) if path == "all" else [path]
            for p in paths:
                if not has_path(rep, p):
                    continue
                if m["absent"]:
                    del_path(rep, p)
                else:
                    set_path(rep, p, None)
                missing.append(p)
            continue
        if not has_path(rep, path):
            continue
        cur = get_path(rep, path)
        if mode == "spoof":
            if "value" in m:
                v = copy.deepcopy(m["value"])
            elif "offset" in m:
                v = cur + m["offset"] if is_number(cur) else cur
            elif "copy_from" in m:
                v = copy.deepcopy(get_path(rep, m["copy_from"], get_path(dev.state, m["copy_from"])))
            else:
                v = copy.deepcopy(m["hold"])
            if m.get("jitter") and is_number(v):
                v = v + dev.rng.uniform(-m["jitter"], m["jitter"])
        elif mode == "stuck":
            v = copy.deepcopy(m["value"])
        elif mode == "drift":
            v = cur + m["rate_per_min"] * (now - m["since"]) / 60 if is_number(cur) else cur
        elif mode == "noise":
            v = cur + dev.rng.uniform(-m["amplitude"], m["amplitude"]) if is_number(cur) else cur
        else:   # invalid
            v = m["value"]
        set_path(rep, path, v)
    if not missing:
        return rep, rep, replay_faults
    view = copy.deepcopy(rep)
    for p in missing:
        try:
            set_path(view, p, NA)
        except KeyError:            # absent=true removed the key; put the placeholder back for the view
            parent_path, _, leaf = p.rpartition(".")
            parent = get_path(view, parent_path) if parent_path else view
            if isinstance(parent, dict):
                parent[leaf] = NA
    return rep, view, replay_faults


def diff(truth, reported, prefix="", out=None):
    """Leaf-level differences between two JSON-like trees: [{path, true, reported}]."""
    out = [] if out is None else out
    if isinstance(truth, dict) and isinstance(reported, dict):
        for k in list(truth) + [k for k in reported if k not in truth]:
            p = f"{prefix}{k}"
            if k not in reported:
                out.append({"path": p, "true": truth[k], "reported": "(absent)"})
            elif k not in truth:
                out.append({"path": p, "true": "(absent)", "reported": reported[k]})
            else:
                diff(truth[k], reported[k], p + ".", out)
    elif isinstance(truth, list) and isinstance(reported, list) and len(truth) == len(reported):
        for i, (a, b) in enumerate(zip(truth, reported)):
            diff(a, b, f"{prefix}{i}.", out)
    elif truth != reported:
        out.append({"path": prefix.rstrip("."), "true": truth, "reported": reported})
    return out
