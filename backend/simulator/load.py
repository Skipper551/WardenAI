import argparse
from backend.database import initialize
from backend.simulator.scenarios import SCENARIOS
from backend.simulator.telemetry import load_fixture

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Replace local synthetic demo evidence. Stop server first.')
    p.add_argument('scenario',choices=SCENARIOS)
    p.add_argument('--confirm-reset',action='store_true',required=True)
    a=p.parse_args(); initialize(); print(load_fixture(a.scenario))
