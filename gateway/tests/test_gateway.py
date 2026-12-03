"""Routing, the auth check and the gateway's own errors (AD-2, AD-3, AD-7)."""

import http.client
import json
import time
import unittest

GATEWAY = ("test-gateway-nginx", 8080)
SERVICES = ("identity", "school", "billing", "messages")


def call(path, method="GET", headers=None, body=None):
    """The path is sent exactly as written. Returns status, headers and parsed body."""
    connection = http.client.HTTPConnection(*GATEWAY, timeout=15)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        raw = response.read()
        return response.status, response.headers, json.loads(raw) if raw else None
    finally:
        connection.close()


class GatewayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        end = time.monotonic() + 30
        while True:
            try:
                if call("/")[0] == 200 and call("/api/identity/ready")[0] == 200:
                    return
            except (OSError, ValueError, http.client.HTTPException):
                pass
            if time.monotonic() > end:
                raise AssertionError("the gateway did not become ready")
            time.sleep(0.3)

    def assert_error(self, answer, status, code):
        got, _, body = answer
        self.assertEqual((got, body["code"]), (status, code))
        self.assertEqual(set(body), {"code", "message", "params"})

    def test_prefix_is_stripped_and_the_rest_goes_to_web(self):
        for service in SERVICES:
            status, _, body = call(f"/api/{service}/some/path?q=1")
            self.assertEqual((status, body["path"]), (200, "/some/path?q=1"), service)
        self.assertEqual(call("/signin/link")[2]["path"], "/signin/link")

    def test_a_forged_token_is_discarded(self):
        forged = {"X-Internal-Token": "forged", "x-internal-token": "forged2"}
        for service in SERVICES:
            received = call(f"/api/{service}/me", headers=forged)[2]["headers"]
            self.assertNotIn("x-internal-token", received, service)

    def test_the_session_decides_the_token_and_the_client_address(self):
        headers = {"Cookie": "st_session=abc", "X-Internal-Token": "forged", "X-Real-IP": "6.6.6.6"}
        received = call("/api/school/me", headers=headers)[2]["headers"]
        self.assertEqual(received["x-internal-token"], "token-for-abc")
        self.assertNotEqual(received["x-real-ip"], "6.6.6.6")

    def test_internal_paths_are_not_routed(self):
        paths = [f"/api/{service}/internal/auth" for service in SERVICES]
        paths += [
            "/api/identity/internal",
            "/api/identity//internal/auth",
            "/api/identity/%69nternal/auth",
            "/api/identity/internal%2Fauth",
            "/api/school/../identity/internal/auth",
            "/api/identity/x/../internal/auth",
        ]
        for path in paths:
            with self.subTest(path=path):
                self.assert_error(call(path), 404, "not_found")

    def test_unknown_api_paths(self):
        for path in ("/api", "/api/", "/api/nothing/x"):
            self.assert_error(call(path), 404, "not_found")

    def test_gateway_errors_have_the_error_shape(self):
        self.assert_error(call("/api/school/die"), 502, "service_unavailable")
        broken_auth = {"Cookie": "st_session=boom"}
        self.assert_error(call("/api/school/me", headers=broken_auth), 502, "service_unavailable")
        self.assert_error(call("/api/school/slow"), 504, "service_timeout")
        too_big = {"Content-Length": str(6 * 1024 * 1024)}
        self.assert_error(
            call("/api/school/upload", "POST", too_big), 413, "request_too_large"
        )

    def test_security_headers(self):
        for path in ("/", "/api/identity/me", "/api/nothing"):
            headers = call(path)[1]
            self.assertEqual(headers["X-Content-Type-Options"], "nosniff", path)
            self.assertEqual(headers["X-Frame-Options"], "DENY", path)
            self.assertEqual(headers["Referrer-Policy"], "no-referrer", path)
