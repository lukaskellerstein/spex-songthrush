"""Spec 015 Personal data."""

import io
import json
import zipfile

import pytest
from sqlalchemy import event, select
from test_004_timetable import at
from test_005_messages import emails
from test_008_attendance import mark
from test_010_invoices import Billing, pdf_text
from test_012_instruments import add, rented

from songthrush.billing.models import Invoice, Payer, Payment
from songthrush.identity.models import Account
from songthrush.messages.models import Contact, SentMessage
from songthrush.school.models import Application, Family, LessonStudent, Student

NOVAK, SMITH = "novak@example.com", "smith@example.com"


class Personal(Billing):
    def __init__(self, world, monkeypatch):
        super().__init__(world, monkeypatch)
        # The services ask each other over HTTP; here, each other's test apps.
        world.app("school").state.fetch = self.fetch

    def fetch(self, service, path, cookie):
        response = self.world.client(service).get(path, headers={"Cookie": cookie})
        assert response.status_code == 200, (path, response.text)
        return response.content

    def spread(self):
        """Carry every service's news to the others."""
        for _ in range(2):
            self.world.deliver("identity", "billing", "messages", source="school")
            self.world.deliver("school", "messages", source="billing")
            self.world.deliver("school", "messages", "billing", source="identity")

    def jobs(self):
        for service in ("school", "billing"):
            app = self.world.app(service)
            for job in app.state.jobs:
                with app.state.sessions.begin() as db:
                    job(db)
        self.spread()

    def family_of(self, email):
        families = self.api.get("/api/school/families").json()
        return next((f for f in families if f["email"] == email), None)

    def leaves(self, email, day):
        family = self.family_of(email)
        url = f"/api/school/families/{family['id']}"
        response = self.api.put(url, json={**family, "left_on": day})
        assert response.status_code == 200, response.text
        self.spread()

    def ask_link(self, email):
        """Ask for a sign-in link; whether identity sends one."""
        client = self.world.client()
        assert client.post("/api/identity/parent-link", json={"email": email}).status_code == 202
        sent = self.world.deliver("messages")
        return any(e.payload.get("to") == email for e in sent)

    def written(self, to):
        """The emails from the office that reach this address."""
        for file in (self.world.outbox / "email").glob("*.eml"):
            file.unlink()
        body = {"audience": "school", "subject": "Koncert", "body": "V pátek."}
        assert self.api.post("/api/school/office-emails", json=body).status_code == 202
        self.spread()
        return [m for m in emails(self.world) if m["To"] == to]

    def rows(self, service, model):
        with self.world.db(service) as db:
            return list(db.scalars(select(model)))


@pytest.fixture
def school(world, monkeypatch):
    return Personal(world, monkeypatch)


def lived_in(school):
    """Novak and Smith with lessons, a note, a rental, invoices and a payment."""
    violin = school.solo()
    school.ensemble()
    rented(school, add(school, "V-1"), school.anna)
    school.send()
    school.spread()
    school.now_is("2030-09-02T18:00")
    first = school.lesson_on(violin, "2030-09-02")
    teacher = school.teaching()
    assert mark(teacher, first, (school.anna, "attended", "Hezky hrála.")).status_code == 200
    [invoice] = school.invoices(school.anna)
    row = f"2030-09-01;{invoice['total']}.00;CZK;{invoice['variable_symbol']};Novakova Jana;skola"
    content = f"date;amount;currency;variable_symbol;account_name;message\n{row}\n"
    loaded = school.office.post("/api/billing/bank-statements", json={"content": content})
    assert loaded.json()["paid"] == 1, loaded.text
    school.spread()
    return invoice


def download(school, email):
    parent = school.sign_in_parent(email)
    response = parent.get("/api/school/my/download")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    return zipfile.ZipFile(io.BytesIO(response.content))


