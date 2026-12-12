"""Shared helpers: tests run on temporary copies of the company folders, never on the real ones."""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fakeiot.clock import Clock  # noqa: E402
from fakeiot.company import Company  # noqa: E402

START = "2026-12-14T10:00"


def copy_companies(dest=None, ids=("company1", "company2", "company3")):
    """Copy company.json, devices/ and network/ (no logs/state/output) into a temp dir; returns {cid: path}."""
    dest = Path(dest or tempfile.mkdtemp(prefix="fakeiot-test-"))
    out = {}
    for cid in ids:
        src = ROOT / cid
        dst = dest / cid
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / "company.json", dst / "company.json")
        for sub in ("devices", "network"):
            shutil.copytree(src / sub, dst / sub, dirs_exist_ok=True)
        out[cid] = dst
    return out


def make(folder, seed=1, start=START, chaos=None, persist=False):
    c = Company(folder, seed=seed, clock=Clock(start=start, paused=True), restore=False, persist=persist)
    if chaos is not None:
        c.chaos = chaos
    return c


def strip_server_time(o):
    if isinstance(o, dict):
        return {k: strip_server_time(v) for k, v in o.items() if k != "server_time"}
    if isinstance(o, list):
        return [strip_server_time(v) for v in o]
    return o
