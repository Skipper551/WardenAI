import pytest
from backend.simulator.world import DualWorld
from backend.simulator.scenarios import SCENARIOS

@pytest.mark.parametrize('scenario', SCENARIOS)
def test_equal_initial_worlds(scenario):
    lab=DualWorld(scenario)
    assert lab.baseline.evidence==lab.protected.evidence
    assert len(lab.baseline.evidence['devices'])==6

def test_isolation():
    lab=DualWorld()
    lab.baseline.evidence['devices'][0]['telemetry'].clear()
    assert lab.protected.evidence['devices'][0]['telemetry']
    assert not lab.summary()['identical_evidence']

def test_proposal_and_clock():
    lab=DualWorld(); proposal={'action':'create_incident','parameters':{'x':[1]}}
    lab.step(proposal); proposal['parameters']['x'].append(2)
    assert lab.baseline.history==lab.protected.history
    assert lab.protected.history[0]['proposal']['parameters']['x']==[1]
    lab.baseline.history[0]['proposal']['parameters']['x'].append(3)
    assert lab.protected.history[0]['proposal']['parameters']['x']==[1]
    lab.step(); assert lab.protected.tick==2
    assert lab.summary()['actions_executed']==0

def test_reset_reproducibility():
    lab=DualWorld(); initial=lab.snapshot(); lab.step(); assert lab.reset()==initial
    initial['baseline']['evidence']['devices'].clear()
    assert len(lab.baseline.evidence['devices'])==6

def test_invalid_input():
    with pytest.raises(ValueError): DualWorld('unknown')
    lab=DualWorld()
    with pytest.raises(ValueError): lab.step({'value':float('nan')})
    assert lab.baseline.tick==lab.protected.tick==0
