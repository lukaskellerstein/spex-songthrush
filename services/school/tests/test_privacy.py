"""A family's data: the download, and its erasure a year after leaving."""

import asyncio
import io
import json
import os
import uuid
import zipfile
from datetime import UTC, date, datetime

import httpx
import nats
from nats.js.errors import NotFoundError
from sqlalchemy import select, text

from app import cli, privacy, privacy_api, rules
from app.handlers import SUBSCRIPTIONS
from app.jobs import JOBS, jobs
from app.models import Family
from songthrush_common import events, outbox, testing
from songthrush_common.client import ServiceClient
from songthrush_common.scheduler import run_job

from .conftest import at, created, refused
from .test_joining_access import declared

# What must be nowhere once the family is erased.
SECRETS = (
    "Rodič Prvý", "prvy@home.test", "+420 999 000 111", "Tajná 1", "Eliška Prvá",
    "jen ve středu odpoledne", "hraje na flétnu", "domácí úkol pro Elišku",
)


def first_family(town) -> dict:
    response = town.apply(
        parent_name="Rodič Prvý",
        email="prvy@home.test",
        student_name="Eliška Prvá",
        phone="+420 999 000 111",
        times="jen ve středu odpoledne",
        experience="hraje na flétnu",
        photo_consent=True,
    )
    assert response.status_code == 201, response.text
    application = town.applications()[-1]
    with town.db.session() as session:  # `town.apply(address=...)` means the caller's IP
        session.get(Family, uuid.UUID(application["family"]["id"])).address = "Tajná 1"
    created(town.offer(application))
    created(town.answer(application, "accept"), 200)
    return town.enrolled(application)


def two_families(town) -> tuple[dict, dict]:
    """Both with lessons; the first has a mark with a note and a second, open application."""
    town.prices()
    one = first_family(town)
    two = town.enrol(2, start="17:00")
    at("2026-09-08", "10:00")
    lesson = town.lessons(**{"from": "2026-09-07", "to": "2026-09-07"})[0]
    assert lesson["students"][0]["student_id"] == one["student"]
    created(town.mark(lesson, note="domácí úkol pro Elišku"), 200)
    created(
        town.post(
            f"/families/{one['family']}/applications",
            {"student_id": one["student"], "instrument": "piano", "times": "po 15. hodině"},
        )
    )
    return one, two


def leave(town, who, day="2026-09-10") -> None:
    at(day, "10:00")
    created(town.post(f"/families/{who['family']}/left"), 200)


def run(town, name: str = "erase-families") -> None:
    assert run_job(town.db, next(job for job in JOBS if job.name == name))


def everything(db, tables) -> str:
    with db.engine.connect() as connection:
        return "\n".join(
            row
            for table in sorted(tables - {"alembic_version"})
            for row in connection.scalars(text(f'SELECT row_to_json(t)::text FROM "{table}" t'))
        )


