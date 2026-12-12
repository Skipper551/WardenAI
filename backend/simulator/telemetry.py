from backend.database import connect
from backend.simulator.scenarios import fixture
import json

def load_fixture(name):
    """Offline synthetic fixture loader. Never exposed as an HTTP mutation."""
    data=fixture(name)
    with connect() as db:
        for kind, rows in data.items():
            db.execute('DELETE FROM records WHERE kind=? AND facility_id=?',(kind,'facility-01'))
            db.executemany('INSERT INTO records VALUES (?,?,?,?)',[(kind,r['id'],'facility-01',json.dumps(r)) for r in rows])
        for kind in ('incidents','audit','reports','metrics','proposals','device_security'):
            db.execute('DELETE FROM records WHERE kind=? AND facility_id=?',(kind,'facility-01'))
    return {k:len(v) for k,v in data.items()}
