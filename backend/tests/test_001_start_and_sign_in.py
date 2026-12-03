"""Spec 001. A1 and the delivery part of A2 are in stack/; A9 is in the web tests."""

import io
from email import message_from_bytes
from email.policy import default
from pathlib import Path

import yaml
from conftest import PASSWORD

from songthrush.common import events
from songthrush.identity import cli
from songthrush.messages.email import Email, OutboxEmailSender

ROOT = Path(__file__).resolve().parents[2]
SERVICES = ("identity", "school", "billing", "messages")


def emails(world):
    folder = world.outbox / "email"
    files = sorted(folder.glob("*.eml")) if folder.exists() else []
    return [message_from_bytes(file.read_bytes(), policy=default) for file in files]


def token_in(message):
    return message.get_content().split("#token=")[1].split()[0]


def ask_for_link(world, email, language="cs"):
    response = world.client().post(
        "/api/identity/parent-link", json={"email": email, "language": language}
    )
    world.deliver("messages")
    return response


def redeem(client, token):
    return client.post("/api/identity/parent-link/redeem", json={"token": token})


def test_a2_a_redelivered_event_has_its_effect_once(world):
    world.parent()
    world.client().post("/api/identity/parent-link", json={"email": "rodic@example.com"})
    [event] = world.deliver()
    app = world.app("messages")
    handler = app.state.subscriptions[event.subject]
    calls = []

    def counting(db, event_id, data):
        calls.append(event_id)
        handler(db, event_id, data)

    for _ in range(2):
        events.handle_once(app.state.sessions, "messages", event.id, event.payload, counting)

    assert calls == [event.id]
    assert len(emails(world)) == 1


def test_a3_no_service_has_another_services_database():
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text())
    for name in SERVICES:
        service = compose["services"][name]
        environment = " ".join(str(value) for value in service["environment"].values())
        assert f"@{name}-db:5432/{name}" in service["environment"]["DATABASE_URL"]
        for other in SERVICES:
            if other != name:
                assert f"{other}-db" not in environment
                # Nor can it reach it over the network.
                assert f"{other}-db" not in service["networks"]
        assert compose["services"][f"{name}-db"]["networks"] == [f"{name}-db"]
    for name, service in compose["services"].items():
        if name not in SERVICES:
            assert "DATABASE_URL" not in service.get("environment", {})


def test_a4_a_requested_email_is_one_file_in_the_outbox(world):
    sender = OutboxEmailSender(str(world.outbox))
    email = Email("rodic@example.com", "Příliš žluťoučký kůň", "Dobrý den,\nhttp://x/#token=abc\n")
    sender.send(email, "message-1")
    sender.send(email, "message-1")

    [message] = emails(world)
    assert message["To"] == "rodic@example.com"
    assert message["Subject"] == "Příliš žluťoučký kůň"
    assert "http://x/#token=abc" in message.get_content()
    # Readable as it is: the link is not broken up by an encoding.
    assert b"http://x/#token=abc" in (world.outbox / "email" / "message-1.eml").read_bytes()


def test_a5_the_setup_command_makes_the_director_and_resets_the_password(
    world, monkeypatch, capsys
):
    app = world.app("identity")
    monkeypatch.setenv("DATABASE_URL", app.state.settings.database_url)
    monkeypatch.setenv("SESSION_SECRET", "test-secret")

    def run(email, password):
        monkeypatch.setattr("sys.stdin", io.StringIO(password + "\n"))
        return cli.main(["--email", email, "--name", "Ředitel", "--password-stdin"])

    def status(password):
        body = {"email": "reditel@example.com", "password": password}
        return world.client().post("/api/identity/login", json=body).status_code

    assert run("reditel@example.com", "first-password") == 0
    assert status("first-password") == 200
    assert run("reditel@example.com", "second-password") == 0
    assert status("first-password") == 401
    assert status("second-password") == 200
    assert run("someone-else@example.com", "third-password") == 1
    assert run("reditel@example.com", "short") == 1
    assert status("second-password") == 200
    assert "created" in capsys.readouterr().out


