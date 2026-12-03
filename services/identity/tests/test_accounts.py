"""First director, the account chain, deactivation and password reset."""

import uuid

import pytest

from songthrush_common import testing

from .conftest import PASSWORD


def code(response, status: int) -> str:
    assert response.status_code == status, response.text
    return response.json()["code"]


def test_first_director_then_refused_without_force(world, capsys):
    assert world.cli("create-director", "--email", "Boss@School.test", "--password", PASSWORD) == 0
    assert world.browser().sign_in("boss@school.test").json()["role"] == "director"

    assert world.cli("create-director", "--email", "two@school.test", "--password", PASSWORD) == 1
    assert "already exists" in capsys.readouterr().err
    assert world.browser().sign_in("two@school.test").status_code == 401

    assert (
        world.cli(
            "create-director", "--email", "two@school.test", "--password", PASSWORD, "--force"
        )
        == 0
    )
    assert world.browser().sign_in("two@school.test").status_code == 200


def test_force_resets_and_reactivates_an_existing_director(world, db):
    boss = world.director()
    with db.engine.begin() as connection:
        from sqlalchemy import text

        connection.execute(text("UPDATE accounts SET active = false"))
    new = "a brand new password"
    assert (
        world.cli("create-director", "--email", "boss@school.test", "--password", new, "--force")
        == 0
    )
    assert not boss.signed_in()  # old sessions ended
    assert world.browser().sign_in("boss@school.test", PASSWORD).status_code == 401
    assert world.browser().sign_in("boss@school.test", new).status_code == 200
    assert testing.published(db, "identity.account_changed")[-1].data["active"] is True


def test_command_refuses_bad_input(world, capsys):
    assert world.cli("create-director", "--email", "boss@school.test", "--password", "short") == 1
    assert world.cli("create-director", "--email", "nonsense", "--password", PASSWORD) == 1
    boss = world.director()
    world.staff(boss, "office")
    assert (
        world.cli(
            "create-director", "--email", "office@school.test", "--password", PASSWORD, "--force"
        )
        == 1
    )
    assert "belongs to a office account" in capsys.readouterr().err


def test_account_chain(world, db):
    boss = world.director()
    office, _ = world.staff(boss, "office")
    world.staff(boss, "teacher", "t1@school.test")
    teacher, _ = world.staff(office, "teacher", "t2@school.test")
    assert teacher.get("/me").json()["role"] == "teacher"

    events = testing.published(db, "identity.account_changed")
    assert events[-1].data == {
        "account_id": teacher.get("/me").json()["id"],
        "email": "t2@school.test",
        "name": "t2@school.test",
        "role": "teacher",
        "family_id": None,
        "active": True,
        "version": 1,
    }


@pytest.mark.parametrize(
    "caller,role",
    [
        ("director", "director"),
        ("director", "parent"),
        ("office", "office"),
        ("office", "director"),
        ("office", "parent"),
        ("teacher", "teacher"),
        ("teacher", "office"),
        ("parent", "teacher"),
    ],
)
def test_forbidden_creations(world, caller, role):
    boss = world.director()
    if caller == "director":
        client = boss
    elif caller == "parent":
        world.family()
        client, _ = world.use_link(world.link_token())
    else:
        client, _ = world.staff(boss, caller, f"caller-{caller}@school.test")
    assert code(world.create(client, "new@school.test", role), 403) == "forbidden"


def test_create_refusals(world):
    boss = world.director()
    world.staff(boss, "teacher")
    assert code(world.create(boss, "TEACHER@school.test", "office"), 409) == "email_taken"
    assert code(world.create(boss, "boss@school.test", "office"), 409) == "email_taken"
    short = world.create(boss, "x@school.test", "teacher", "123456789")
    assert code(short, 422) == "password_too_short"
    assert short.json()["params"] == {"min": 10}
    assert world.create(boss, "x@school.test", "teacher", "1234567890").status_code == 201
    assert code(world.create(boss, "not-an-email", "teacher"), 422) == "invalid_request"
    assert code(world.create(boss, "y@school.test", "admin"), 422) == "invalid_request"


def test_list_shows_only_manageable_accounts(world):
    boss = world.director()
    office, _ = world.staff(boss, "office")
    world.staff(boss, "teacher")
    world.family()
    assert {a["role"] for a in boss.get("/accounts").json()} == {"office", "teacher"}
    assert {a["role"] for a in office.get("/accounts").json()} == {"teacher"}
    teacher = world.browser()
    teacher.sign_in("teacher@school.test")
    assert code(teacher.get("/accounts"), 403) == "forbidden"


def test_deactivate_ends_sessions_at_once(world, db):
    boss = world.director()
    office, _ = world.staff(boss, "office")
    teacher, teacher_id = world.staff(office, "teacher")
    response = office.post(f"/accounts/{teacher_id}/deactivate")
    assert response.json()["active"] is False
    assert not teacher.signed_in()
    assert code(teacher.get("/me"), 401) == "not_signed_in"
    assert code(world.browser().sign_in("teacher@school.test"), 401) == "invalid_credentials"
    last = testing.published(db, "identity.account_changed")[-1].data
    assert (last["active"], last["version"]) == (False, 2)

    assert office.post(f"/accounts/{teacher_id}/activate").json()["active"] is True
    assert not teacher.signed_in()  # the ended session does not come back
    assert world.browser().sign_in("teacher@school.test").status_code == 200


def test_password_reset(world):
    boss = world.director()
    teacher, teacher_id = world.staff(boss, "teacher")
    short = boss.post(f"/accounts/{teacher_id}/password", json={"password": "short"})
    assert code(short, 422) == "password_too_short"
    assert teacher.signed_in()
    response = boss.post(f"/accounts/{teacher_id}/password", json={"password": "another password"})
    assert response.status_code == 204
    assert not teacher.signed_in()
    assert world.browser().sign_in("teacher@school.test").status_code == 401
    assert world.browser().sign_in("teacher@school.test", "another password").status_code == 200


def test_managing_needs_the_right_role(world):
    boss = world.director()
    office, office_id = world.staff(boss, "office")
    teacher, teacher_id = world.staff(boss, "teacher")
    boss_id = boss.get("/me").json()["id"]
    world.family()
    parent, signed = world.use_link(world.link_token())
    parent_id = signed.json()["id"]
    attempts = [
        (office, office_id),
        (office, boss_id),
        (office, parent_id),
        (teacher, teacher_id),
        (parent, teacher_id),
        (boss, boss_id),
        (boss, parent_id),
    ]
    for client, target in attempts:
        for action, body in (
            ("deactivate", None),
            ("activate", None),
            ("password", {"password": PASSWORD}),
        ):
            response = client.post(f"/accounts/{target}/{action}", json=body)
            assert code(response, 403) == "forbidden", (target, action)
    assert code(boss.post(f"/accounts/{uuid.uuid4()}/deactivate"), 404) == "account_not_found"
    assert teacher.signed_in() and parent.signed_in() and office.signed_in()