def test_a1_a_parent_downloads_all_data_that_all_services_keep_about_the_family(school):
    invoice = lived_in(school)
    archive = download(school, NOVAK)
    names = set(archive.namelist())
    assert {"account.json", "school.json", "billing.json", "messages.json"} <= names
    assert f"invoices/{invoice['number']}.pdf" in names
    assert invoice["number"] in pdf_text(archive.read(f"invoices/{invoice['number']}.pdf"))
    data = {n: json.loads(archive.read(n)) for n in names if n.endswith(".json")}
    assert data["account.json"]["email"] == NOVAK
    found = data["school.json"]
    assert found["family"]["phone"] == "+420 000 novak"
    assert [s["name"] for s in found["students"]] == ["novak 0", "novak 1"]
    assert "Hezky hrála." in [x["note"] for x in found["lessons"]]
    assert [r["number"] for r in found["rentals"]] == ["V-1"]
    assert [i["number"] for i in data["billing.json"]["invoices"]] == [invoice["number"]]
    assert [p["account_name"] for p in data["billing.json"]["payments"]] == ["Novakova Jana"]
    assert "invoice" in [m["kind"] for m in data["messages.json"]["sent"]]

    everything = json.dumps(data, ensure_ascii=False)
    for foreign in ("smith", "stary"):
        assert foreign not in everything

    assert school.api.get("/api/school/my/download").status_code == 403


def test_a2_a_parent_says_yes_or_no_to_photos_for_each_child_and_the_office_sees_it(school):
    parent = school.sign_in_parent(NOVAK)
    for student, answer in ((school.anna, True), (school.ben, False)):
        url = f"/api/school/my/students/{student}/photo"
        assert parent.put(url, json={"photo": answer}).status_code == 200
    seen = {s["id"]: s["photo"] for s in school.family_of(NOVAK)["students"]}
    assert seen == {school.anna: True, school.ben: False}
    url = f"/api/school/my/students/{school.anna}/photo"
    assert parent.put(url, json={"photo": False}).status_code == 200
    assert school.family_of(NOVAK)["students"][0]["photo"] is False
    other = f"/api/school/my/students/{school.cyril}/photo"
    assert parent.put(other, json={"photo": True}).status_code == 404


def test_a3_the_office_marks_a_family_as_left_and_can_undo_it(school):
    school.solo()
    school.send()
    school.spread()
    school.now_is("2030-10-01T10:00")
    parent = school.sign_in_parent(NOVAK)

    # Term 1 runs to the end of January: until then they sign in and get messages.
    school.leaves(NOVAK, "2030-10-01")
    assert school.family_of(NOVAK)["left_on"] == "2030-10-01"
    assert parent.get("/api/school/my/family").status_code == 200
    assert school.written(NOVAK)

    school.now_is("2031-02-01T10:00")
    school.jobs()
    assert not school.ask_link(NOVAK)
    assert school.written(NOVAK) == []
    assert school.written(SMITH)

    school.leaves(NOVAK, None)
    assert school.family_of(NOVAK)["left_on"] is None
    assert school.ask_link(NOVAK)
    assert school.written(NOVAK)


def test_a3_a_family_without_courses_stops_at_once_and_its_sessions_end(school):
    parent = school.sign_in_parent(SMITH)
    school.leaves(SMITH, "2030-08-20")
    assert parent.get("/api/school/my/family").status_code == 401
    assert not school.ask_link(SMITH)
    assert school.written(SMITH) == []


def test_a3_money_to_pay_back_stays_on_the_list_after_the_family_left(school):
    school.solo()
    school.send()
    school.now_is("2030-08-25T10:00")
    school.cancel("2030-09-02", "2030-09-02")
    school.leaves(NOVAK, "2031-01-31")
    school.now_is("2031-02-10T10:00")
    school.jobs()
    [owed] = school.office.get("/api/billing/money-back").json()
    assert owed["amount"] > 0


def enforce_foreign_keys(school):
    """As PostgreSQL does, so that a deletion in the wrong order fails."""
    engine = school.world.app("school").state.sessions.kw["bind"]
    event.listen(engine, "connect", lambda c, _: c.execute("pragma foreign_keys=on"))
    engine.dispose()