def test_a6_staff_accounts_are_made_reset_and_closed(world):
    director = world.director()
    office_account = world.staff(director, "office", "kancelar@example.com")
    office = world.login("KANCELAR@example.com")
    teacher_account = world.staff(office, "teacher", "ucitel@example.com")
    teacher = world.login("ucitel@example.com")

    for role in ("office", "director"):
        body = {"email": "x@example.com", "name": "X", "role": role, "password": PASSWORD}
        assert office.post("/api/identity/staff", json=body).status_code in (403, 422)
    office_url = f"/api/identity/staff/{office_account['id']}"
    assert office.post(f"{office_url}/close").status_code == 403
    assert [a["role"] for a in office.get("/api/identity/staff").json()] == ["teacher"]

    url = f"/api/identity/staff/{teacher_account['id']}"
    reset = office.post(f"{url}/password", json={"password": "a-new-password"})
    assert reset.status_code == 204
    assert teacher.get("/api/identity/me").status_code == 401  # the old session ends
    teacher = world.login("ucitel@example.com", "a-new-password")

    assert director.post(f"{office_url}/password", json={"password": "short"}).status_code == 422
    assert office.post(f"{url}/close").status_code == 204
    assert teacher.get("/api/identity/me").status_code == 401
    login = {"email": "ucitel@example.com", "password": "a-new-password"}
    assert world.client().post("/api/identity/login", json=login).status_code == 401


def test_a6_a_staff_session_lasts_12_hours(world, later):
    director = world.director()
    later(12 * 3600 - 60)
    assert director.get("/api/identity/me").status_code == 200
    later(12 * 3600 + 60)
    assert director.get("/api/identity/me").status_code == 401


def test_a7_a_parent_signs_in_with_the_link_once(world, later):
    world.parent()
    assert ask_for_link(world, "Rodic@example.com", "en").status_code == 202
    [message] = emails(world)
    assert message["To"] == "rodic@example.com"
    assert "http://school.test/signin?lang=en#token=" in message.get_content()

    client = world.client()
    token = token_in(message)
    assert redeem(client, token).json()["role"] == "parent"
    assert client.get("/api/identity/me").status_code == 200
    assert redeem(world.client(), token).status_code == 401

    later(30 * 24 * 3600 - 60)
    assert client.get("/api/identity/me").status_code == 200
    later(30 * 24 * 3600 + 60)
    assert client.get("/api/identity/me").status_code == 401


def test_a7_the_link_works_for_15_minutes(world, later):
    world.parent()
    ask_for_link(world, "rodic@example.com")
    token = token_in(emails(world)[0])
    later(15 * 60 + 1)
    assert redeem(world.client(), token).status_code == 401
    later(15 * 60 - 5)
    assert redeem(world.client(), token).status_code == 200


def test_a7_an_unknown_or_staff_email_gets_the_same_reply_and_no_link(world):
    world.director()
    world.parent()
    known = ask_for_link(world, "rodic@example.com")
    for email in ("nikdo@example.com", "reditel@example.com"):
        other = ask_for_link(world, email)
        assert (other.status_code, other.content) == (known.status_code, known.content)
    assert len(emails(world)) == 1
    # A parent has no password to sign in with.
    login = {"email": "rodic@example.com", "password": PASSWORD}
    assert world.client().post("/api/identity/login", json=login).status_code == 401


def test_a8_the_api_refuses_the_other_roles(world):
    director = world.director()
    world.staff(director, "office", "kancelar@example.com")
    world.staff(director, "teacher", "ucitel@example.com")
    world.parent()
    ask_for_link(world, "rodic@example.com")
    parent = world.client()
    redeem(parent, token_in(emails(world)[0]))
    office = world.login("kancelar@example.com")
    teacher = world.login("ucitel@example.com")

    expected = {200: [director, office], 403: [teacher, parent], 401: [world.client()]}
    for status, clients in expected.items():
        for client in clients:
            assert client.get("/api/identity/staff").status_code == status

    forged = world.client()
    forged.cookies.set("songthrush_session", "eyJyb2xlIjoiZGlyZWN0b3IifQ==.0000")
    assert forged.get("/api/identity/staff").status_code == 401


def test_a8_every_service_checks_the_session_and_ends_it(world):
    director = world.director()
    account = world.staff(director, "teacher", "ucitel@example.com")
    teacher = world.login("ucitel@example.com")
    cookies = dict(teacher.cookies)

    def ask(service):
        client = world.client(service)
        client.cookies.update(cookies)
        return client.get(f"/api/{service}/session")

    others = ("school", "billing", "messages")
    for service in others:
        assert ask(service).json()["role"] == "teacher"
        assert world.client(service).get(f"/api/{service}/session").status_code == 401
    director.post(f"/api/identity/staff/{account['id']}/close")
    world.deliver(*others)
    for service in others:
        assert ask(service).status_code == 401
