"""Company clock: real wall-clock time (default) or a simulated clock for reproducible runs.

    Clock()                                   real time
    Clock(start="2026-12-14T10:00")           simulated, advances 1 s per tick while running
    Clock(start="2026-12-14T10:00", paused=True)   simulated and frozen until step()/advance()
"""
from __future__ import annotations

import time as _time
from datetime import datetime


def parse_start(start):
    """ISO datetime string (local time), datetime, epoch number or 'now' -> epoch seconds."""
    if start is None or start == "now":
        return _time.time()
    if isinstance(start, (int, float)):
        return float(start)
    if isinstance(start, datetime):
        return start.timestamp()
    return datetime.fromisoformat(str(start).strip().replace("Z", "+00:00")).timestamp()


class Clock:
    def __init__(self, start=None, paused=False):
        self.simulated = start is not None or bool(paused)
        self.paused = bool(paused) and self.simulated
        self.start = parse_start(start) if self.simulated else None
        self._t = self.start

    def time(self) -> float:
        return self._t if self.simulated else _time.time()

    def advance(self, dt: float):
        if not self.simulated:
            raise ValueError("a real-time clock cannot be advanced")
        self._t += float(dt)

    def datetime(self, t=None) -> datetime:
        return datetime.fromtimestamp(self.time() if t is None else t)

    def strftime(self, fmt, t=None) -> str:
        return self.datetime(t).strftime(fmt)

    def describe(self) -> dict:
        return {"mode": "simulated" if self.simulated else "real", "paused": self.paused,
                "now": self.datetime().isoformat(timespec="seconds"), "epoch": round(self.time(), 3),
                "start": datetime.fromtimestamp(self.start).isoformat(timespec="seconds") if self.simulated else None}
