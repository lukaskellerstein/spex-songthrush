"""Spec 001 against the whole system, in a throwaway compose project. Needs Docker."""

import json
import time

import pytest
from stacklib import running_stack

pytestmark = [pytest.mark.stack, pytest.mark.timeout(600)]

PARTS = {"gateway", "web", "nats", "backup"} | {
    f"{name}{suffix}"
    for name in ("identity", "school", "billing", "messages")
    for suffix in ("", "-db")
}


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    with running_stack(tmp_path_factory) as stack:
        yield stack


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
