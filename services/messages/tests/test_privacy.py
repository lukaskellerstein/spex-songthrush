"""A family's data: the export, and its erasure from the tables and the outbox files."""

import uuid

from sqlalchemy import select, text

from app import privacy
from app.models import Contact, Enrolment, Message, SwitchedOff
from songthrush_common import testing
from songthrush_common.erasure import ErasedFamily

from .conftest import ok, uid

SIGNIN_URL = "http://school.test/signin/link#token=secret-token"


def signin(world, email: str, family: str | None = None):
    data = {
        "email": email,
        "name": "Rodič 1",
        "language": "cs",
        "url": SIGNIN_URL,
        "expires_at": "2026-12-03T10:30:00+01:00",
    }
    if family:
        data["family_id"] = family
    return world.event("identity.signin_link_requested", data)


def refs(*families):
    return [
        {"family_id": f, "student_name": f"Dítě {uuid.UUID(f).int}", "course_name": "Housle"}
        for f in families
    ]


def cancelled(world, *families, same_day=True):
    return world.event(
        "school.lesson_cancelled",
        {
            "lesson_id": str(uuid.uuid4()),
            "families": refs(*families),
            "starts_at": "2026-12-03T15:00:00+01:00",
            "teacher_name": "Petr",
            "same_day": same_day,
        },
    )


def two_families(world) -> tuple[str, str]:
    one, two = world.family(1), world.family(2)
    world.enrolment(1, one)
    world.enrolment(2, two)
    for family in (one, two):
        ok(
            world.parent(
                family,
                "PUT",
                "/family/preferences",
                json={
                    "email": {
                        "place_offer": False,
                        "lesson_cancellation": True,
                        "makeup_booking": True,
                        "announcement": True,
                        "trial_invitation": True,
                        "lesson_moved": True,
                    },
                    "sms": {"lesson_cancellation": True},
                },
            )
        )
    signin(world, "rodic1@home.test", one)
    signin(world, "rodic1@home.test")  # an older event: no family id
    signin(world, "rodic2@home.test", two)
    cancelled(world, one, two)
    world.send()
    return one, two


def erase(world, family: str, event_id=None):
    return world.event("school.family_erased", {"family_id": family}, event_id)


def snapshot(world, family: str) -> tuple:
    with world.db.session() as session:
        exported = privacy.export(session, uuid.UUID(family))
    ids = [m["id"] for m in exported["messages"]]
    files = sorted(
        (p.name, p.read_bytes())
        for channel in ("email", "sms")
        for p in world.files(channel)
        if any(i in p.name for i in ids)
    )
    return exported, files


