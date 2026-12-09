"""One story through the real gateway, services, PostgreSQL and NATS. Run by e2e/run.sh.

The sample school year is 2026/27, so the story reads the dates from the system instead of
assuming what today is.
"""
import email
import email.policy
import os
import re
import subprocess
import time
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest

BASE = f"http://localhost:{os.environ['SONGTHRUSH_PORT']}"
OUTBOX = Path(os.environ["OUTBOX_PATH"])
PASSWORD = os.environ["ST_PASSWORD"]


def client() -> httpx.Client:
    return httpx.Client(base_url=BASE, timeout=60)


def ok(response: httpx.Response):
    assert response.status_code == 200, f"{response.request.url}: {response.status_code} {response.text}"
    return response.json() if "json" in response.headers.get("content-type", "") else response.text


def staff(address: str) -> httpx.Client:
    c = client()
    ok(c.post("/api/identity/auth/login", json={"email": address, "password": PASSWORD}))
    return c


def eventually(check, seconds=90):
    """Events take a moment to arrive."""
    end = time.time() + seconds
    while True:
        try:
            result = check()
            if result:
                return result
        except AssertionError:
            if time.time() > end:
                raise
        assert time.time() < end, "did not happen in time"
        time.sleep(0.5)


def emails(to: str) -> list:
    found = []
    for path in sorted((OUTBOX / "email").glob("*.eml")):
        message = email.message_from_bytes(path.read_bytes(), policy=email.policy.default.clone(utf8=True))
        if message["To"] == to:
            found.append(message)
    return found


def sign_in_parent(address: str) -> httpx.Client:
    c = client()
    before = len([m for m in emails(address) if "/signin/verify#" in m.get_content()])

    def link():
        ok(c.post("/api/identity/auth/link", json={"email": address, "language": "cs"})) if not asked else None
        asked.append(1)
        found = [m for m in emails(address) if "/signin/verify#" in m.get_content()]
        return len(found) > before and re.search(r"verify#(\S+)", found[-1].get_content()).group(1)

    asked: list = []
    token = eventually(link)
    ok(c.post("/api/identity/auth/link/verify", json={"token": token}))
    assert c.post("/api/identity/auth/link/verify", json={"token": token}).status_code == 401  # once only
    return c


@pytest.fixture(scope="module")
def office():
    return staff("kancelar1@songthrush.example")


@pytest.fixture(scope="module")
def director():
    return staff("reditel@songthrush.example")


def term_one(office):
    return ok(office.get("/api/school/office/terms"))["terms"][0]


def test_the_web_pages_are_served():
    for path in ("/", "/apply", "/signin", "/portal"):
        page = client().get(path)
        assert page.status_code == 200 and '<div id="root">' in page.text
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert client().get("/api/school/office/families").status_code == 401


def test_sample_data_reached_every_service(office, director):
    places = ok(office.get("/api/school/office/places"))
    assert len(places["buildings"]) == 2 and len(places["rooms"]) == 11
    assert len(ok(office.get("/api/school/office/teachers"))) == 22
    assert len(ok(office.get("/api/school/office/families"))) >= 40
    term = term_one(office)

    def billed():
        drafts = ok(office.get(f"/api/billing/office/invoicing/{term['id']}"))["invoices"]
        families = [f for f in ok(office.get("/api/school/office/families")) if f["children"]]
        # Families that are only waiting have no course to pay.
        return len(drafts) >= 38 and len(drafts) <= len(families)

    eventually(billed)
    assert ok(director.get(f"/api/school/office/stats?term_id={term['id']}"))["rooms"]
    teacher = staff("ucitel01@songthrush.example")
    assert ok(teacher.get("/api/school/teacher/students"))
    assert teacher.get("/api/school/office/families").status_code == 403
    assert teacher.get("/api/billing/office/invoices").status_code == 403