def test_a4_one_year_after_leaving_the_data_is_deleted_and_invoices_stay_ten_years(school):
    invoice = lived_in(school)
    school.leaves(NOVAK, "2031-02-01")
    [family] = [f for f in school.rows("school", Family) if f.email == NOVAK]
    account = family.account_id
    logged = [m.id for m in school.rows("messages", SentMessage) if m.account_id == account]
    assert logged and (school.world.outbox / "email" / f"{logged[0]}.eml").exists()
    enforce_foreign_keys(school)

    school.now_is("2032-01-31T10:00")  # day 364
    school.jobs()
    assert school.family_of(NOVAK)

    school.now_is("2032-02-01T10:00")  # day 365
    school.jobs()
    assert school.family_of(NOVAK) is None
    assert school.family_of(SMITH)
    assert not [s for s in school.rows("school", Student) if s.id in (school.anna, school.ben)]
    assert not [x for x in school.rows("school", LessonStudent) if x.student_id == school.anna]
    assert account not in [a.id for a in school.rows("identity", Account)]
    assert account not in [c.account_id for c in school.rows("messages", Contact)]
    assert account not in [m.account_id for m in school.rows("messages", SentMessage)]
    for message in logged:
        assert not list(school.world.outbox.glob(f"*/{message}.*"))
    assert account not in [p.account_id for p in school.rows("billing", Payer)]
    assert [p.account_name for p in school.rows("billing", Payment)] == [""]

    [kept] = [i for i in school.invoices() if i["number"] == invoice["number"]]
    assert (kept["family"], kept["state"]) == ("Rodič novak", "paid")
    pdf = school.office.get(f"/api/billing/invoices/{kept['id']}/pdf").content
    assert "novak 0" in pdf_text(pdf)

    school.now_is("2040-12-31T10:00")  # the tenth year after the year of the invoice
    school.jobs()
    assert invoice["number"] in [i.number for i in school.rows("billing", Invoice)]
    school.now_is("2041-01-01T10:00")
    school.jobs()
    assert invoice["number"] not in [i.number for i in school.rows("billing", Invoice)]
    assert [i.family for i in school.rows("billing", Invoice)] == ["Rodič smith"]


def test_a5_data_of_applicants_who_never_joined_is_deleted_after_one_year(school):
    public = school.world.client("school")
    body = {
        "parent_name": "Petra Malá",
        "email": "mala@example.com",
        "phone": "+420 111",
        "language": "en",
        "child_name": "Eva Malá",
        "birth_date": "2021-05-05",
        "instrument_id": school.violin,
        "days": [0],
        "notice_seen": True,
    }
    assert public.post("/api/school/apply", json=body).status_code == 202
    school.spread()
    assert "mala@example.com" in [a.email for a in school.rows("identity", Account)]
    school.solo()  # Novak joined, without ever applying
    enforce_foreign_keys(school)

    school.now_is("2031-08-19T10:00")  # day 364
    school.jobs()
    assert school.family_of("mala@example.com")

    school.now_is("2031-08-20T10:00")  # day 365
    school.jobs()
    assert school.family_of("mala@example.com") is None
    assert school.rows("school", Application) == []
    assert "mala@example.com" not in [a.email for a in school.rows("identity", Account)]
    assert "mala@example.com" not in [c.email for c in school.rows("messages", Contact)]
    # Families that never applied are not applicants.
    assert school.family_of(NOVAK) and school.family_of(SMITH)


def test_a1_the_download_says_to_try_again_when_a_service_does_not_answer(school):
    def down(*args):
        raise OSError("no answer")

    parent = at(school.world, "school", school.sign_in_parent(NOVAK))
    school.world.app("school").state.fetch = down
    response = parent.get("/api/school/my/download")
    assert (response.status_code, response.json()["detail"]) == (503, "try_again")
