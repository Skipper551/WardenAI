"""Same seed + same simulated start + same actions  ->  identical device views (except server_time)."""
import hashlib
import json
import os
import subprocess
import sys
import unittest

from _util import ROOT, copy_companies, make, strip_server_time

SCRIPT = r"""
import hashlib, json, sys
sys.path.insert(0, sys.argv[1])
sys.path.insert(0, sys.argv[1] + "/tests")
from test_determinism import scripted_run
print(hashlib.sha256(json.dumps(scripted_run(sys.argv[2]), sort_keys=True, default=str).encode()).hexdigest())
"""


def first(c, dtype):
    return next(d for i, d in sorted(c.devices.items()) if d.TYPE == dtype)


def scripted_run(folder, seconds=300):
    """300 simulated seconds with chaos, a held fault and several integrity modes."""
    c = make(folder, seed=42, chaos=5)
    c.step(60)
    first(c, "server").raise_fault("service_crash", hold=True)
    fr = next((d for d in c.devices.values() if d.TYPE in ("freezer", "smart_cooler")), None)
    fr.set_integrity("drift", {"metric": "temp_c", "rate_per_min": 0.5})
    fr.set_integrity("noise", {"metric": "power_w", "amplitude": 20})
    first(c, "temp_probe").set_integrity("stale", {})
    first(c, "door_access").set_integrity("duplicate_events", {})
    first(c, "server").set_integrity("replay", {"delay_s": 30, "loop": True})
    c.start_outage(40)
    c.step(seconds - 60)
    return {"devices": {i: strip_server_time(d.to_dict(full=True)) for i, d in sorted(c.devices.items())},
            "events": list(c.events)}


class DeterminismTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = copy_companies(ids=("company3",))
        cls.b = copy_companies(ids=("company3",))

    def test_same_seed_same_views(self):
        r1 = scripted_run(self.a["company3"])
        r2 = scripted_run(self.b["company3"])
        self.assertGreater(len(r1["devices"]), 300)
        diffs = [i for i in r1["devices"] if r1["devices"][i] != r2["devices"][i]]
        self.assertEqual(diffs, [], f"{len(diffs)} devices differ, e.g. {diffs[:5]}")
        self.assertEqual(r1["events"], r2["events"])
        self.assertGreater(len(r1["events"]), 20)

    def test_different_seed_differs(self):
        c1, c2 = make(self.a["company3"], seed=1, chaos=5), make(self.b["company3"], seed=2, chaos=5)
        c1.step(30)
        c2.step(30)
        same = sum(1 for i in c1.devices if strip_server_time(c1.devices[i].to_dict(full=True)) ==
                   strip_server_time(c2.devices[i].to_dict(full=True)))
        self.assertLess(same, len(c1.devices) // 2)

    def test_cross_process_hash_seed(self):
        """Runs in two fresh interpreters with different PYTHONHASHSEED: set/dict ordering must not leak in."""
        hashes = []
        for hs in ("1", "987"):
            env = dict(os.environ, PYTHONHASHSEED=hs)
            out = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT), str(self.a["company3"])], env=env,
                                 capture_output=True, text=True, timeout=600)
            self.assertEqual(out.returncode, 0, out.stderr[-2000:])
            hashes.append(out.stdout.strip().splitlines()[-1])
        local = hashlib.sha256(json.dumps(scripted_run(self.b["company3"]), sort_keys=True, default=str).encode()).hexdigest()
        self.assertEqual(hashes[0], hashes[1])
        self.assertEqual(hashes[0], local)


if __name__ == "__main__":
    unittest.main()
