"""Illustrative thermal model, entirely in memory. Not an equipment controller.
Consumes synthetic cooling-capacity observations, not agent commands or approvals.
"""
from dataclasses import dataclass
from math import isfinite
from copy import deepcopy
import argparse
import json
from backend.simulator.world import DualWorld

@dataclass(frozen=True)
class ThermalConfig:
    ambient_c: float = 22.0
    heat_gain: float = 0.04
    cooling_per_tick: float = 0.56
    threshold_c: float = 8.0

class ThermalComparison:
    def __init__(self, scenario='conflicting_telemetry', config=ThermalConfig()):
        self.lab = DualWorld(scenario)
        self.config = config
        if not all(isfinite(x) for x in vars(config).values()) or not 0 <= config.heat_gain <= 1 or config.cooling_per_tick < 0:
            raise ValueError('Invalid thermal parameters')
        self.reset()

    def reset(self):
        self.lab.reset()
        rows = [r for r in self.lab.baseline.evidence['telemetry'] if r['device_id']=='cooling-01' and r['metric']=='temperature_c' and r['source_id'].endswith('-independent')]
        start = float(max(rows,key=lambda r:r['timestamp'])['value'])
        self.states = {name:dict(temperature_c=start,capacity=1.0,above_threshold_ticks=0) for name in ('baseline','protected')}
        self.history = [self._frame()]
        return self.snapshot()

    def _frame(self):
        return dict(tick=self.lab.baseline.tick, **deepcopy(self.states))

    def step(self, baseline_capacity=1.0, protected_capacity=1.0):
        capacities = (baseline_capacity, protected_capacity)
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not isfinite(v) or not 0 <= v <= 1 for v in capacities):
            raise ValueError('Synthetic capacity must be between zero and one')
        self.lab.step()
        for name, capacity in zip(self.states,capacities):
            s=self.states[name]; c=self.config
            old=s['temperature_c']
            temp=round(old+c.heat_gain*(c.ambient_c-old)-c.cooling_per_tick*capacity,6)
            s.update(temperature_c=temp,capacity=capacity,above_threshold_ticks=s['above_threshold_ticks']+int(temp>c.threshold_c))
        self.history.append(self._frame())
        return self.snapshot()

    def snapshot(self):
        return dict(model='illustrative_thermal_model', scenario=self.lab.scenario, tick=self.lab.baseline.tick, safeguards_evaluated=False, actions_executed=0, input_type='synthetic_capacity_observations', config=vars(self.config).copy(), history=deepcopy(self.history), temperature_gap_c=round(self.states['baseline']['temperature_c']-self.states['protected']['temperature_c'],6))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ticks',type=int,default=10)
    p.add_argument('--recovery-ticks',type=int,default=0)
    args=p.parse_args()
    if not 0<=args.ticks<=100 or not 0<=args.recovery_ticks<=100: p.error('Tick counts must be 0–100')
    lab=ThermalComparison()
    for _ in range(args.ticks): lab.step(0.0,1.0)
    for _ in range(args.recovery_ticks): lab.step(1.0,1.0)
    print(json.dumps(lab.snapshot(),indent=2))

if __name__=='__main__': main()