def test_invoices_bank_file_card_and_download(office):
    term = term_one(office)
    issued = ok(office.post(f"/api/billing/office/invoicing/{term['id']}", json={}))
    numbers = issued["numbers"]
    year = numbers[0][:4]
    assert numbers == [f"{year}-{n:04d}" for n in range(1, len(numbers) + 1)]
    invoices = ok(office.get("/api/billing/office/invoices"))[::-1]
    first, second = invoices[0], invoices[1]
    content = ("date;amount;currency;variable_symbol;account_name;message\n"
               f"2026-09-03;{first['total']}.00;CZK;{first['variable_symbol']};Nováková Jana;škola\n"
               "2026-09-04;5400.00;CZK;;Petr Dvorak;skola hudby\n").encode()
    result = ok(office.post("/api/billing/office/bank-statement", files={"file": ("v.csv", content)}))
    assert (result["paid"], result["to_sort"]) == (1, 1)

    families = {f["id"]: f for f in ok(office.get("/api/school/office/families"))}
    address = families[second["family_id"]]["email"]
    eventually(lambda: any(second["number"] in m["Subject"] for m in emails(address)))
    parent = sign_in_parent(address)
    assert ok(parent.get("/api/identity/me"))["role"] == "parent"
    mine = ok(parent.get("/api/billing/family/invoices"))
    assert [x["number"] for x in mine["invoices"]] == [second["number"]] and mine["card_test_mode"]
    url = ok(parent.post(f"/api/billing/family/invoices/{second['id']}/pay-card"))["url"]
    ok(parent.post(f"/api/billing/family/card/{url.rsplit('/', 1)[1]}/test-result", json={"outcome": "pay"}))
    assert ok(parent.get("/api/billing/family/invoices"))["invoices"][0]["status"] == "paid"
    for service in ("identity", "school", "billing", "messages"):
        assert ok(parent.get(f"/api/{service}/export/me"))
    choices = ok(parent.get("/api/messages/preferences"))
    ok(parent.put("/api/messages/preferences", json=choices | {"announcements": False}))
    assert parent.get("/api/school/office/families").status_code == 403


def test_apply_offer_accept(office):
    course = ok(client().get("/api/school/public/courses"))
    assert len(course["groups"]) == 7
    ok(client().post("/api/school/public/applications", json={
        "parent_name": "New Parent", "email": "new@example.com", "phone": "+420 600 000 000", "language": "en",
        "first_name": "Nova", "last_name": "Parent", "birth_date": "2017-04-04", "instrument": "violin",
        "duration": 30}))
    app = [a for a in ok(office.get("/api/school/office/applications")) if a["email"] == "new@example.com"][0]
    term = term_one(office)
    places = ok(office.get("/api/school/office/places"))
    teachers = [t for t in ok(office.get("/api/school/office/teachers")) if "violin" in t["teaches"]]
    start = max(date.today(), date.fromisoformat(term["start"])).isoformat()
    done = False
    for teacher in teachers:
        for hours in teacher["availability"]:
            for room in [r for r in places["rooms"] if r["building_id"] == hours["building_id"]]:
                for time_ in (hours["start"], "16:30", "18:30"):
                    if done:
                        break
                    response = office.post(f"/api/school/office/applications/{app['id']}/offer", json={
                        "term_id": term["id"], "start_date": start, "teacher_id": teacher["id"],
                        "room_id": room["id"], "weekday": hours["weekday"], "start": time_})
                    done = response.status_code == 200
    assert done, "no free place found in the sample timetable"
    eventually(lambda: any("A place is offered" in m["Subject"] for m in emails("new@example.com")))
    parent = sign_in_parent("new@example.com")
    offer = ok(parent.get("/api/school/family"))["offers"][0]
    ok(parent.post(f"/api/school/family/offers/{offer['id']}/accept"))
    portal = ok(parent.get("/api/school/family"))
    assert portal["enrolments"] and portal["lessons"]


def test_same_day_cancellation_sends_a_text(office):
    today = date.today()
    lessons = ok(office.get(f"/api/school/office/lessons?first={today}&last={today + timedelta(days=21)}"))
    lesson = next(x for x in lessons if x["students"] and not x["cancelled_by"] and not x["marked"])
    texts = len(list((OUTBOX / "sms").glob("*.txt"))) if (OUTBOX / "sms").exists() else 0
    ok(office.post(f"/api/school/office/lessons/{lesson['id']}/cancel", json={"by": "teacher"}))
    eventually(lambda: any("cancelled" in m["category"] for m in ok(office.get("/api/messages/office/messages"))))
    if lesson["date"] == today.isoformat():
        eventually(lambda: len(list((OUTBOX / "sms").glob("*.txt"))) > texts)


