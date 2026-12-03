"""Spec 001 against the whole system, in a throwaway compose project. Needs Docker."""

import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

pytestmark = [pytest.mark.stack, pytest.mark.timeout(600)]

ROOT = Path(__file__).resolve().parents[3]
PROJECT = "songthrush-spex-test"
PARTS = {"gateway", "web", "nats"} | {
    f"{name}{suffix}"
    for name in ("identity", "school", "billing", "messages")
    for suffix in ("", "-db")
}


class Stack:
    def __init__(self, port, outbox):
        self.url = f"http://127.0.0.1:{port}"
        self.outbox = outbox
        self.env = {**os.environ, "SONGTHRUSH_PORT": str(port), "OUTBOX_DIR": str(outbox)}

    def compose(self, *args, stdin=None):
        result = subprocess.run(
            ["docker", "compose", "-p", PROJECT, *args],
            cwd=ROOT,
            env=self.env,
            input=stdin,
            capture_output=True,
            text=True,
            timeout=480,
        )
        assert result.returncode == 0, result.stderr[-4000:]
        return result.stdout

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=10) as response:
            return response.status, response.read().decode()

    def post(self, path, body):
        request = urllib.request.Request(
            self.url + path,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    outbox = tmp_path_factory.mktemp("outbox")
    outbox.chmod(0o777)
    stack = Stack(port, outbox)
    try:
        # No .env file and no settings: what a clean checkout does.
        stack.compose("up", "--detach", "--build", "--wait", "--wait-timeout", "240")
        yield stack
    finally:
        stack.compose("down", "--volumes", "--remove-orphans", "--rmi", "local")


def test_a1_every_part_starts_and_reports_healthy_through_the_gateway(stack):
    lines = stack.compose("ps", "--format", "json").splitlines()
    health = {row["Service"]: row["Health"] for row in map(json.loads, lines)}
    assert health == {part: "healthy" for part in PARTS}

    assert stack.get("/gateway/health")[0] == 200
    assert stack.get("/web-health")[0] == 200
    assert '<div id="root">' in stack.get("/signin")[1]
    for service in ("identity", "school", "billing", "messages"):
        # Healthy means that its database and NATS answer too.
        status, body = stack.get(f"/api/{service}/health")
        assert status == 200
        assert json.loads(body) == {
            "service": service,
            "status": "ok",
            "database": "ok",
            "events": "ok",
        }


def test_a2_an_event_reaches_a_subscriber_that_was_down(stack):
    make_parent = (
        "from songthrush.common.config import Settings\n"
        "from songthrush.common.db import session_factory\n"
        "from songthrush.identity.accounts import create_parent\n"
        "with session_factory(Settings.from_env().database_url).begin() as db:\n"
        "    create_parent(db, 'rodic@example.com', 'Jana')\n"
    )
    stack.compose("exec", "-T", "identity", "python", "-", stdin=make_parent)
    folder = stack.outbox / "email"

    stack.compose("stop", "messages")
    assert stack.post("/api/identity/parent-link", {"email": "rodic@example.com"}) == 202
    time.sleep(3)
    assert not list(folder.glob("*.eml"))

    stack.compose("up", "--detach", "--wait", "messages")
    deadline = time.monotonic() + 30
    while not list(folder.glob("*.eml")) and time.monotonic() < deadline:
        time.sleep(0.5)
    time.sleep(2)
    assert len(list(folder.glob("*.eml"))) == 1
