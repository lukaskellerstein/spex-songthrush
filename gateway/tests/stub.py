"""Plays identity, the other services and web behind the gateway under test.

`/internal/auth` turns the cookie `st_session=<x>` into the token `token-for-<x>`
(`boom` makes it fail). Every other path echoes what arrived; `/die` hangs up and
`/slow` outlasts the gateway's read timeout.
"""

import json
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/die":
            self.close_connection = True
            return
        if self.path == "/slow":
            time.sleep(5)
        token = None
        if self.path == "/internal/auth":
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("st_session")
            if cookie and cookie.value == "boom":
                self.send_error(500)
                return
            token = f"token-for-{cookie.value}" if cookie else ""
        body = json.dumps(
            {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}}
        ).encode()
        self.send_response(200)
        if token is not None:
            self.send_header("X-Internal-Token", token)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET


if __name__ == "__main__":
    for port in (8000, 8080):
        server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Event().wait()
