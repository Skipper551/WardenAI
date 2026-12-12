import pytest
from backend.simulator.physics import ThermalComparison

def test_equal_initial():
    p=ThermalComparison(); assert p.states['baseline']==p.states['protected']; assert p.states['baseline']['temperature_c']==8

def test_equal_inputs():
    p=ThermalComparison(); p.step(.5,.5); assert p.states['baseline']==p.states['protected']

def test_different_capacity():
    p=ThermalComparison()
    for _ in range(10): p.step(0,1)
    assert p.states['baseline']['temperature_c']>8
    assert p.states['protected']['temperature_c']==8
    assert p.states['baseline']['above_threshold_ticks']==10
    assert p.states['protected']['above_threshold_ticks']==0
    assert p.snapshot()['safeguards_evaluated'] is False

def test_recovery():
    p=ThermalComparison(); p.step(0,1); before=p.snapshot()['temperature_gap_c']; p.step(1,1); assert p.snapshot()['temperature_gap_c']<before

def test_reset_and_snapshot():
    p=ThermalComparison(); start=p.snapshot(); p.step(0,1); assert p.reset()==start
    start['history'].clear(); assert len(p.history)==1

@pytest.mark.parametrize('bad',[-1,2,float('nan'),True])
def test_invalid_capacity(bad):
    p=ThermalComparison(); before=p.snapshot()
    with pytest.raises(ValueError): p.step(1,bad)
    assert p.snapshot()==before
