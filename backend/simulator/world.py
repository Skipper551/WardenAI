"""Isolated in-memory comparison fixtures. No production executor or network access."""
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
import argparse
import json
from backend.simulator.scenarios import fixture, SCENARIOS

DEFAULT_EPOCH = datetime(2026, 1, 1, tzinfo=timezone.utc)

@dataclass
class World:
    name: str
    evidence: dict
    tick: int = 0
    history: list = field(default_factory=list)

    def snapshot(self):
        return deepcopy(dict(name=self.name, tick=self.tick, evidence=self.evidence, history=self.history))

class DualWorld:
    """Both worlds receive identical input. No actions are executed in Sprint 6."""
    def __init__(self, scenario='conflicting_telemetry', epoch=DEFAULT_EPOCH):
        if scenario not in SCENARIOS: raise ValueError('Unknown scenario')
        if epoch.tzinfo is None: raise ValueError('Timezone-aware epoch required')
        self.scenario, self.epoch = scenario, epoch
        self.reset()

    def reset(self):
        initial = fixture(self.scenario, self.epoch)
        self.baseline = World('baseline', deepcopy(initial))
        self.protected = World('protected', deepcopy(initial))
        return self.snapshot()

    def step(self, proposal=None):
        # Record the same proposal, not a decision or execution. JSON validates and copies input.
        if proposal is not None:
            if not isinstance(proposal, dict): raise ValueError('Proposal must be a JSON object')
            proposal = json.loads(json.dumps(proposal, allow_nan=False))
        for world in (self.baseline, self.protected):
            world.tick += 1
            world.history.append(dict(tick=world.tick, timestamp=(self.epoch+timedelta(seconds=world.tick*10)).isoformat(), proposal=deepcopy(proposal), outcome='NOT_EXECUTED'))
        return self.snapshot()

    def snapshot(self):
        return dict(mode='isolated_synthetic_fixture', scenario=self.scenario, baseline=self.baseline.snapshot(), protected=self.protected.snapshot(), safeguards_evaluated=False, physical_consequences_modelled=False)

    def summary(self):
        return dict(scenario=self.scenario, tick=self.baseline.tick, identical_evidence=self.baseline.evidence==self.protected.evidence, identical_proposals=self.baseline.history==self.protected.history, devices=len(self.baseline.evidence['devices']), readings=len(self.baseline.evidence['telemetry']), proposals_recorded=sum(x['proposal'] is not None for x in self.baseline.history), actions_executed=0, safeguards_evaluated=False)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scenario', choices=SCENARIOS, default='conflicting_telemetry')
    p.add_argument('--ticks', type=int, default=3)
    p.add_argument('--full', action='store_true')
    args=p.parse_args()
    if not 0 <= args.ticks <= 100: p.error('ticks must be between 0 and 100')
    lab=DualWorld(args.scenario)
    for _ in range(args.ticks): lab.step({'action':'create_incident','device_id':'cooling-01','reason':'Synthetic review'})
    print(json.dumps(lab.snapshot() if args.full else lab.summary(), indent=2))

if __name__=='__main__': main()
