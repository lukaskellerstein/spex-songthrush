#!/usr/bin/env python3
"""End to end through the gateway, against a running system with fresh sample data.

    python3 ops/e2e.py http://localhost:8080 DIRECTOR_PASSWORD SAMPLE_PASSWORD

It creates data. Use it on a throwaway system only.
"""
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from http.cookiejar import CookieJar

BASE, DIRECTOR_PW, SAMPLE_PW = sys.argv[1:4]
OUTBOX = pathlib.Path(__file__).resolve().parent.parent / "outbox"


class Client:
    def __init__(self):
        self.open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())).open

    def __call__(self, path, body=None, method=None, expect=200, headers=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(f"{BASE}{path}", data=data, method=method or ("POST" if data else "GET"),
                                         headers={"Content-Type": "application/json", **(headers or {})})
        try:
            response = self.open(request, timeout=30)
            status, raw = response.status, response.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        assert status == expect, f"{path}: {status} {raw[:300]!r}"
        try:
            return json.loads(raw)
        except ValueError:
            return raw.decode("utf-8-sig")


def wait(what, fn, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        if result := fn():
            return result
        time.sleep(0.5)
    raise AssertionError(f"timed out: {what}")


def mails(to, kind="email"):
    files = (OUTBOX / kind).glob("*") if (OUTBOX / kind).exists() else []
    return [t for f in sorted(files, key=lambda f: f.stat().st_mtime) if f"To: {to}\n" in (t := f.read_text())]


def staff(email, password):
    c = Client()
    c("/api/identity/login", {"email": email, "password": password})
    return c


def step(text):
    print("ok:", text)


anonymous = Client()
assert "<div id=\"root\">" in anonymous("/")
assert "<div id=\"root\">" in anonymous("/signin/abc")
forged = {"X-User-Id": "x", "X-Role": "director", "X-Family-Id": "x"}
for path in ("/api/school/families", "/api/billing/invoices", "/api/messages/log", "/api/identity/accounts"):
    anonymous(path, expect=401, headers=forged)
anonymous("/internal/session")  # falls through to the web app, never to identity
step("web served; forged role headers are ignored")

for _ in range(30):  # a whole school behind one address, e.g. on invoice day
    anonymous("/api/identity/link", {"email": "nobody@example.com"})
step("thirty sign-in requests in a row are not refused")

director = staff("director@example.com", DIRECTOR_PW)
office = staff("office1@example.com", SAMPLE_PW)
setup = office("/api/school/setup")
today = date.fromisoformat(setup["today"])
term = setup["current_term_id"]
step(f"director and office signed in; today {today}")

email = f"e2e-{int(time.time())}@example.com"
violin = next(c for c in setup["courses"] if c["instrument"] == "violin")
anonymous("/api/school/public/applications", {
    "parent_name": "Zkušební Rodina", "email": email, "phone": "+420 700 000 001", "language": "en",
    "child_name": "Ela", "birth_date": "2016-04-04", "course_id": violin["id"], "duration": 45,
    "preferred": "afternoons", "experience": ""})
application = next(a for a in office("/api/school/applications") if a["family"]["email"] == email)

offered = None
for teacher in (t for t in setup["teachers"]):
    for room in setup["rooms"]:
        for weekday, start in [(w, f"{h}:00") for w in (3, 4, 0, 1, 2) for h in (19, 18, 14, 15)]:
            if offered:
                break
            body = {"term_id": term, "teacher_id": teacher["id"], "room_id": room["id"], "weekday": weekday,
                    "start": start}
            try:
                office(f"/api/school/applications/{application['id']}/offer-individual", body)
                offered = (teacher, room, weekday)
            except AssertionError:
                pass
        if offered:
            break
    if offered:
        break
assert offered, "no free place found"
teacher_account = offered[0]
wait("offer email", lambda: [m for m in mails(email) if "place" in m.lower()])
step("applied, place offered, offer emailed")

parent = Client()
wait("account for the family", lambda: (parent("/api/identity/link", {"email": email}), mails(email))
     and [m for m in mails(email) if "/signin/" in m])
token = re.search(r"/signin/(\S+)", [m for m in mails(email) if "/signin/" in m][-1]).group(1)
parent("/api/identity/link/consume", {"token": token})
me = parent("/api/school/me")
offer = next(e for e in me["enrolments"] if e["status"] == "offered")
parent(f"/api/school/me/enrolments/{offer['id']}/accept", method="POST")
parent("/api/school/families", expect=403)
step("parent signed in by emailed link and accepted")

preview = wait("billing knows the place", lambda: [p for p in office(f"/api/billing/preview?term_id={term}")
                                                   if p["family_name"] == "Zkušební Rodina"] and
               office(f"/api/billing/preview?term_id={term}"))
sent = office("/api/billing/send", {"term_id": term})["sent"]
assert sent == len(preview) and office("/api/billing/send", {"term_id": term})["sent"] == 0
invoices = office("/api/billing/invoices")
numbers = sorted(i["number"] for i in invoices)
assert numbers == [f"{today.year}-{n:04d}" for n in range(1, sent + 1)], numbers[:5]
step(f"{sent} invoices sent, numbered without gaps; second press sends none")

mine = parent("/api/billing/me/invoices")[0]
url = parent(f"/api/billing/me/invoices/{mine['id']}/card", method="POST")["url"]
parent(f"/api/billing{url.replace('/pay/fake', '/fake-card')}", {"outcome": "paid"})
assert parent("/api/billing/me/invoices")[0]["paid_on"]
wait("invoice email", lambda: [m for m in mails(email) if mine["number"] in m])
step(f"paid {mine['total']} CZK by the fake card; invoice emailed")

other = next(i for i in invoices if i["family_email"] != email and i["total"] > 0)
bank = ("date;amount;currency;variable_symbol;account_name;message\n"
        f"{today};{other['total']}.00;CZK;{other['vs']};Test;ok\n{today};5.00;CZK;;Nobody;?\n")
assert office("/api/billing/bank-import", {"content": bank}) == {"matched": 1, "unmatched": 1, "duplicates": 0}
assert office("/api/billing/bank-import", {"content": bank})["duplicates"] == 2
step("bank file matched one, listed one, and loading it again changed nothing")

lesson = next(x for x in parent("/api/school/me")["lessons"] if date.fromisoformat(x["date"]) > today + timedelta(2))
parent(f"/api/school/me/lessons/{lesson['participant_id']}/excuse", method="POST")
accounts = office("/api/identity/accounts")
teacher_email = next(a["email"] for a in accounts if a["id"] == teacher_account["id"])
teacher = staff(teacher_email, SAMPLE_PW)
free = None
for offset in range(3, 40):
    for room in setup["rooms"]:
        try:
            free = teacher("/api/school/teacher/freetimes", {
                "room_id": room["id"], "date": str(today + timedelta(offset)), "start": "13:00", "duration": 45})
            break
        except AssertionError:
            pass
    if free:
        break
assert free
entitlement = parent("/api/school/me")["makeups"][0]
parent("/api/school/me/makeups", {"participant_id": entitlement["participant_id"], "free_time_id": free["id"]})
wait("make-up email", lambda: [m for m in mails(email) if "Make-up lesson" in m])
step("excused, teacher offered a time, make-up booked and emailed")

todays = office(f"/api/school/lessons?first={today}&last={today}")
target = next((x for x in todays if x["state"] == "scheduled" and x["participants"]
               and not any(p["mark"] for p in x["participants"])), None)
if target:
    before = len(list((OUTBOX / "sms").glob("*"))) if (OUTBOX / "sms").exists() else 0
    office(f"/api/school/lessons/{target['id']}/cancel", {"by": "teacher"})
    wait("sms", lambda: (OUTBOX / "sms").exists() and len(list((OUTBOX / "sms").glob("*"))) > before)
    step("same-day cancellation sent a text message")
else:
    print("skipped: no lesson today to cancel")

last_month = today.replace(day=1) - timedelta(1)
y, m = last_month.year, last_month.month
state = office(f"/api/billing/payroll?year={y}&month={m}")
if not state["closed"]:
    assert state["unmarked"] == 0 and state["rows"], state
    office("/api/billing/payroll/close", {"year": y, "month": m})
assert "odměna" in office(f"/api/billing/payroll/file?year={y}&month={m}")
past = office(f"/api/school/lessons?first={y}-{m:02d}-01&last={last_month}")[0]
wait("school learns the month is closed", lambda: office(
    f"/api/school/lessons?first={past['date']}&last={past['date']}")[0]["month_closed"])
office(f"/api/school/participants/{past['participants'][0]['id']}/mark", {"mark": "excused"}, expect=400)
step(f"month {y}-{m:02d} closed, file downloaded, marks locked")

counted = office("/api/messages/bulk", {"audience": "school", "subject_cs": "a", "body_cs": "b",
                                        "subject_en": "c", "body_en": "d"})["families"]
assert counted >= 40
stats = director(f"/api/school/stats?term_id={term}")
overview = director("/api/billing/overview")
assert stats["rooms"] and overview["unpaid_count"] > 0 and overview["hours"]
for path in ("identity/export", "school/me/export", "billing/me/export", "messages/me/export"):
    assert parent(f"/api/{path}")
step(f"bulk email to {counted} families; director numbers; parent export")
first = today + timedelta(60)
hall = next(r for r in setup["rooms"] if r["is_hall"])
office("/api/school/summer", {"first_day": str(first), "room_id": hall["id"], "price": 3500}, expect=403)
summer = director("/api/school/summer", {"first_day": str(first), "room_id": hall["id"], "price": 3500})
visitor = f"summer-{int(time.time())}@example.com"
booking = anonymous(f"/api/school/public/summer/{summer['id']}/bookings", {
    "parent_name": "Letní Rodina", "email": visitor, "phone": "+420 700 000 002", "language": "en",
    "child_name": "Max", "birth_date": str(first.replace(year=first.year - 9, day=1))})["booking_id"]


def checkout():
    try:
        return anonymous(f"/api/billing/public/summer/{booking}/card", method="POST")["url"]
    except AssertionError:
        return None


url = wait("billing hears of the booking", checkout)
anonymous(f"/api/billing/public/fake-card/{url.rsplit('/', 1)[1]}", {"outcome": "paid"})
wait("the place is booked", lambda: next(c for c in office("/api/school/summer")
                                         if c["id"] == summer["id"])["booked"] == 1)
wait("booking email", lambda: [m for m in mails(visitor) if "place is booked" in m])
assert "<div id=\"root\">" in anonymous(url)
step("a visitor booked the summer course, paid by card and got the email")

statuses = []
for _ in range(60):  # invalid on purpose: nothing is stored, the limit is what is tested
    try:
        anonymous("/api/school/public/applications", {"x": 1}, expect=422)
        statuses.append(422)
    except AssertionError:
        statuses.append(429)
assert 429 in statuses, statuses
step("a flood of applications is slowed down")
print("ALL END-TO-END CHECKS PASSED")