def test_close_a_month(office):
    term = term_one(office)
    month = term["start"][:7]
    if date.fromisoformat(term["start"]) + timedelta(days=45) > date.today():
        pytest.skip("the first month of the sample year is not over yet")
    eventually(lambda: not ok(office.get(f"/api/billing/office/pay/{month}"))["unmarked"])
    ok(office.post(f"/api/billing/office/pay/{month}/close"))
    assert "odměna CZK" in ok(office.get(f"/api/billing/office/pay/{month}/export.csv"))
    lessons = ok(office.get(f"/api/school/office/lessons?first={month}-01&last={month}-28"))
    marked = next(x for x in lessons if x["marked"] and x["students"])

    def locked():  # the school hears about the closed month by an event
        response = office.post(f"/api/school/lessons/{marked['id']}/mark", json={"cancelled": True})
        return response.status_code == 409 and response.json()["detail"]["code"] == "month_closed"

    time.sleep(3)
    assert locked()


def test_summer_course(office, director):
    start = date.today() + timedelta(days=30)
    id = ok(office.post("/api/school/office/summer-courses", json={"start": start.isoformat()}))["id"]
    eventually(lambda: any(c["id"] == id for c in ok(office.get("/api/billing/office/summer-courses"))))
    ok(director.put(f"/api/billing/director/summer-courses/{id}/price", json={"price": 3500}))
    families = ok(office.get("/api/school/office/families"))
    family, child = next(
        (f, c) for f in families for c in f["children"]
        if f["email"].startswith("rodina") and 7 <= (start - date.fromisoformat(c["birth_date"])).days // 366 <= 11)
    parent = sign_in_parent(family["email"])
    url = ok(parent.post(f"/api/billing/family/summer-courses/{id}/book", json={"child_id": child["id"]}))["url"]
    result = ok(parent.post(f"/api/billing/family/card/{url.rsplit('/', 1)[1]}/test-result", json={"outcome": "pay"}))
    assert result["status"] == "paid"
    sent = lambda category: any(m["category"] == category and m["to"] == family["email"]
                                for m in ok(office.get("/api/messages/office/messages")))
    eventually(lambda: sent("summer_booked"))
    ok(office.post(f"/api/billing/office/summer-courses/{id}/cancel"))
    eventually(lambda: sent("summer_cancelled"))
    course = next(c for c in ok(office.get("/api/billing/office/summer-courses")) if c["id"] == id)
    assert [b["status"] for b in course["bookings"]] == ["refunded"]


def songthrush(*args) -> str:
    return subprocess.run(["./songthrush", *args], check=True, capture_output=True, text=True).stdout


def test_backup_and_restore():
    songthrush("backup")
    name = [x for x in songthrush("backups").split() if x.startswith("20")][-1]
    office = staff("kancelar1@songthrush.example")
    before = len(ok(office.get("/api/school/office/applications")))
    ok(client().post("/api/school/public/applications", json={
        "parent_name": "Later", "email": "later@example.com", "phone": "+420 600 000 001", "language": "cs",
        "first_name": "Later", "last_name": "Parent", "birth_date": "2015-01-01", "instrument": "cello",
        "duration": 45}))
    assert len(ok(office.get("/api/school/office/applications"))) == before + 1
    songthrush("restore", name, "--yes")
    office = eventually(lambda: staff("kancelar1@songthrush.example"))
    assert len(ok(office.get("/api/school/office/applications"))) == before
    assert any("before-restore" in x for x in songthrush("backups").split())
    # Events still flow after the restore.
    family = next(f for f in ok(office.get("/api/school/office/families")) if f["children"])
    parent = sign_in_parent(family["email"])
    assert ok(parent.get("/api/school/family"))["children"]
