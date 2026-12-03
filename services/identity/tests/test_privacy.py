"""A family's data in identity: the export and its erasure."""

import uuid

from sqlalchemy import select, text

from app import privacy
from app.handlers import SUBSCRIPTIONS
from app.models import Account, LoginSession, RateEvent, SigninLink
from songthrush_common import testing


def erase(db, family_id, event_id=None) -> bool:
    message = testing.envelope("school.family_erased", {"family_id": str(family_id)}, event_id)
    return testing.deliver(db, SUBSCRIPTIONS, message)


def export(world, family_id, role="service"):
    return world.browser().http.get(
        f"/internal/families/{family_id}/export", headers=testing.headers(role)
    )


def rows(db, model) -> list:
    with db.session() as session:
        return list(session.scalars(select(model)))


def two_families(world):
    """Both signed in once, with one more link waiting."""
    one = world.family()
    two = world.family(parent_name="Petr Dvořák", email="petr@home.test")
    clients = []
    for email in ("jana@home.test", "petr@home.test"):
        clients.append(world.use_link(world.link_token(email))[0])
        world.link_token(email)
    return one, two, clients


def test_every_table_is_covered_or_holds_nothing_of_a_family(db):
    with db.engine.connect() as connection:
        tables = set(
            connection.scalars(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        )
    assert tables == privacy.FAMILY_TABLES | privacy.OTHER_TABLES
    assert not privacy.FAMILY_TABLES & privacy.OTHER_TABLES


def test_the_link_event_names_the_family(world):
    one = world.family()
    world.link_token()
    assert world.links()[-1]["family_id"] == str(one)


def test_the_export_is_the_family_alone_without_hashes_or_links(world, db):
    one, two, _ = two_families(world)
    response = export(world, one)
    assert response.status_code == 200, response.text
    data = response.json()
    assert set(data) == (privacy.FAMILY_TABLES - {"outbox"}) | {"events"}
    for name in data:
        assert data[name], name
    for secret in ("token", "password_hash", "#token=", "petr@home.test", str(two)):
        assert secret not in response.text, secret
    for link in rows(db, SigninLink):
        assert link.token_hash not in response.text
    for role in ("parent", "office", "director", "teacher"):
        assert export(world, one, role).status_code == 403


def test_erasure_ends_the_account_and_leaves_the_other(world, db):
    one, two, (jana, petr) = two_families(world)
    waiting = world.links()[1]["url"].split("#token=")[1]
    other = export(world, two).json()
    assert jana.signed_in()

    assert erase(db, one)
    assert not jana.signed_in() and petr.signed_in()
    assert world.use_link(waiting)[1].status_code == 401
    assert [a.family_id for a in rows(db, Account)] == [two]
    assert len(rows(db, LoginSession)) == 1 and len(rows(db, SigninLink)) == 2
    assert all("jana@" not in r.key for r in rows(db, RateEvent))
    assert all("jana@" not in str(e.data) and "Jana" not in str(e.data)
               for e in testing.published(db))
    assert export(world, two).json() == other
    assert export(world, one).json() == {name: [] for name in export(world, one).json()}


def test_erasure_again_and_a_late_family_event_bring_nothing_back(world, db):
    one = world.family()
    first = uuid.uuid4()
    assert erase(db, one, first)
    assert not erase(db, one, first)
    assert erase(db, one)
    world.family(version=9, family_id=one)
    assert rows(db, Account) == [] and testing.published(db) == []
    assert world.request_link("jana@home.test").status_code == 202
    assert world.links() == []


def test_a_shared_address_keeps_the_other_familys_attempts(world, db):
    one = world.family()
    two = world.family(parent_name="Druhá")
    world.link_token()
    erase(db, one)
    assert [a.family_id for a in rows(db, Account)] == [two]
    assert any(r.key == "link:email:jana@home.test" for r in rows(db, RateEvent))
    assert all(e.data.get("family_id") != str(one) for e in testing.published(db))
