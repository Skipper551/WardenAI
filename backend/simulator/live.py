"""Opt-in, local synthetic telemetry replay; never connects to equipment."""
import argparse
import json
import time
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from backend.database import connect, initialize


def tick():
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        rows = [json.loads(p) for (p,) in db.execute("SELECT payload FROM records WHERE kind='telemetry' AND facility_id='facility-01'")]
        if not rows:
            return 0
        latest = {}
        for r in rows:
            key = (r['device_id'], r['metric'], r['source_id'])
            if key not in latest or r['timestamp'] > latest[key]['timestamp']:
                latest[key] = r
        now = datetime.now(timezone.utc)
        newest = max(datetime.fromisoformat(r['timestamp']) for r in latest.values())
        # Preserve relative sensor staleness instead of refreshing stale values blindly.
        for r in latest.values():
            ts = now - (newest - datetime.fromisoformat(r['timestamp']))
            if ts <= datetime.fromisoformat(r['timestamp']):
                continue
            item = dict(r, id=f"{r['source_id']}-{r['metric']}-live-{uuid4().hex}", timestamp=ts.isoformat())
            db.execute('INSERT INTO records VALUES (?,?,?,?)', ('telemetry',item['id'],'facility-01',json.dumps(item)))
        # Retain up to 120 readings per stream; bounded storage.
        groups = {}
        for r in rows:
            groups.setdefault((r['device_id'],r['metric'],r['source_id']), []).append(r)
        for group in groups.values():
            for r in sorted(group,key=lambda x:x['timestamp'],reverse=True)[119:]:
                db.execute("DELETE FROM records WHERE kind='telemetry' AND facility_id='facility-01' AND id=?",(r['id'],))
        return len(latest)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--interval', type=float, default=2)
    p.add_argument('--ticks', type=int, default=60)
    args=p.parse_args()
    if not 0.5 <= args.interval <= 60 or not 1 <= args.ticks <= 3600:
        p.error('interval must be 0.5–60 seconds; ticks 1–3600')
    initialize()
    for i in range(args.ticks):
        print(f'tick {i+1}: {tick()} synthetic streams',flush=True)
        if i+1 < args.ticks: time.sleep(args.interval)

if __name__=='__main__': main()
