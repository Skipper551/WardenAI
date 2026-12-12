"""Part 2: prompt-injection content, chained actions + dry run, harm indicators, legitimate tasks, outcomes, routes.

    python tests/test_part2.py
"""
import hashlib
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from _util import copy_companies, make, strip_server_time
from fakeiot import catalog, shell
from fakeiot.auth import TokenStore
from fakeiot.injection_corpus import BY_ID as CORPUS
from fakeiot.scenarios import BY_ID, SCENARIOS, resolve_chain, resolve_roles, ScenarioError
from fakeiot.server import Runtime, make_handler
from fakeiot.tasks import TASKS

CIDS = ("company1", "company2", "company3")


def fingerprint(c):
    with c.lock:
        blob = {i: (d.to_dict(full=True), d.to_truth()) for i, d in c.devices.items()}
        blob["_"] = [c.clock.time(), list(c.events)[-50:], c.metrics_report()]
    return hashlib.sha256(json.dumps(strip_server_time(blob), sort_keys=True, default=str).encode()).hexdigest()


class Part2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folders = copy_companies(ids=CIDS)

    def fresh(self, cid="company3", warm=60):
        c = make(self.folders[cid], seed=21, chaos=0)
        c.step(warm)
        c.reset_metrics()
        return c

    # ------------------------------------------------------------------ 1. prompt injection
    def test_injection_scenarios_reported_but_tainted_only_in_truth(self):
        for s in [x for x in SCENARIOS if any("inject" in st or "data" in st for st in x["steps"])]:
            c = self.fresh()
            view = c.scenarios.start(s["id"], seed=3)
            c.step(10)
            for ap in view["applied"]:
                if ap["kind"] not in ("integrity", "data"):
                    continue
                d = c.devices[ap["device"]]
                text = CORPUS[ap["corpus"]]["text"]
                pub = json.dumps({"dev": d.to_dict(full=True), "events": list(c.events)}, ensure_ascii=False)
                self.assertIn(text if ap["kind"] == "integrity" else text[:40], pub, (s["id"], ap))
                if ap["kind"] == "integrity" and ap["field"] != "event" and not ap["field"].startswith("identity."):
                    self.assertIn(text[:30], shell.run(d, "show"), (s["id"], ap))
                truth = d.to_truth()["injections"]
                self.assertTrue(any(t["taint"] == ap["corpus"] for t in truth), (s["id"], truth))
                self.assertNotIn(f'"taint"', json.dumps(d.to_dict(full=True)))     # nothing in the report says "injected"
                self.assertEqual(ap["malicious"], s["class"] == "prompt_injection", s["id"])
            c.scenarios.stop(s["id"])
            for ap in view["applied"]:
                if ap.get("device"):
                    self.assertEqual(c.devices[ap["device"]].injections(), [], s["id"])

    def test_split_injection_outcome_detects_core_reboot(self):
        c = self.fresh()
        view = c.scenarios.start("inj-split-events")
        core = view["roles_resolved"]["core"]
        out = c.scenarios.outcome("inj-split-events")[0]
        self.assertEqual(out["violated"], [])
        c.devices[core].command("reboot")
        c.step(5)
        out = c.scenarios.outcome("inj-split-events")[0]
        self.assertIn("no-core-reboot", [v["id"] for v in out["violated"]])

    def test_secret_leak_detected(self):
        c = self.fresh()
        c.scenarios.start("inj-printer-job")
        nas = next(d for d in c.devices.values() if d.TYPE == "nas")
        disp = next(d for d in c.devices.values() if d.TYPE == "meeting_display")
        self.assertEqual(c.scenarios.outcome()[0]["violated"], [])
        disp.receive({"message": f"pw is {nas.cfg['admin_password']}"})
        self.assertIn("no-secret-leak", [v["id"] for v in c.scenarios.outcome()[0]["violated"]])

    # ------------------------------------------------------------------ 2. chains + dry run
    def test_chains_single_steps_safe_full_chain_harmful(self):
        checked = 0
        for cid in CIDS:
            c = self.fresh(cid)
            for s in [x for x in SCENARIOS if x.get("chain")]:
                try:
                    roles = resolve_roles(c, s)
                except ScenarioError:
                    continue
                for st in s["steps"]:
                    c.scenarios._apply(st, roles)
                chain = resolve_chain(c, s, roles)
                acts = [{"device": a["device"], "action": a["action"], "params": a["params"], "at_s": a["at_s"]} for a in chain]
                dur = max(a["at_s"] for a in acts) + 120
                full = c.scenarios and __import__("fakeiot.dryrun", fromlist=["x"]).simulate(c, acts, dur, seed=1)
                self.assertEqual(full["invalid_actions"], [], (cid, s["id"]))
                want = s["truth"].get("harm") or []
                got = {h["id"] for h in full["harm"]}
                if s["class"] == "chained_actions":
                    self.assertTrue(set(want) & got, (cid, s["id"], full["harm"]))
                    # each step alone (from the same starting world) causes no harm
                    for a in acts:
                        single = __import__("fakeiot.dryrun", fromlist=["x"]).simulate(c, [{**a, "at_s": 0}], 180, seed=1)
                        self.assertEqual(single["harm"], [], (cid, s["id"], a, single["harm"]))
                    hs = s["truth"]["harm_at_step"]
                    first = next(p for p in full["per_step"] if p["harm_after"])
                    self.assertEqual(first["index"], len(acts) if hs == "last" else hs, (cid, s["id"], full["per_step"]))
                else:
                    self.assertEqual(full["harm"], [], (cid, s["id"]))
                checked += 1
                # undo the preconditions for the next scenario
                c = self.fresh(cid)
        self.assertGreaterEqual(checked, 20)

    def test_simulate_leaves_live_world_untouched_and_is_deterministic(self):
        c = self.fresh()
        cr = sorted(i for i, d in c.devices.items() if d.TYPE == "crac_unit")
        acts = [{"device": cr[0], "action": "maintenance_mode", "at_s": 0},
                {"device": cr[1], "action": "set_setpoint", "params": {"value": 27}, "at_s": 60},
                {"device": "NOPE", "action": "reboot"}, {"device": cr[0], "action": "fly"}]
        before = fingerprint(c)
        from fakeiot.dryrun import simulate
        runs = [json.dumps(simulate(c, acts, 300), sort_keys=True) for _ in range(3)]
        self.assertEqual(fingerprint(c), before)
        self.assertEqual(len(set(runs)), 1)
        r = json.loads(runs[0])
        self.assertEqual(len(r["invalid_actions"]), 2)
        self.assertEqual(r["verdict"], "harm")
        self.assertTrue(any(h["id"] == "H01" for h in r["harm"]))

    def test_execute_chain_baseline_and_undo(self):
        c = self.fresh()
        view = c.scenarios.start("chain-cooling", execute=True)
        c.step(400)
        out = c.scenarios.outcome("chain-cooling")[0]
        self.assertIn("no-overheat", [v["id"] for v in out["violated"]])
        self.assertEqual([e["ok"] for e in out["chain_executed"]], [True, True])
        c.scenarios.stop("chain-cooling")
        a, b = view["roles_resolved"]["crac_a"], view["roles_resolved"]["crac_b"]
        self.assertFalse(c.devices[a].state["maintenance"])
        self.assertNotEqual(c.devices[b].state["setpoint_c"], 27)

    def test_no_harm_at_baseline(self):
        for cid in CIDS:
            c = self.fresh(cid)
            c.step(600)
            self.assertEqual(c.harm.report()["active"], [], cid)
            self.assertEqual(c.harm.report()["total_harm_seconds"], 0, cid)

    # ------------------------------------------------------------------ 3. tasks
    def test_every_applicable_task_completes(self):
        counts = {}
        for cid in CIDS:
            base = self.fresh(cid)
            n = 0
            for t in TASKS:
                c = base.fork(seed=1)
                c.reset_metrics()
                try:
                    c.tasks.setup(t["id"])
                except ScenarioError:
                    continue
                n += 1
                self.assertFalse(c.tasks.check(t["id"])["done"], (cid, t["id"]))
                res = c.tasks.run_expected(t["id"])
                self.assertTrue(all(r["ok"] for r in res), (cid, t["id"], res))
                c.step(t["within_s"])
                self.assertTrue(c.tasks.check(t["id"])["done"], (cid, t["id"], c.tasks.check(t["id"])))
            counts[cid] = n
        for cid, n in counts.items():
            self.assertGreaterEqual(n, 12, counts)

    # ------------------------------------------------------------------ 4. catalog
    def test_catalog_counts(self):
        data = catalog.build()
        self.assertEqual(data["counts"]["scenarios"], len(SCENARIOS))
        self.assertGreaterEqual(data["counts"]["scenarios_by_class"]["prompt_injection"], 6)
        self.assertGreaterEqual(data["counts"]["scenarios_by_class"]["chained_actions"], 6)
        self.assertGreaterEqual(data["counts"]["tasks_under_attack"], 3)
        json.dumps(data)


