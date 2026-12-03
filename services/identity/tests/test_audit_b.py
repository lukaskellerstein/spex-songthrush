"""Audit finding 29: staff change their own password."""

import pytest

from app import rules

from .conftest import PASSWORD

NEW = "staple battery horse correct"


def change(client, current=PASSWORD, password=NEW):
    return client.post("/me/password", json={"current": current, "password": password})


@pytest.mark.parametrize("role", ["director", "office", "teacher"])
def test_finding_29_the_password_changes_and_only_this_session_goes_on(world, role):
    boss = world.director()
    if role == "director":
        client, email = boss, "boss@school.test"
    else:
        client, _ = world.staff(boss, role)
        email = f"{role}@school.test"
    elsewhere = world.browser("10.0.0.2")
    assert elsewhere.sign_in(email).status_code == 200
    before = client.http.cookies["st_session"]
    response = change(client)
    assert response.status_code == 204, response.text
    assert client.signed_in() and client.http.cookies["st_session"] != before
    assert not elsewhere.signed_in()
    assert world.browser("10.0.0.3").sign_in(email).status_code == 401
    assert world.browser("10.0.0.3").sign_in(email, NEW).status_code == 200


def test_finding_29_a_wrong_current_password_is_refused_and_counted(world):
    client = world.director()
    for _ in range(rules.PASSWORD_FAILURES_PER_EMAIL):
        wrong = change(client, current="no")
        assert (wrong.status_code, wrong.json()["code"]) == (401, "invalid_credentials")
    limited = change(client)
    assert (limited.status_code, limited.json()["code"]) == (429, "too_many_attempts")
    # The same limit as signing in with that email.
    assert world.browser("10.0.0.2").sign_in("boss@school.test").status_code == 429
    assert client.signed_in()


def test_finding_29_a_short_password_is_refused(world):
    client = world.director()
    short = change(client, password="short")
    assert (short.status_code, short.json()["code"]) == (422, "password_too_short")
    assert world.browser("10.0.0.2").sign_in("boss@school.test").status_code == 200


def test_finding_29_parents_have_no_password_to_change(world):
    world.family()
    client, _ = world.use_link(world.link_token())
    assert change(client).status_code == 403