def test_every_table_is_covered_or_holds_nothing_of_a_family(db):
    with db.engine.connect() as connection:
        tables = set(
            connection.scalars(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        )
    assert tables == privacy.FAMILY_TABLES | privacy.OTHER_TABLES
    assert not privacy.FAMILY_TABLES & privacy.OTHER_TABLES


def test_the_export_is_the_family_alone_and_holds_no_link(world, settings):
    one, _ = two_families(world)
    response = world.http.get(
        f"/internal/families/{one}/export", headers=testing.headers("service")
    )
    exported = ok(response)
    assert set(exported) == privacy.FAMILY_TABLES
    assert [m["kind"] for m in exported["messages"]].count("signin_link") == 2
    assert len(exported["switched_off"]) == 1 and len(exported["enrolments"]) == 1
    for foreign in ("rodic2@", "Rodič 2", "Dítě 2", "secret-token"):
        assert foreign not in response.text
    assert "Dítě 1" in response.text


def test_a_link_not_yet_sent_is_not_exported(world):
    one = world.family(1)
    signin(world, "rodic1@home.test", one)
    response = world.http.get(
        f"/internal/families/{one}/export", headers=testing.headers("service")
    )
    assert "secret-token" not in response.text and "signin_link" in response.text


def test_only_services_may_export(world):
    path = f"/internal/families/{uid(1)}/export"
    assert world.office("GET", path).status_code == 403
    assert world.parent(uid(1), "GET", path).status_code == 403
    assert world.http.get(path).status_code == 401


def test_erasure_removes_rows_and_files_and_leaves_the_other_family(world):
    one, two = two_families(world)
    before = snapshot(world, two)
    mine = [m["id"] for m in snapshot(world, one)[0]["messages"]]
    assert len(mine) == 4 and len(world.files()) + len(world.files("sms")) == 7
    # Of an email: a message leaves a half-written file only in its own channel's folder.
    email = next(p for p in world.files() if any(i in p.name for i in mine))
    half_written = email.parent / f".{email.name}.tmp"
    half_written.write_text("Dítě 1")

    erase(world, one)
    left = [*world.files(), *world.files("sms")]
    assert len(left) == 3 and not any(i in p.name for p in left for i in mine)
    assert not half_written.exists()
    with world.db.session() as session:
        for model in (Contact, Enrolment, SwitchedOff, Message):
            rows = session.scalars(select(model)).all()
            assert rows and all(str(r.family_id) == two for r in rows), model
    for path in left:
        assert "rodic1@" not in path.read_text() and "Dítě 1" not in path.read_text()
    assert snapshot(world, two) == before


def test_erasure_again_and_late_events_bring_nothing_back(world):
    one, two = two_families(world)
    sent_before = signin(world, "rodic1@home.test", one)
    first = erase(world, one)
    assert world.redeliver(first) is False
    erase(world, one)  # a new event id
    world.forget_inbox()
    erase(world, one, first.id)

    world.family(1, parent_name="Vrácený")
    world.enrolment(7, one)
    assert world.redeliver(sent_before) is True  # dropped, not retried
    signin(world, "rodic1@home.test", one)
    cancelled(world, one, same_day=True)
    cancelled(world, one, two)
    for event_type, data in (
        ("school.makeup_booked", {"family_id": one}),
        ("school.place_offered", {"family_id": one}),
        ("school.trial_invited", {"family_id": one}),
        ("billing.invoice_issued", {"family_id": one}),
        ("billing.reminder_due", {"family_id": one}),
        ("school.lesson_moved", {"families": refs(one)}),
    ):
        data = {"old_starts_at": "", "new_starts_at": "", **data}
        world.event(event_type, data)
    off = {"email": {"trial_invitation": True, "place_offer": True, "lesson_cancellation": True,
                     "lesson_moved": True, "makeup_booking": True, "announcement": True},
           "sms": {"lesson_cancellation": True}}
    assert world.parent(one, "PUT", "/family/preferences", json=off).status_code == 404
    with world.db.session() as session:
        assert session.get(Contact, uuid.UUID(one)) is None
        assert not session.scalars(
            select(Message).where(Message.family_id == uuid.UUID(one))
        ).all()
        assert [str(r.family_id) for r in session.scalars(select(ErasedFamily))] == [one]
    assert world.export(two)["messages"]


def test_an_address_another_family_uses_is_not_taken_by_address(world):
    one = world.family(1, email="shared@home.test")
    world.family(2, email="shared@home.test")
    signin(world, "shared@home.test")  # nobody's for certain
    signin(world, "shared@home.test", one)
    world.send()
    assert len(world.export(one)["messages"]) == 1
    erase(world, one)
    [left] = world.messages()
    assert left.family_id is None and len(world.files()) == 1


def test_a_bulk_email_after_erasure_skips_the_family(world):
    one, two = two_families(world)
    world.teacher(501, "Petr")
    erase(world, one)
    sent = ok(
        world.office(
            "POST",
            "/bulk",
            json={"id": uid(900), "to": "school", "subject_cs": "Ahoj", "body_cs": "Text"},
        )
    )
    assert sent == {"recipients": 1}
    assert {str(m.family_id) for m in world.messages() if m.kind == "announcement"} == {two}
