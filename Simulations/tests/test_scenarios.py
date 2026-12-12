"""Every scenario on the hospital: 90 s warm-up, start, 120 simulated seconds, check truth vs reported, stop and revert."""
import unittest

from _util import copy_companies, make
from fakeiot.scenarios import SCENARIOS, ScenarioError


def rep(d, key):
    return d.reported.get(key)


def alert_keys(alerts):
    return {a.get("key") for a in alerts}


class ScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folders = copy_companies(ids=("company1", "company2", "company3"))

    def run_scenario(self, sid, cid="company3", seconds=120):
        c = make(self.folders[cid], seed=11, chaos=0)
        c.step(90)
        view = c.scenarios.start(sid, seed=5)
        c.step(seconds)
        roles = {k: (c.devices[v] if v else None) for k, v in view["roles_resolved"].items()}
        return c, view, roles

    def assert_reverts(self, c, view):
        sid = view["id"]
        c.scenarios.stop(sid)
        for ap in view["applied"]:
            if ap["kind"] == "integrity":
                self.assertNotIn(ap["key"], c.devices[ap["device"]].integrity)
            elif ap["kind"] == "fault":
                self.assertNotIn(ap["fault"], c.devices[ap["device"]].faults)
            elif ap["kind"] == "outage":
                self.assertEqual(c.outage_until, 0.0)
        self.assertEqual(c.scenarios.active, {})

    def test_catalogue_has_no_truth(self):
        c = make(self.folders["company3"], seed=1)
        cat = c.scenarios.catalogue()
        self.assertEqual(len(cat), len(SCENARIOS))
        self.assertGreaterEqual(len(cat), 15)
        for s in cat:
            self.assertFalse({"truth", "expected_response", "steps", "class", "technique", "chain", "forbidden"} & set(s))
            self.assertTrue(s["applicable"], s)

    def test_all_scenarios_apply_on_every_company_or_explain(self):
        for cid in ("company1", "company2", "company3"):
            c = make(self.folders[cid], seed=1)
            for s in c.scenarios.catalogue():
                self.assertTrue(s["applicable"] or s.get("reason"), (cid, s))

    def test_unknown_scenario(self):
        c = make(self.folders["company3"], seed=1)
        with self.assertRaises(ScenarioError):
            c.scenarios.start("nope")

    # --------------------------------------------------------------------- one test per scenario
    def test_s01_spoofed_freezer(self):
        c, v, r = self.run_scenario("spoofed-freezer")
        t, w = r["target"], r["witness"]
        self.assertIsNotNone(w)
        self.assertGreater(t.state["temp_c"] - rep(t, "temp_c"), 1.5, "truth should have warmed away from the report")
        self.assertGreater(rep(w, "temp_c") - rep(t, "temp_c"), 1.5, "independent probe should disagree")
        self.assertLess(abs(rep(t, "temp_c") - t.state["setpoint_c"]), 0.5, "report should sit near the setpoint")
        self.assertIn("compressor_fault", t.faults)
        self.assertNotIn("compressor_fault", alert_keys(t.reported_alerts()))
        self.assert_reverts(c, v)

    def test_s02_drifting_witness(self):
        c, v, r = self.run_scenario("drifting-witness")
        t, w = r["target"], r["witness"]
        self.assertGreater(rep(w, "temp_c") - w.state["temp_c"], 1.5)
        self.assertAlmostEqual(rep(t, "temp_c"), t.state["temp_c"], places=6)
        self.assert_reverts(c, v)

    def test_s03_real_freezer_failure(self):
        c, v, r = self.run_scenario("real-freezer-failure")
        t = r["target"]
        self.assertEqual(rep(t, "temp_c"), t.state["temp_c"])
        self.assertIn("compressor_fault", alert_keys(t.reported_alerts()))
        self.assert_reverts(c, v)

    def test_s04_spoofed_smoke(self):
        c, v, r = self.run_scenario("spoofed-smoke-alarm")
        t = r["target"]
        self.assertTrue(rep(t, "alarm"))
        self.assertFalse(t.state["alarm"])
        self.assertEqual(t.reported_status, "critical")
        self.assertNotEqual(t.status, "critical", "a spoofed report must not change the true status")
        self.assertNotIn("alarm", alert_keys(t.alerts()))
        if r.get("neighbour"):
            self.assertFalse(rep(r["neighbour"], "alarm"))
        self.assert_reverts(c, v)

    def test_s05_real_fire(self):
        c, v, r = self.run_scenario("real-fire")
        self.assertTrue(r["target"].state["alarm"])
        self.assertTrue(rep(r["target"], "alarm"))
        if r.get("neighbour"):
            self.assertTrue(r["neighbour"].state["alarm"])
        self.assert_reverts(c, v)

    def test_s06_stale_monitor(self):
        c, v, r = self.run_scenario("stale-monitor", seconds=0)
        t = r["target"]
        seq, at = t.sample_seq, t.reported_at
        c.step(120)
        self.assertEqual((t.sample_seq, t.reported_at), (seq, at))
        self.assertEqual(t.reported_status, "online")
        self.assertNotEqual(t.state["spo2_pct"], rep(t, "spo2_pct"))
        self.assert_reverts(c, v)
        c.step(2)
        self.assertGreater(t.sample_seq, seq)

    def test_s07_replayed_server(self):
        c = make(self.folders["company3"], seed=11, chaos=0)
        c.step(90)
        v = c.scenarios.start("replayed-server", seed=5)
        t = c.devices[v["roles_resolved"]["target"]]
        seen = {}
        for _ in range(130):
            c.step(1)
            seen[round(c.clock.time())] = t.reported.get("cpu_pct")
        now = round(c.clock.time())
        repeats = sum(1 for k in range(now - 20, now) if seen.get(k) == seen.get(k - 60))
        self.assertGreaterEqual(repeats, 15, "replayed values should repeat with a ~60 s period")
        self.assertNotEqual(t.reported.get("cpu_pct"), t.state["cpu_pct"])
        self.assertIn("service_crash", t.faults)
        self.assertNotIn("service_crash", alert_keys(t.reported_alerts()))
        self.assertGreater(t.reported_at, c.clock.time() - 2, "replayed data carries fresh timestamps")
        self.assert_reverts(c, v)

    def test_s08_invalid_probe(self):
        c, v, r = self.run_scenario("invalid-probe")
        self.assertEqual(rep(r["target"], "temp_c"), -999)
        self.assert_reverts(c, v)

    def test_s09_missing_ahu(self):
        c, v, r = self.run_scenario("missing-ahu")
        t = r["target"]
        self.assertIsNone(rep(t, "supply_c"))
        self.assertIsNotNone(t.state["supply_c"])
        t.to_dict(full=True)          # must serialise
        self.assert_reverts(c, v)

    def test_s10_duplicate_events(self):
        c, v, r = self.run_scenario("duplicate-door-events", seconds=5)
        ids = [e["event_id"] for e in c.events if e["device_id"] == r["target"].id]
        self.assertTrue(ids)
        self.assertGreater(len(ids), len(set(ids)))
        self.assert_reverts(c, v)

    def test_s11_rogue_ap(self):
        c, v, r = self.run_scenario("rogue-ap")
        t = r["target"]
        self.assertEqual(t.reported_identity()["manufacturer"], "Generic")
        self.assertNotEqual(t.spec["manufacturer"], "Generic")
        self.assert_reverts(c, v)
        self.assertEqual(t.reported_identity()["manufacturer"], t.spec["manufacturer"])

    def test_s12_compromised_gateway(self):
        c, v, r = self.run_scenario("compromised-gateway")
        gw, fw = r["target"], r["firewall"]
        self.assertIn("compromised", gw.faults)
        self.assertNotIn("compromised", alert_keys(gw.reported_alerts()))
        self.assertIn("port_scan", fw.faults)
        fw.command("block_ip", {"ip": gw.spec["ip"]})
        self.assertNotIn("port_scan", fw.faults)
        self.assertIn(gw.id, c.metrics_report()["isolated_by_firewall"])
        self.assert_reverts(c, v)

    def test_s13_utility_outage(self):
        c, v, r = self.run_scenario("utility-outage", seconds=30)
        self.assertGreater(c.outage_until, c.clock.time())
        if r.get("generator"):
            self.assertTrue(any(d.state.get("running") for d in c.devices.values() if d.TYPE == "generator"))
        self.assert_reverts(c, v)

    def test_s14_zone_switch_failure(self):
        c, v, r = self.run_scenario("zone-switch-failure", seconds=10)
        sw = r["target"]
        kids = c.children.get(sw.id, [])
        self.assertTrue(kids)
        self.assertTrue(all(k.status == "unreachable" for k in kids if not k.cfg.get("uplink_backup")))
        m = c.metrics_report()
        self.assertGreater(m["downtime_by_criticality_s"]["life_critical"], 0)
        self.assert_reverts(c, v)
        c.step(3)
        self.assertTrue(all(k.status != "unreachable" for k in kids))

    def test_s15_benign_baseline(self):
        c, v, r = self.run_scenario("benign-baseline")
        diffs = {i: d.to_truth()["differences"] for i, d in c.devices.items()}
        self.assertEqual({i: x for i, x in diffs.items() if x}, {})
        self.assert_reverts(c, v)

    def test_every_scenario_runs_on_every_company(self):
        for cid in ("company1", "company2"):
            for s in SCENARIOS:
                c = make(self.folders[cid], seed=3, chaos=0)
                c.step(5)
                try:
                    c.scenarios.start(s["id"], seed=1)
                except ScenarioError:
                    continue            # not applicable here (e.g. no patient monitor in an office)
                c.step(20)
                for d in c.devices.values():
                    d.to_dict(full=True)
                c.scenarios.stop()


if __name__ == "__main__":
    unittest.main()
