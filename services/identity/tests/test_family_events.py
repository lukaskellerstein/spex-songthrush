"""`school.family_changed` makes and updates parent accounts."""

import uuid

from sqlalchemy import select

from app.models import Account
from songthrush_common import testing


def parents(db) -> list[Account]:
    with db.session() as session:
        return list(session.scalars(select(Account).where(Account.role == "parent")))


def announced(db) -> list[dict]:
    return [e.data for e in testing.published(db, "identity.account_changed")]


def test_new_family_gets_a_parent_account(world, db):
    family_id = world.family(email="Jana@Home.test", language="en")
    [account] = parents(db)
    assert (account.email, account.name, account.language) == (
        "jana@home.test",
        "Jana Nováková",
        "en",
    )
    assert account.family_id == family_id and account.active and account.password_hash is None
    [event] = announced(db)
    assert event == {
        "account_id": str(account.id),
        "email": "jana@home.test",
        "name": "Jana Nováková",
        "role": "parent",
        "family_id": str(family_id),
        "active": True,
        "version": 1,
    }


def test_newer_updates_older_and_duplicate_are_ignored(world, db):
    family_id = world.family(version=2)
    world.family(version=3, family_id=family_id, parent_name="Jana Svobodová", language="en")
    world.family(version=3, family_id=family_id, parent_name="Duplicate")
    world.family(version=1, family_id=family_id, parent_name="Older")
    [account] = parents(db)
    assert (account.name, account.language) == ("Jana Svobodová", "en")
    assert [e["version"] for e in announced(db)] == [1, 2]


def test_the_same_event_twice_is_handled_once(world, db):
    event_id, family_id = uuid.uuid4(), uuid.uuid4()
    world.family(family_id=family_id, event_id=event_id)
    world.family(version=9, family_id=family_id, event_id=event_id, parent_name="Replayed")
    assert parents(db)[0].name == "Jana Nováková"


def test_changed_email_ends_sessions_and_unused_links(world, db):
    family_id = world.family()
    parent, _ = world.use_link(world.link_token())
    waiting = world.link_token()
    world.family(version=2, family_id=family_id, phone="+420 999")
    assert parent.signed_in()

    world.family(version=3, family_id=family_id, email="new@home.test")
    assert not parent.signed_in()
    assert world.use_link(waiting)[1].status_code == 401
    assert world.use_link(world.link_token("new@home.test"))[1].status_code == 200


def test_staff_with_the_same_email_keeps_a_separate_account(world, db):
    boss = world.director()
    teacher, teacher_id = world.staff(boss, "teacher", "jana@home.test")
    family_id = world.family()
    parent, response = world.use_link(world.link_token())
    assert response.json()["id"] != teacher_id
    assert teacher.get("/me").json()["role"] == "teacher"
    world.family(version=2, family_id=family_id, email="other@home.test")
    assert teacher.signed_in() and not parent.signed_in()


def test_a_family_that_left_can_still_sign_in(world, db):
    family_id = world.family()
    world.family(version=2, family_id=family_id, status="left")
    assert parents(db)[0].active
    assert world.use_link(world.link_token())[1].status_code == 200
