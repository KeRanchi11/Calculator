"""Integration tests for the calculator Web UI HTTP server and JSON API."""

import concurrent.futures
import contextlib
import http.client
import io
import json
import threading
import unittest

from calculator.engine import CalculatorEngine
from calculator.web_ui import MAX_BODY_BYTES, create_server, run_web_ui


class TestWebUI(unittest.TestCase):
    def setUp(self) -> None:
        self.server = create_server(CalculatorEngine(), port=0, quiet=True)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def _request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.getheaders()}
            return resp.status, resp_headers, data
        finally:
            conn.close()

    def _post_json(self, path: str, payload: object) -> tuple[int, dict[str, str], dict]:
        raw = json.dumps(payload).encode("utf-8")
        status, headers, data = self._request(
            "POST",
            path,
            body=raw,
            headers={"Content-Type": "application/json"},
        )
        return status, headers, json.loads(data.decode("utf-8"))

    def test_static_assets_and_security_headers(self) -> None:
        for path, expected_ctype, snippet in (
            ("/", "text/html", 'id="expression-input"'),
            ("/index.html", "text/html", 'dir="ltr"'),
            ("/styles.css", "text/css", ".keypad"),
            ("/app.js", "application/javascript", "/api/evaluate"),
        ):
            with self.subTest(path=path):
                status, headers, data = self._request("GET", path)
                self.assertEqual(status, 200)
                self.assertIn(expected_ctype, headers["content-type"])
                self.assertEqual(headers["x-content-type-options"], "nosniff")
                self.assertEqual(headers["x-frame-options"], "DENY")
                self.assertEqual(headers["referrer-policy"], "no-referrer")
                self.assertIn("default-src 'self'", headers["content-security-policy"])
                self.assertIn(snippet, data.decode("utf-8"))

    def test_path_traversal_and_missing_routes_return_404(self) -> None:
        for path in (
            "/../operations.py",
            "/%2e%2e/engine.py",
            "/static/../cli.py",
            "/unknown-page",
            "/api/unknown",
        ):
            with self.subTest(path=path):
                status, _, data = self._request("GET", path)
                self.assertEqual(status, 404)
                self.assertIn("error", json.loads(data.decode("utf-8")))

        status_post, _, _ = self._request("POST", "/api/unknown", body=b"{}")
        self.assertEqual(status_post, 404)

    def test_evaluate_history_ans_clear_and_reset(self) -> None:
        status, _, initial = self._request("GET", "/api/history")
        self.assertEqual(status, 200)
        initial_json = json.loads(initial.decode("utf-8"))
        self.assertEqual(initial_json, {"precision": 28, "last_result": None, "history": []})

        st1, _, res1 = self._post_json("/api/evaluate", {"expression": "0.1 + 0.2"})
        self.assertEqual(st1, 200)
        self.assertEqual(res1["result"], "0.3")
        self.assertEqual(res1["last_result"], "0.3")
        self.assertEqual(len(res1["history"]), 1)

        st2, _, res2 = self._post_json("/api/evaluate", {"expression": "ans * 10"})
        self.assertEqual(st2, 200)
        self.assertEqual(res2["result"], "3")
        self.assertEqual(res2["last_result"], "3")
        self.assertEqual(len(res2["history"]), 2)

        st_prec, _, res_prec = self._post_json("/api/evaluate", {"expression": "1 / 3", "precision": 6})
        self.assertEqual(st_prec, 200)
        self.assertEqual(res_prec["precision"], 6)
        self.assertEqual(res_prec["result"], "0.333333")

        st_clear, _, cleared = self._post_json("/api/clear", {})
        self.assertEqual(st_clear, 200)
        self.assertEqual(cleared["status"], "cleared")
        self.assertEqual(cleared["history"], [])
        self.assertEqual(cleared["last_result"], "0.333333")

        st_reset, _, reset_data = self._post_json("/api/reset", {})
        self.assertEqual(st_reset, 200)
        self.assertEqual(reset_data["status"], "reset")
        self.assertEqual(reset_data["history"], [])
        self.assertIsNone(reset_data["last_result"])

    def test_evaluate_calculator_and_validation_errors(self) -> None:
        st_div0, _, err_div0 = self._post_json("/api/evaluate", {"expression": "5 / 0"})
        self.assertEqual(st_div0, 400)
        self.assertIn("Division by zero", err_div0["error"])

        st_bad_expr, _, err_expr = self._post_json("/api/evaluate", {"expression": 123})
        self.assertEqual(st_bad_expr, 400)
        self.assertIn("expression", err_expr["error"])

        for bad_prec in (0, 101, True, "abc"):
            st_prec, _, err_prec = self._post_json(
                "/api/evaluate",
                {"expression": "1 + 1", "precision": bad_prec},
            )
            self.assertEqual(st_prec, 400)
            self.assertIn("Precision", err_prec["error"])

        st_bad_json, _, _ = self._request(
            "POST",
            "/api/evaluate",
            body=b"{not-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_bad_json, 400)

        st_list_json, _, _ = self._post_json("/api/evaluate", ["1+1"])
        self.assertEqual(st_list_json, 400)

        st_neg_len, _, _ = self._request(
            "POST",
            "/api/evaluate",
            headers={"Content-Length": "-5"},
        )
        self.assertEqual(st_neg_len, 400)

        oversized = json.dumps({"expression": "1+" * (MAX_BODY_BYTES // 2 + 50)}).encode("utf-8")
        st_large, _, err_large = self._request(
            "POST",
            "/api/evaluate",
            body=oversized,
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(st_large, 413)
        self.assertIn("exceeds", err_large.decode("utf-8"))

    def test_method_not_allowed_returns_405(self) -> None:
        for method, path, expected_allow in (
            ("GET", "/api/evaluate", "POST"),
            ("GET", "/api/clear", "POST"),
            ("GET", "/api/reset", "POST"),
            ("POST", "/api/history", "GET"),
            ("POST", "/", "GET"),
            ("PUT", "/api/evaluate", "POST"),
            ("DELETE", "/api/history", "GET"),
        ):
            with self.subTest(method=method, path=path):
                status, headers, _ = self._request(method, path, body=b"{}" if method != "GET" else None)
                self.assertEqual(status, 405)
                self.assertEqual(headers.get("allow"), expected_allow)

    def test_concurrent_evaluations_are_thread_safe(self) -> None:
        def worker(n: int) -> str:
            status, _, data = self._post_json("/api/evaluate", {"expression": f"{n} * 2 + 1"})
            self.assertEqual(status, 200)
            return data["result"]

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(worker, range(1, 25)))

        self.assertEqual(results, [str(n * 2 + 1) for n in range(1, 25)])
        status, _, snapshot_raw = self._request("GET", "/api/history")
        self.assertEqual(status, 200)
        snapshot = json.loads(snapshot_raw.decode("utf-8"))
        self.assertEqual(len(snapshot["history"]), 24)

    def test_run_web_ui_validates_port(self) -> None:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(run_web_ui(port=-1, open_browser=False, quiet=True), 2)
            self.assertEqual(run_web_ui(port=70000, open_browser=False, quiet=True), 2)
        self.assertIn("Port must be an integer", err.getvalue())


if __name__ == "__main__":
    unittest.main()