def tables_of(db) -> set[str]:
    with db.engine.connect() as connection:
        return set(
            connection.scalars(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        )


def others(town, who) -> dict:
    with town.db.session() as session:
        return privacy.export(session, session.get(Family, uuid.UUID(who["family"])))


def family_row(town, who) -> Family:
    with town.db.session() as session:
        return session.get(Family, uuid.UUID(who["family"]))


def test_every_table_is_covered_or_holds_nothing_of_a_family(db):
    assert tables_of(db) == privacy.FAMILY_TABLES | privacy.OTHER_TABLES
    assert not privacy.FAMILY_TABLES & privacy.OTHER_TABLES


def test_a_year_after_leaving():
    assert rules.erasure_date(date(2026, 9, 10)) == date(2027, 9, 10)
    assert rules.erasure_date(date(2028, 2, 29)) == date(2029, 3, 1)


def test_only_a_family_still_away_for_a_year_is_erased(town):
    one, two = two_families(town)
    leave(town, one)
    leave(town, two)
    at("2027-09-09", "23:00")  # 364 days
    run(town)
    assert family_row(town, one).erased_at is None

    # The second returned; and left again recently.
    created(town.post(f"/families/{two['family']}/return"), 200)
    at("2027-09-12", "03:00")
    run(town)
    assert family_row(town, one).erased_at and family_row(town, two).erased_at is None
    leave(town, two, "2027-09-13")
    run(town)
    assert family_row(town, two).erased_at is None
    assert [e["family_id"] for e in town.events("school.family_erased")] == [one["family"]]


def test_erasure_leaves_nothing_personal_and_the_other_family_alone(town):
    one, two = two_families(town)
    leave(town, one)
    before = others(town, two)
    lessons = len(town.lessons())
    at("2027-09-10", "03:00")
    run(town)
    dump = everything(town.db, tables_of(town.db))
    for secret in SECRETS:
        assert secret not in dump, secret
    assert "family2@home.test" in dump and "Dítě 2" in dump
    assert others(town, two) == before
    # The history stays, nameless.
    assert len(town.lessons()) == lessons
    past = town.lessons(**{"from": "2026-09-07", "to": "2026-09-07"})
    [student] = next(r for r in past if r["students"][0]["student_id"] == one["student"])[
        "students"
    ]
    assert (student["name"], student["email"], student["phone"], student["note"]) == (
        "(smazáno)", "", "", "",
    )
    mine = others(town, one)
    assert mine["events"] and {e["type"] for e in mine["events"]} == {"school.family_erased"}
    assert mine["trials"] == mine["offers"] == mine["confirmations"] == []
    assert len(mine["applications"]) == 1 and mine["applications"][0]["times"] == ""


def test_an_erased_family_is_gone_from_the_screens_and_nothing_brings_it_back(town):
    one, two = two_families(town)
    leave(town, one)
    at("2027-09-10", "03:00")
    run(town)
    published = len(testing.published(town.db))
    run(town)
    run(town, "sync-lessons")
    run(town, "refunds-due")
    testing.deliver(
        town.db,
        SUBSCRIPTIONS,
        testing.envelope(
            "billing.family_block_changed",
            {"family_id": one["family"], "blocked": True, "version": 9},
        ),
    )
    assert len(testing.published(town.db)) == published
    assert others(town, one)["family_blocks"] == []

    assert [f["id"] for f in created(town.get("/families"), 200)] == [two["family"]]
    assert {a["family"]["id"] for a in town.applications()} == {two["family"]}
    path = f"/families/{one['family']}"
    refused(town.get(path), 404, "family_not_found")
    for action in ("left", "return"):
        refused(town.post(f"{path}/{action}"), 404, "family_not_found")
    refused(
        town.put(f"/students/{one['student']}", {"name": "Zpět", "birth_date": "2018-01-01"}),
        404, "student_not_found",
    )
    refused(town.as_parent(one["family"], "GET", "/family"), 404, "family_not_found")
    refused(town.as_parent(one["family"], "GET", "/family/export"), 404, "family_not_found")
    # The old address is free again: applying with it makes a new family.
    assert town.apply(email="prvy@home.test").status_code == 201
    assert len(created(town.get("/families"), 200)) == 2


def test_a_marked_lesson_of_an_erased_child_takes_no_new_note(town):
    one, _ = two_families(town)
    leave(town, one)
    at("2027-09-10", "03:00")
    run(town)
    lesson = next(
        r for r in town.lessons(**{"from": "2026-09-07", "to": "2026-09-07"})
        if r["students"][0]["student_id"] == one["student"]
    )
    created(town.mark(lesson, note="znovu"), 200)
    assert others(town, one)["lesson_students"][0]["note"] == ""


def test_a_cancellation_note_is_not_written_on_an_erased_child(town):
    one, _ = two_families(town)
    leave(town, one)
    at("2027-09-10", "03:00")
    run(town)
    lesson = next(
        r for r in town.lessons(**{"from": "2026-09-07", "to": "2026-09-07"})
        if r["students"][0]["student_id"] == one["student"]
    )
    created(town.cancel(lesson, note="znovu"), 200)
    assert others(town, one)["lesson_students"][0]["note"] == ""


def test_a_program_is_exported_and_its_entries_erased(town):
    one, two = two_families(town)
    items = [
        {"student_id": one["student"], "piece": "Elišky menuet", "teacher_id": town.petr},
        {"student_id": two["student"], "piece": "Ukolébavka", "teacher_id": town.petr},
    ]
    body = {"date": "2026-09-09", "start": "18:00", "minutes": 60, "room_id": town.hall,
            "items": items}
    created(town.post("/concerts", {**body, "title": "Koncert", "cancel_lesson_ids": []}))
    mine = others(town, one)
    assert [i["piece"] for i in mine["concert_items"]] == ["Elišky menuet"]
    assert [c["title"] for c in mine["concerts"]] == ["Koncert"]
    leave(town, one)
    at("2027-09-10", "03:00")
    run(town)
    assert others(town, one)["concert_items"] == []
    [concert] = created(town.get("/concerts"), 200)
    assert [i["piece"] for i in concert["items"]] == ["Ukolébavka"]


# --- the stream --------------------------------------------------------------------------


def test_what_leaves_the_stream():
    now = datetime(2027, 1, 1, tzinfo=UTC)
    goes = lambda kind, data: rules.stream_message_goes(kind, data, {"gone"}, now)  # noqa: E731
    assert goes("school.family_changed", {"family_id": "gone"})
    assert goes("school.lesson_cancelled", {"families": [{"family_id": "x"},
                                                         {"family_id": "gone"}]})
    assert not goes("school.lesson_cancelled", {"families": [{"family_id": "x"}]})
    assert not goes("school.family_erased", {"family_id": "gone"})
    link = "identity.signin_link_requested"
    assert goes(link, {"expires_at": "2026-12-31T23:59:00+00:00"})
    assert not goes(link, {"expires_at": "2027-01-01T00:30:00+00:00", "family_id": "x"})
    assert goes(link, {"expires_at": "2027-01-01T00:30:00+00:00", "family_id": "gone"})


def test_the_clear_stream_job(town, app):
    url = os.environ["TEST_NATS_URL"]
    settings = app.state.settings.model_copy(update={"nats_url": url})
    clear = next(job for job in jobs(settings) if job.name == "clear-stream")
    one, two = two_families(town)
    leave(town, one)
    at("2027-09-10", "03:00")
    run(town)

    async def stream(publish: bool) -> list[tuple[str, str]]:
        connection = await nats.connect(url)
        js = connection.jetstream()
        if publish:
            try:
                await js.delete_stream(events.STREAM)
            except NotFoundError:
                pass
            await events.ensure_stream(js)
            await outbox.publish_pending(town.db, js, limit=1000)
            for family in (one, two):
                envelope = testing.envelope("school.family_changed",
                                            {"family_id": family["family"]})
                await js.publish(events.subject_for(envelope.type), envelope.to_bytes())
        found = []
        await events.delete_messages(
            js, lambda e: found.append((e.type, str(e.data.get("family_id"))))
        )
        await connection.close()
        return found

    before = asyncio.run(stream(publish=True))
    assert ("school.family_changed", one["family"]) in before
    assert run_job(town.db, clear)
    after = asyncio.run(stream(publish=False))
    assert [f for f in after if f[1] == one["family"]] == [
        ("school.family_erased", one["family"])
    ]
    assert [f for f in before if f[1] == two["family"]] == [
        f for f in after if f[1] == two["family"]
    ]
    assert family_row(town, one).stream_cleared_at is None  # too soon to be sure
    at("2027-09-11", "03:30")
    assert run_job(town.db, clear)
    assert family_row(town, one).stream_cleared_at is not None


# --- the download ------------------------------------------------------------------------


def others_answer(town, fail: str | None = None) -> list[str]:
    """Stand-ins for the three services; returns the paths they were asked."""
    asked = []

    def handler(name):
        def answer(request: httpx.Request) -> httpx.Response:
            asked.append(f"{name}{request.url.path}")
            if name == fail:
                raise httpx.ConnectError("down")
            return httpx.Response(200, json={"from": name})

        return httpx.MockTransport(answer)

    for name in privacy_api.SERVICES:
        setattr(
            town.app.state,
            name,
            ServiceClient(f"http://{name}", town.app.state.settings, transport=handler(name)),
        )
    return asked


def download(town, family) -> httpx.Response:
    return town.as_parent(family, "GET", "/family/export")


def test_the_download_is_one_zip_of_the_familys_data_only(town):
    one, two = two_families(town)
    asked = others_answer(town)
    response = download(town, one["family"])
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = archive.namelist()
        files = {name: archive.read(name).decode() for name in names}
    assert names == ["identity.json", "school.json", "billing.json", "messages.json"]
    assert sorted(asked) == sorted(
        f"{name}/internal/families/{one['family']}/export" for name in privacy_api.SERVICES
    )
    school = json.loads(files["school.json"])
    assert set(school) == (privacy.FAMILY_TABLES - {"outbox"}) | {"events", "lessons", "concerts"}
    for secret in SECRETS:
        assert secret in files["school.json"], secret
    for foreign in (two["family"], two["student"], "family2@home.test", "Dítě 2", "Rodič 2"):
        assert foreign not in files["school.json"], foreign


def test_a_shared_lesson_shows_no_other_family(town):
    group = town.group()
    one, two = town.member(1, group), town.member(2, group)
    lesson = town.lessons(**{"from": "2026-09-08", "to": "2026-09-08"})[0]
    created(town.cancel(lesson, by="school"), 200)
    others_answer(town)
    with zipfile.ZipFile(io.BytesIO(download(town, one["family"]).content)) as archive:
        mine = archive.read("school.json").decode()
    assert lesson["id"] in mine and "school.lesson_cancelled" in mine
    for foreign in (two["family"], two["student"], "Dítě 2"):
        assert foreign not in mine


def test_no_file_when_a_service_is_out_of_reach(town):
    one, _ = two_families(town)
    for name in privacy_api.SERVICES:
        others_answer(town, fail=name)
        response = download(town, one["family"])
        refused(response, 503, "service_unavailable")


def test_who_may_download(town):
    assert declared(privacy_api) == [("GET", "/family/export")]
    refused(town.call(None, "GET", "/family/export"), 401, "not_signed_in")
    for role in ("teacher", "office", "director"):
        refused(town.call(role, "GET", "/family/export"), 403, "forbidden")
    refused(download(town, uuid.uuid4()), 404, "family_not_found")


# --- erasing again after a restore -------------------------------------------------------


def erase_listed(town, *family_ids) -> int:
    with town.db.session() as session:
        return privacy.erase_listed(session, [uuid.UUID(i) for i in family_ids])


def test_listed_families_are_erased_again_whatever_their_status(town):
    """A restored row may be of a family that had left, or of one from before it left."""
    one, two = two_families(town)
    three = town.enrol(3, start="18:00", start_date="2026-09-14")
    leave(town, one)
    before = others(town, three)
    unknown = str(uuid.uuid4())
    # One is marked left, two is still active with lessons ahead.
    assert erase_listed(town, one["family"], two["family"], unknown, two["family"]) == 2
    dump = everything(town.db, tables_of(town.db))
    for secret in (*SECRETS, "family2@home.test", "Dítě 2", "Rodič 2"):
        assert secret not in dump, secret
    assert others(town, three) == before
    for who in (one, two):
        row = family_row(town, who)
        assert row.erased_at is not None and row.status == "left"
    # The one that was active holds no place and no lesson ahead any more.
    ahead = town.lessons(**{"from": "2026-09-14"})
    assert {s["student_id"] for lesson in ahead for s in lesson["students"]} == {three["student"]}
    erased = [e["family_id"] for e in town.events("school.family_erased")]
    assert sorted(erased) == sorted([one["family"], two["family"]])
    # Again changes nothing and says nothing.
    published = len(testing.published(town.db))
    assert erase_listed(town, one["family"], two["family"]) == 0
    assert len(testing.published(town.db)) == published


def test_the_commands_of_a_restore(town, monkeypatch, capsys):
    one, _ = two_families(town)
    leave(town, one)
    settings = town.app.state.settings.model_copy(update={"nats_url": os.environ["TEST_NATS_URL"]})
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{one['family']}\n"))
    assert cli.main(["erase-listed"], settings) == 0
    assert "erased again: 1 of 1" in capsys.readouterr().out
    monkeypatch.setattr("sys.stdin", io.StringIO("not an id\n"))
    assert cli.main(["erase-listed"], settings) == 1

    async def stream(create: bool) -> bool:
        connection = await nats.connect(os.environ["TEST_NATS_URL"])
        try:
            js = connection.jetstream()
            if create:
                await events.ensure_stream(js)
            try:
                await js.stream_info(events.STREAM)
            except NotFoundError:
                return False
            return True
        finally:
            await connection.close()

    assert asyncio.run(stream(create=True))
    assert cli.main(["delete-stream"], settings) == 0
    assert not asyncio.run(stream(create=False))
    assert cli.main(["delete-stream"], settings) == 0  # nothing to delete is fine
    capsys.readouterr()
    unreachable = settings.model_copy(update={"nats_url": testing.UNREACHABLE_NATS})
    assert cli.main(["delete-stream"], unreachable) == 1
