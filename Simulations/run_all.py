"""Run all three simulated companies in one process.

    python run_all.py                     dashboard on http://127.0.0.1:8000/, console on 127.0.0.1:2300
    python run_all.py --port 9000 --console-port 2400 --chaos 5
    python run_all.py --seed 7 --sim-start 2026-12-14T10:00 --paused     reproducible lab run (advance with POST /step)
    python run_all.py --auth              require bearer tokens (created in fakeiot_tokens.json on first use)
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from fakeiot.auth import TokenStore  # noqa: E402
from fakeiot.clock import Clock  # noqa: E402
from fakeiot.company import Company  # noqa: E402
from fakeiot.server import serve  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="FakeIoT - simulated companies")
    ap.add_argument("--port", type=int, default=8000, help="HTTP port for dashboard + API (default 8000)")
    ap.add_argument("--console-port", type=int, default=2300, help="TCP port for the device console (0 = off)")
    ap.add_argument("--chaos", type=float, default=None, help="fault frequency multiplier (0 = no random faults)")
    ap.add_argument("--seed", type=int, default=None, help="deterministic run (seeded RNGs, no snapshot restore)")
    ap.add_argument("--sim-start", default=None, help="simulated clock start, ISO local time (e.g. 2026-12-14T10:00) or 'now'")
    ap.add_argument("--paused", action="store_true", help="simulated clock (from --sim-start or now) that only moves with POST /step")
    ap.add_argument("--auth", action="store_true", help="require 'Authorization: Bearer <token>' (scopes read/operate/lab)")
    args = ap.parse_args()

    folders = sorted(p for p in ROOT.glob("company*") if (p / "company.json").exists())
    if not folders:
        print("No companies found - run:  python generate.py")
        return
    auth = TokenStore(ROOT / "fakeiot_tokens.json") if args.auth else None
    companies = {}
    print("\n  FakeIoT simulation (everything is fictional)\n")
    for f in folders:
        clock = Clock(start=args.sim_start, paused=args.paused)
        c = Company(f, seed=args.seed, clock=clock, restore=args.seed is None)
        if args.chaos is not None:
            c.chaos = args.chaos
        companies[c.id] = c
        print(f"  {c.id}: {c.name:<34} {c.size:>4} devices   http://127.0.0.1:{args.port}/c/{c.id}/")
    if args.seed is not None or clock.simulated:
        print(f"\n  seed: {args.seed}   clock: {clock.describe()['mode']}{' (paused)' if clock.paused else ''}")
    print()
    serve(companies, http_port=args.port, console_port=args.console_port or None, auth=auth)


if __name__ == "__main__":
    main()
