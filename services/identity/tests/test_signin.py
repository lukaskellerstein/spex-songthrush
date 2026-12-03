"""Password and link sign-in, sessions, rate limits and request guards."""

import threading
from datetime import timedelta

from sqlalchemy import select, text

from app.config import Settings
from app.handlers import family_changed
from app.jobs import cleanup
from app.main import build_app
from app.models import LoginSession, RateEvent, SigninLink
from app.security import token_hash
from songthrush_common import clock, testing

from .conftest import PASSWORD, Browser


def code(response, status: int) -> str:
    assert response.status_code == status, response.text
    return response.json()["code"]


def rows(db, model) -> list:
    with db.session() as session:
        return list(session.scalars(select(model)))


# --- password ------------------------------------------------------------------------


def test_password_refusals_look_the_same(world, db):
    boss = world.director()
    _, teacher_id = world.staff(boss, "teacher")
    boss.post(f"/accounts/{teacher_id}/deactivate")
    world.family()
    bodies = [
        world.browser().sign_in("boss@school.test", "wrong password"),
        world.browser().sign_in("nobody@school.test"),
        world.browser().sign_in("teacher@school.test"),  # inactive
        world.browser().sign_in("jana@home.test"),  # parent
    ]
    assert {r.status_code for r in bodies} == {401}
    assert len({r.text for r in bodies}) == 1
    assert bodies[0].json()["code"] == "invalid_credentials"


def test_five_failures_block_the_email_for_15_minutes(world):
    world.director()
    for _ in range(5):
        assert world.browser("10.1.1.1").sign_in("boss@school.test", "wrong").status_code == 401
    blocked = world.browser("10.2.2.2").sign_in("BOSS@school.test", PASSWORD)
    assert code(blocked, 429) == "too_many_attempts"
    clock.set_now(clock.now() + timedelta(minutes=15, seconds=1))
    assert world.browser().sign_in("boss@school.test").status_code == 200


def test_thirty_failures_block_the_client_address(world):
    world.director()
    attacker = world.browser("10.6.6.6")
    for number in range(30):
        assert attacker.sign_in(f"u{number}@school.test", "wrong").status_code == 401
    assert code(attacker.sign_in("boss@school.test"), 429) == "too_many_attempts"
    assert world.browser("10.7.7.7").sign_in("boss@school.test").status_code == 200


def test_successful_sign_ins_are_not_counted(world):
    world.director()
    for _ in range(8):
        assert world.browser().sign_in("boss@school.test").status_code == 200


