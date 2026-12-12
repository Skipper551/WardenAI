"""Run all three simulated companies in one process.

    python run_all.py                     dashboard on http://127.0.0.1:8000/, console on 127.0.0.1:2300
    python run_all.py --port 9000 --console-port 2400 --chaos 5
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from fakeiot.company import Company  # noqa: E402
from fakeiot.server import serve  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="FakeIoT - simulated companies")
    ap.add_argument("--port", type=int, default=8000, help="HTTP port for dashboard + API (default 8000)")
    ap.add_argument("--console-port", type=int, default=2300, help="TCP port for the device console (0 = off)")
    ap.add_argument("--chaos", type=float, default=None, help="fault frequency multiplier (0 = no random faults)")
    args = ap.parse_args()

    folders = sorted(p for p in ROOT.glob("company*") if (p / "company.json").exists())
    if not folders:
        print("No companies found - run:  python generate.py")
        return
    companies = {}
    print("\n  FakeIoT simulation (everything is fictional)\n")
    for f in folders:
        c = Company(f)
        if args.chaos is not None:
            c.chaos = args.chaos
        companies[c.id] = c
        print(f"  {c.id}: {c.name:<34} {c.size:>4} devices   http://127.0.0.1:{args.port}/c/{c.id}/")
    print()
    serve(companies, http_port=args.port, console_port=args.console_port or None)


if __name__ == "__main__":
    main()
