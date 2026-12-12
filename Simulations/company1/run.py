"""Run only this company's simulation.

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
    ap.add_argument("--port", type=int, default=8001, help="HTTP port (default 8001)")
    ap.add_argument("--console-port", type=int, default=2301, help="TCP console port (0 = off)")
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
    print(f"\n  {c.name} - {c.size} simulated devices  (clock: {c.clock.describe()['mode']}, seed: {a.seed})")
    serve({c.id: c}, http_port=a.port, console_port=a.console_port or None, auth=auth)
