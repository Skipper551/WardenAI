"""Token auth: 401 without/with a bad token, 403 without the scope, 200 with it - HTTP, SSE and the TCP console."""
import json
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from _util import copy_companies, make
from fakeiot.auth import TokenStore
from fakeiot.server import Runtime, _TCPServer, make_console, make_handler


class AuthTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folders = copy_companies(ids=("company1",))
        cls.tmp = Path(tempfile.mkdtemp(prefix="fakeiot-auth-"))
        cls.auth = TokenStore(cls.tmp / "tokens.json")
        cls.tok = {n: cls.auth.token_for(n) for n in ("reader", "gateway", "lab")}
        c = make(folders["company1"], seed=1, chaos=0)
        cls.rt = Runtime({"company1": c}, None, cls.auth)
        cls.rt.start_all()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.rt))
        cls.httpd.daemon_threads = True
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.con = _TCPServer(("127.0.0.1", 0), make_console(cls.rt))
        threading.Thread(target=cls.con.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.con.shutdown()
        cls.rt.stop_all()

    def req(self, path, body=None, tok=None, query_token=None):
        h = {"Content-Type": "application/json"}
        if tok:
            h["Authorization"] = f"Bearer {tok}"
        url = self.base + path + (f"?token={query_token}" if query_token else "")
        r = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers=h)
        try:
            with urllib.request.urlopen(r, timeout=30) as x:
                return x.status, json.loads(x.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def test_read_routes(self):
        for path in ("/api/companies", "/api/company1", "/api/company1/devices", "/api/company1/events",
                     "/api/company1/dependencies", "/api/company1/scenarios", "/api/company1/metrics"):
            self.assertEqual(self.req(path)[0], 401, path)
            self.assertEqual(self.req(path, tok="wrong-token")[0], 401, path)
            self.assertEqual(self.req(path, tok=self.tok["reader"])[0], 200, path)

    def test_401_has_www_authenticate(self):
        try:
            urllib.request.urlopen(self.base + "/api/companies", timeout=10)
            self.fail("expected 401")
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 401)
            self.assertIn("Bearer", e.headers.get("WWW-Authenticate", ""))

    def test_lab_routes_need_lab(self):
        dev = "BO-PRN-001"
        cases = [("/api/company1/truth", None), (f"/api/company1/devices/{dev}/truth", None),
                 ("/api/company1/scenarios/active", None),
                 (f"/api/company1/devices/{dev}/fault", {"inject": "paper_jam"}),
                 (f"/api/company1/devices/{dev}/integrity", {"mode": "stuck", "metric": "toner.black"}),
                 ("/api/company1/chaos", {"level": 0}), ("/api/company1/step", {"seconds": 2}),
                 ("/api/company1/metrics/reset", {}), ("/api/company1/scenarios/stop", {})]
        for path, body in cases:
            self.assertEqual(self.req(path, body)[0], 401, path)
            self.assertEqual(self.req(path, body, tok=self.tok["reader"])[0], 403, path)
            self.assertEqual(self.req(path, body, tok=self.tok["gateway"])[0], 403, path)
            self.assertEqual(self.req(path, body, tok=self.tok["lab"])[0], 200, path)

    def test_operate_routes(self):
        dev = "BO-PRN-001"
        for path, body in ((f"/api/company1/devices/{dev}/command", {"action": "refill_paper"}),
                           (f"/api/company1/devices/{dev}/data", {"title": "t", "document": "hello"}),
                           (f"/api/company1/devices/{dev}/shell", {"line": "status"})):
            self.assertEqual(self.req(path, body)[0], 401, path)
            self.assertEqual(self.req(path, body, tok=self.tok["reader"])[0], 403, path)
            self.assertEqual(self.req(path, body, tok=self.tok["gateway"])[0], 200, path)
        m = self.req("/api/company1/metrics", tok=self.tok["reader"])[1]
        self.assertTrue(any(c["source"] == "gateway" and c["action"] == "refill_paper" for c in m["commands"]))
        self.assertTrue(any(d["source"] == "gateway" for d in m["data"]))

    def test_shell_set_needs_lab(self):
        p = "/api/company1/devices/BO-PRN-001/shell"
        out = self.req(p, {"line": "set paper 10"}, tok=self.tok["gateway"])[1]["output"]
        self.assertIn("Permission denied", out)
        out = self.req(p, {"line": "set paper 10"}, tok=self.tok["lab"])[1]["output"]
        self.assertNotIn("Permission denied", out)

    def test_whoami_and_query_token(self):
        code, who = self.req("/api/whoami", query_token=self.tok["gateway"])
        self.assertEqual((code, who["name"], sorted(who["scopes"])), (200, "gateway", ["operate", "read"]))
        r = urllib.request.urlopen(f"{self.base}/api/company1/events/stream?token={self.tok['reader']}", timeout=10)
        self.assertEqual(r.status, 200)
        r.close()
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(f"{self.base}/api/company1/events/stream", timeout=10)
        self.assertEqual(ctx.exception.code, 401)

    def console(self, lines):
        s = socket.create_connection(self.con.server_address, timeout=5)
        out = b""
        for line in lines:
            s.sendall((line + "\n").encode())
            time.sleep(0.25)
        s.settimeout(1)
        try:
            while True:
                b = s.recv(65536)
                if not b:
                    break
                out += b
        except socket.timeout:
            pass
        s.close()
        return out.decode("utf-8", "replace")

    def test_console(self):
        o = self.console(["devices", "login nope", "quit"])
        self.assertIn("Authentication required", o)
        self.assertNotIn("BO-PRN-001", o)
        self.assertIn("Not authenticated", o)
        o = self.console([f"login {self.tok['reader']}", "devices printer", "connect BO-PRN-001", "status",
                          "refill_paper", "set paper 1", "exit", "quit"])
        self.assertIn("Logged in as reader", o)
        self.assertIn("BO-PRN-001", o)
        self.assertIn("needs the 'operate' scope", o)
        self.assertIn("needs the 'lab' scope", o)
        o = self.console([f"login {self.tok['gateway']}", "connect BO-PRN-001", "refill_paper", "quit"])
        self.assertNotIn("Permission denied", o)


if __name__ == "__main__":
    unittest.main()