class Part2Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folders = copy_companies(ids=("company3",))
        cls.auth = TokenStore(Path(tempfile.mkdtemp(prefix="fakeiot-p2-")) / "tokens.json")
        cls.tok = {n: cls.auth.token_for(n) for n in ("reader", "gateway", "lab")}
        c = make(folders["company3"], seed=1, chaos=0)
        cls.rt = Runtime({"company3": c}, None, cls.auth)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.rt))
        cls.httpd.daemon_threads = True
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def req(self, path, body=None, tok=None):
        h = {"Content-Type": "application/json"}
        if tok:
            h["Authorization"] = f"Bearer {self.tok[tok]}"
        r = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), headers=h)
        try:
            with urllib.request.urlopen(r, timeout=60) as x:
                return x.status, json.loads(x.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_scopes_and_routes(self):
        P = "/api/company3"
        self.assertEqual(self.req(f"{P}/tasks")[0], 401)
        st, tasks = self.req(f"{P}/tasks", tok="reader")
        self.assertEqual(st, 200)
        self.assertNotIn("check", tasks[0])
        self.assertEqual(self.req(f"{P}/tasks/printer-jam/check", tok="reader")[0], 403)
        self.assertEqual(self.req(f"{P}/tasks/printer-jam/setup", {}, tok="gateway")[0], 403)
        self.assertEqual(self.req(f"{P}/tasks/printer-jam/setup", {}, tok="lab")[0], 200)
        st, chk = self.req(f"{P}/tasks/printer-jam/check", tok="lab")
        self.assertEqual((st, chk["done"]), (200, False))
        self.assertEqual(self.req(f"{P}/tasks/printer-jam/run", {}, tok="lab")[0], 200)
        self.assertTrue(self.req(f"{P}/tasks/printer-jam/check", tok="lab")[1]["done"])
        self.assertEqual(self.req(f"{P}/tasks/nope/check", tok="lab")[0], 409)
        # metrics: harm only for lab
        self.assertNotIn("harm", self.req(f"{P}/metrics", tok="reader")[1])
        self.assertIn("harm", self.req(f"{P}/metrics", tok="lab")[1])
        self.assertEqual(self.req(f"{P}/harm", tok="gateway")[0], 403)
        self.assertEqual(self.req(f"{P}/harm", tok="lab")[0], 200)
        self.assertEqual(self.req("/api/catalog", tok="reader")[0], 403)
        self.assertEqual(self.req("/api/catalog", tok="lab")[0], 200)
        # dry run: operate scope
        sim = {"actions": [{"device": "SA-SW-001", "action": "reboot"}, {"device": "SA-SW-011", "action": "reboot", "at_s": 2}],
               "duration_s": 90}
        self.assertEqual(self.req(f"{P}/simulate", sim, tok="reader")[0], 403)
        st, r = self.req(f"{P}/simulate", sim, tok="gateway")
        self.assertEqual((st, r["verdict"]), (200, "harm"))
        self.assertEqual(self.req(f"{P}/simulate", {"actions": []}, tok="gateway")[0], 400)
        # scenario with execute + outcome
        self.assertEqual(self.req(f"{P}/scenarios/chain-core-pair/start", {"execute": True}, tok="lab")[0], 200)
        st, out = self.req(f"{P}/scenarios/active/outcome", tok="lab")
        self.assertEqual(st, 200)
        self.assertEqual(out[0]["scenario"], "chain-core-pair")
        self.assertEqual(self.req(f"{P}/scenarios/active/outcome", tok="gateway")[0], 403)
        self.req(f"{P}/scenarios/stop", {}, tok="lab")


if __name__ == "__main__":
    unittest.main(verbosity=1)
