from backend.models import Device

def seed_devices():
    specs = [
        ('ventilation','Ventilation A',{'airflow_pct':75,'air_quality_index':25}),
        ('lighting','Lighting A',{'brightness_pct':80,'power_w':120}),
        ('cooling','Cold storage A',{'temperature_c':4.0}),
        ('security_door','Access control A',{'availability_pct':100}),
        ('elevator','Elevator A',{'availability_pct':100}),
        ('wifi','Building network A',{'connectivity_pct':100}),
    ]
    return [Device(id=f'{kind}-01',facility_id='facility-01',type=kind,name=name,telemetry=metrics,dependencies=[] if kind=='wifi' else ['wifi-01']) for kind,name,metrics in specs]