def test_parallel_guesses_cannot_pass_the_limit(world, app):
    world.director()
    statuses = []

    def guess():
        statuses.append(Browser(app).sign_in("boss@school.test", "wrong").status_code)

    threads = [threading.Thread(target=guess) for _ in range(12)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(statuses) == [401] * 5 + [429] * 7


def test_staff_session_lasts_12_hours_and_is_stored_hashed(world, db):
    boss = world.director()
    token = boss.http.cookies["st_session"]
    [session] = rows(db, LoginSession)
    assert session.token_hash == token_hash(token) != token
    clock.set_now(clock.now() + timedelta(hours=11, minutes=59))
    assert boss.signed_in()
    clock.set_now(clock.now() + timedelta(minutes=2))
    assert not boss.signed_in()


def test_cookie_attributes(world, settings, db):
    world.director()
    response = world.browser().sign_in("boss@school.test")
    cookie = response.headers["set-cookie"].lower()
    assert "st_session=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert "max-age=43200" in cookie and "secure" not in cookie

    secure = build_app(Settings(**{**settings.model_dump(), "cookie_secure": True}))
    response = Browser(secure).sign_in("boss@school.test")
    assert "secure" in response.headers["set-cookie"].lower()
    secure.state.db.dispose()


def test_sign_out(world, db):
    boss = world.director()
    assert boss.post("/signout").status_code == 204
    assert not boss.signed_in()
    assert rows(db, LoginSession) == []
    assert world.browser().post("/signout").status_code == 204


# --- links ---------------------------------------------------------------------------


def test_link_request_answers_the_same_for_everyone(world):
    world.director()
    world.family()
    answers = [
        world.request_link(email)
        for email in ("JANA@home.test", "nobody@home.test", "boss@school.test")
    ]
    assert {(r.status_code, r.text) for r in answers} == {(202, answers[0].text)}
    [link] = world.links()
    assert link["email"] == "jana@home.test"
    assert link["name"] == "Jana Nováková"
    assert link["language"] == "cs"
    assert link["url"].startswith("http://school.test/signin/link#token=")
    assert set(link) == {"family_id", "email", "name", "language", "url", "expires_at"}


def test_shared_address_gets_one_link_per_family(world):
    first, second = world.family(), world.family(language="en")
    assert world.request_link("jana@home.test").status_code == 202
    urls = [link["url"] for link in world.links()]
    assert len(set(urls)) == 2
    families = {world.use_link(url.split("#token=")[1])[1].json()["family_id"] for url in urls}
    assert families == {str(first), str(second)}


def test_link_requests_are_limited_per_email_known_or_not(world):
    world.family()
    for email in ("jana@home.test", "nobody@home.test"):
        for number in range(3):
            assert world.request_link(email, f"10.3.{number}.1").status_code == 202
        assert code(world.request_link(email, "10.3.9.9"), 429) == "too_many_attempts"
    assert len(world.links()) == 3
    clock.set_now(clock.now() + timedelta(minutes=15, seconds=1))
    assert world.request_link("jana@home.test").status_code == 202


def test_link_requests_are_limited_per_address(world):
    for number in range(20):
        assert world.request_link(f"p{number}@home.test", "10.4.4.4").status_code == 202
    assert code(world.request_link("one-more@home.test", "10.4.4.4"), 429) == "too_many_attempts"
    assert world.request_link("one-more@home.test", "10.4.4.5").status_code == 202


def test_link_requested_during_an_email_change_is_not_left_usable(world, db):
    family_id = world.family()
    change = testing.envelope(
        "school.family_changed",
        {
            "family_id": str(family_id),
            "name": "Nováková",
            "parent_name": "Jana Nováková",
            "email": "new@home.test",
            "language": "cs",
            "version": 2,
        },
    )
    answers = []
    request = threading.Thread(
        target=lambda: answers.append(world.request_link("jana@home.test").status_code)
    )
    with db.session() as session:  # the change stays uncommitted while the link is asked for
        family_changed(session, change)
        session.flush()
        request.start()
        request.join(timeout=2)
    request.join(timeout=20)
    assert answers == [202]
    assert rows(db, SigninLink) == []
    assert world.links() == []


def test_link_works_once_and_gives_a_30_day_session(world, db):
    family_id = world.family()
    token = world.link_token()
    [link] = rows(db, SigninLink)
    assert link.token_hash == token_hash(token) != token

    parent, response = world.use_link(token)
    assert response.status_code == 200
    assert response.json()["role"] == "parent"
    assert response.json()["family_id"] == str(family_id)
    assert response.json()["language"] == "cs"
    assert "max-age=2592000" in response.headers["set-cookie"].lower()
    assert parent.get("/me").json()["email"] == "jana@home.test"

    assert code(world.use_link(token)[1], 401) == "link_invalid"
    clock.set_now(clock.now() + timedelta(days=29, hours=23))
    assert parent.signed_in()
    clock.set_now(clock.now() + timedelta(hours=2))
    assert not parent.signed_in()


def test_simultaneous_uses_of_one_link_give_one_session(world, db, app):
    world.family()
    token = world.link_token()
    statuses = []

    def use():
        statuses.append(Browser(app).post("/signin/link", json={"token": token}).status_code)

    threads = [threading.Thread(target=use) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(statuses) == [200] + [401] * 7
    assert len(rows(db, LoginSession)) == 1


def test_link_expires_after_30_minutes(world):
    world.family()
    first = world.link_token()
    second = world.link_token()
    clock.set_now(clock.now() + timedelta(minutes=29, seconds=50))
    assert world.use_link(first)[1].status_code == 200
    clock.set_now(clock.now() + timedelta(seconds=11))
    assert code(world.use_link(second)[1], 401) == "link_invalid"


def test_unknown_and_inactive_links_are_invalid(world, db):
    assert code(world.use_link("made-up")[1], 401) == "link_invalid"
    world.family()
    token = world.link_token()
    with db.engine.begin() as connection:  # nothing in the API deactivates a parent
        connection.execute(text("UPDATE accounts SET active = false"))
    assert code(world.use_link(token)[1], 401) == "link_invalid"


# --- guards --------------------------------------------------------------------------


def test_guards(world):
    boss = world.director()
    anonymous = world.browser()
    assert code(anonymous.get("/me"), 401) == "not_signed_in"
    assert code(anonymous.get("/accounts"), 401) == "not_signed_in"
    plain = boss.http.post("/accounts", json={}, headers={"X-Internal-Token": boss.token()})
    assert code(plain, 403) == "csrf_header_missing"
    assert code(anonymous.http.post("/signin/password", json={}), 403) == "csrf_header_missing"
    assert code(anonymous.get("/nothing"), 404) == "not_found"
    assert code(anonymous.get("/signin/password"), 405) == "method_not_allowed"
    bad = anonymous.post("/signin/password", json={"password": "a-secret-value"})
    assert code(bad, 422) == "invalid_request"
    assert "a-secret-value" not in bad.text


def test_internal_auth_is_empty_without_a_valid_cookie(world):
    client = world.browser()
    client.http.cookies.set("st_session", "forged")
    assert client.token() == ""


def test_health_and_start_without_nats(settings, db):
    from fastapi.testclient import TestClient

    with TestClient(build_app(settings)) as client:
        assert client.get("/health").status_code == 200


def test_cleanup_removes_only_what_cannot_be_used(world, db):
    world.director()
    world.family()
    world.link_token()
    world.browser().sign_in("boss@school.test", "wrong")
    with db.engine.begin() as connection:
        connection.execute(text("UPDATE outbox SET published_at = occurred_at"))
    with db.session() as session:
        cleanup(session)
    assert len(rows(db, LoginSession)) == 1 and len(rows(db, SigninLink)) == 1
    assert rows(db, RateEvent) and world.links()

    clock.set_now(clock.now() + timedelta(days=31))
    with db.session() as session:
        cleanup(session)
    assert rows(db, LoginSession) == rows(db, SigninLink) == rows(db, RateEvent) == []
    assert world.links() == []
    assert testing.published(db, "identity.account_changed")
