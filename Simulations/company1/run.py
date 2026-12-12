"""Run only this company's simulation.  python run.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from fakeiot.company import Company  # noqa: E402
from fakeiot.server import serve  # noqa: E402

if __name__ == "__main__":
    c = Company(HERE)
    print(f"\n  {c.name} - {c.size} simulated devices")
    serve({c.id: c}, http_port=8001, console_port=2301)
