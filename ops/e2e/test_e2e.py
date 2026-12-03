"""The whole path through the gateway (AD-13), on a fresh stack with the sample data:
apply, offer, accept, lessons, attendance, invoice, bank payment, month close, and the
message files. Run by `scripts/test.sh e2e`; it only talks HTTP to the gateway and reads
the message files. The steps build on each other, so the first failure stops the run.
"""

import email
import http.cookiejar
import json
import os
import re
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from email.policy import default as mail_policy
from pathlib import Path

BASE = os.environ.get("E2E_BASE_URL", "http://gateway:8080")
OUTBOX = Path(os.environ.get("E2E_OUTBOX", "/outbox"))
PASSWORD = os.environ.get("E2E_PASSWORD", "")
PARENT = "e2e.parent@example.com"
CHILD = "Ema Zkoušková"
MONTH = "2026-09"


class Client:
    """One browser: its own cookies."""

    def __init__(self) -> None:
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

    def call(self, method: str, path: str, body=None, *, expect=200, content_type=None):
        data = body
        if body is not None and content_type is None:
            data, content_type = json.dumps(body).encode(), "application/json"
        headers = {"X-Requested-With": "songthrush"}
        if content_type:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
        try:
            with self.opener.open(request, timeout=60) as response:
                status, raw, kind = response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            status, raw, kind = error.code, error.read(), error.headers
        if status != expect:
            raise AssertionError(f"{method} {path}: {status}, not {expect}: {raw[:500]!r}")
        if kind.get_content_type() == "application/json":
            return json.loads(raw)
        return raw

    def get(self, path: str, **kw):
        return self.call("GET", path, **kw)

    def post(self, path: str, body=None, **kw):
        return self.call("POST", path, body, **kw)

    def sign_in(self, address: str) -> "Client":
        self.post("/api/identity/signin/password", {"email": address, "password": PASSWORD})
        return self


def wait_for(what: str, found, seconds: float = 60):
    """Poll until `found()` gives something: events and messages travel on their own."""
    deadline = time.monotonic() + seconds
    while True:
        result = found()
        if result:
            return result
        if time.monotonic() > deadline:
            raise AssertionError(f"waited {seconds:.0f}s for {what}")
        time.sleep(0.5)


def mails(address: str) -> list[tuple[str, str]]:
    """(subject, text) of the e-mail files addressed to `address`, oldest first."""
    result = []
    for path in sorted(OUTBOX.glob("email/*.eml")):
        message = email.message_from_bytes(path.read_bytes(), policy=mail_policy)
        if address in str(message["To"]):
            result.append((str(message["Subject"]), message.get_content()))
    return result


def wait_for_mail(what: str, address: str, containing: str) -> tuple[str, str]:
    def found():
        return next((m for m in reversed(mails(address)) if containing in m[0] + m[1]), None)

    return wait_for(what, found)


class WholePath(unittest.TestCase):
    state: dict = {}

    @classmethod
    def setUpClass(cls):
        assert PASSWORD, "E2E_PASSWORD (printed by scripts/sample-data.sh) is not set"
        cls.office = Client().sign_in("kancelar@example.com")
        cls.director = Client().sign_in("reditel@example.com")
        cls.parent = Client()

    def test_01_the_sample_school(self):
        buildings = self.office.get("/api/school/buildings")
        self.assertEqual(len(buildings), 2)
        self.assertEqual(sum(len(b["rooms"]) for b in buildings), 11)
        teachers = self.office.get("/api/school/teachers")
        self.assertEqual(len(teachers), 22)
        self.assertEqual(len(self.office.get("/api/school/families")), 40)
        year = next(y for y in self.office.get("/api/school/years") if y["name"] == "2026/27")
        self.assertEqual(
            [(t["start"], t["end"]) for t in year["terms"]],
            [("2026-09-01", "2027-01-31"), ("2027-02-01", "2027-06-30")],
        )
        self.assertEqual(
            [(b["start"], b["end"]) for b in year["breaks"]],
            [
                ("2026-10-29", "2026-10-30"),
                ("2026-12-23", "2027-01-03"),
                ("2027-01-29", "2027-01-29"),
                ("2027-03-08", "2027-03-12"),
                ("2027-03-25", "2027-03-25"),
            ],
        )
        prices = self.office.get(f"/api/school/years/{year['id']}/prices")
        self.assertEqual(prices["individual"], {"30": 5400, "45": 7800, "60": 10200})
        self.assertEqual(sorted(set(prices["groups"].values())), [2400, 2900, 3200])

    def test_02_a_new_family_applies(self):
        Client().post(
            "/api/school/apply",
            {
                "language": "cs",
                "parent_name": "Zkušební Rodič",
                "email": PARENT,
                "phone": "+420 700 000 000",
                "student_name": CHILD,
                "birth_date": "2017-05-05",
                "instrument": "piano",
                "minutes": 30,
            },
            expect=201,
        )
        applications = self.office.get("/api/school/applications")
        mine = [a for a in applications if a["family"]["email"] == PARENT]
        self.assertEqual([a["status"] for a in mine], ["new"])
        self.state["application"] = mine[0]
        self.state["family_id"] = mine[0]["family"]["id"]

    def _start_date(self) -> str:
        """Today or later, in a term with weeks left; a further year if the sample's is over."""
        soon = date.today() + timedelta(days=1)

        def usable():
            for year in self.office.get("/api/school/years"):
                for term in year["terms"]:
                    start = max(soon, date.fromisoformat(term["start"]))
                    if date.fromisoformat(term["end"]) >= start + timedelta(days=21):
                        return start.isoformat()
            return None

        if found := usable():
            return found
        latest = max(self.office.get("/api/school/years"), key=lambda y: y["name"])
        first = max(int(latest["name"][:4]) + 1, soon.year - (soon.month < 7))
        year = self.office.post(
            "/api/school/years",
            {
                "name": f"{first}/{(first + 1) % 100:02}",
                "terms": [
                    {"start": f"{first}-09-01", "end": f"{first + 1}-01-31"},
                    {"start": f"{first + 1}-02-01", "end": f"{first + 1}-06-30"},
                ],
            },
            expect=201,
        )
        self.director.post(f"/api/school/years/{year['id']}/prices/copy")
        return usable()

    def test_03_the_office_offers_a_place(self):
        application = self.state["application"]["id"]
        start_date = self._start_date()
        courses = self.office.get("/api/school/courses")
        course = next(c for c in courses if c.get("instrument") == "piano" and c["minutes"] == 30)
        buildings = {b["id"]: b for b in self.office.get("/api/school/buildings")}
        for teacher in self.office.get("/api/school/teachers"):
            if "piano" not in teacher["instruments"]:
                continue
            for slot in teacher["availability"]:
                rooms = [r for r in buildings[slot["building_id"]]["rooms"] if r["piano"]]
                for room in rooms:
                    for hour in range(int(slot["from"][:2]), int(slot["to"][:2])):
                        body = {
                            "start_date": start_date,
                            "course_id": course["id"],
                            "teacher_id": teacher["id"],
                            "room_id": room["id"],
                            "weekday": slot["weekday"],
                            "start": f"{hour:02}:00",
                        }
                        offered = self._try_offer(application, body)
                        if offered:
                            self.state["offer"] = offered["offer"]
                            self.state["teacher"] = teacher
                            wait_for_mail("the offer e-mail", PARENT, CHILD)
                            return
        self.fail("no free time for a piano lesson")

    def _try_offer(self, application: str, body: dict):
        try:
            return self.office.post(
                f"/api/school/applications/{application}/offer", body, expect=201
            )
        except AssertionError as error:
            if ": 409," in str(error) or ": 422," in str(error):
                return None  # taken or outside hours: the next time
            raise

    def test_04_the_parent_signs_in_and_accepts(self):
        def token():
            for _, text in reversed(mails(PARENT)):
                if found := re.search(r"/signin/link#token=([A-Za-z0-9_\-%.~]+)", text):
                    return urllib.parse.unquote(found.group(1))
            return None

        # Identity learns of the new family by an event; until then a request sends
        # nothing. So ask again, within the limit of requests per address.
        for _ in range(3):
            Client().post("/api/identity/signin/link-request", {"email": PARENT}, expect=202)
            try:
                link = wait_for("the sign-in link e-mail", token, seconds=20)
                break
            except AssertionError:
                continue
        else:
            self.fail("no sign-in link e-mail arrived")
        self.parent.post("/api/identity/signin/link", {"token": link})
        self.parent.post(f"/api/school/family/offers/{self.state['offer']['id']}/accept")
        lessons = self.parent.get("/api/school/family/lessons")["lessons"]
        self.assertTrue(lessons, "no dated lessons")
        self.assertTrue(all(row["student_name"] == CHILD for row in lessons))
        self.assertGreaterEqual(lessons[0]["date"], self.state["offer"]["start_date"])
        self.state["lessons"] = lessons

    def test_05_the_invoice(self):
        family_id = self.state["family_id"]

        def term():
            first = self.state["lessons"][0]["date"]
            for found in self.office.get("/api/billing/terms"):
                if found["start"] <= first <= found["end"]:
                    preview = self.office.get(
                        f"/api/billing/invoices/preview?term_id={found['term_id']}"
                    )
                    if any(f["family_id"] == family_id for f in preview["families"]):
                        return found["term_id"]
            return None

        term_id = wait_for("billing to hear of the enrolment", term)
        self.office.post("/api/billing/invoices/issue", {"term_id": term_id})
        invoices = self.office.get("/api/billing/invoices")
        mine = [i for i in invoices if i["family_id"] == family_id]
        self.assertEqual([i["state"] for i in mine], ["unpaid"])
        self.assertGreater(mine[0]["total"], 0)
        self.assertEqual([i["id"] for i in self.parent.get("/api/billing/family/invoices")],
                         [mine[0]["id"]])
        wait_for_mail("the invoice e-mail", PARENT, mine[0]["number"])
        self.state["invoice"] = mine[0]

    def test_06_the_bank_statement_pays_it(self):
        invoice = self.state["invoice"]
        statement = (
            "date;amount;currency;variable_symbol;account_name;message\n"
            f"{date.today().isoformat()};{invoice['total']};CZK;{invoice['variable_symbol']};"
            "Zkušební Rodič;školné\n"
        )
        result = self.office.post(
            "/api/billing/bank/files", statement.encode(), content_type="text/csv"
        )
        self.assertEqual((result["new"], result["paid"]), (1, 1), result)
        paid = self.office.get(f"/api/billing/invoices/{invoice['id']}")
        self.assertEqual(paid["state"], "paid")

    def _september(self, client: Client) -> list[dict]:
        return client.get(f"/api/school/lessons?from={MONTH}-01&to={MONTH}-30")

    def _mark(self, client: Client, lesson: dict) -> None:
        client.call(
            "PUT",
            f"/api/school/lessons/{lesson['id']}/marks",
            {"students": [{"student_id": s["student_id"], "mark": "attended"}
                          for s in lesson["students"]]},
        )

    def test_07_attendance_and_month_close(self):
        first = next(
            row for row in self._september(self.office)
            if row["status"] == "scheduled" and row["students"]
        )
        teachers = {t["id"]: t for t in self.office.get("/api/school/teachers")}
        self.state["teacher_client"] = Client().sign_in(teachers[first["teacher_id"]]["email"])
        self._mark(self.state["teacher_client"], first)

        refused = self.office.post(f"/api/billing/months/{MONTH}/close", expect=409)
        self.assertEqual(refused["code"], "month_unmarked")

        for lesson in self._september(self.office):
            unmarked = any(s["mark"] is None for s in lesson["students"])
            if lesson["status"] == "scheduled" and unmarked:
                self._mark(self.office, lesson)
        closed = self.office.post(f"/api/billing/months/{MONTH}/close")
        self.assertEqual(closed["month"], MONTH)
        pay = self.office.get(f"/api/billing/months/{MONTH}/pay.csv").decode("utf-8-sig")
        self.assertIn(teachers[first["teacher_id"]]["name"], pay)

    def test_08_a_cancelled_lesson_is_told(self):
        lesson = self.state["lessons"][-1]
        before = len(mails(PARENT))
        self.office.post(f"/api/school/lessons/{lesson['id']}/cancel", {"by": "school"})
        wait_for("the cancellation e-mail", lambda: len(mails(PARENT)) > before)

    def test_09_who_may_not(self):
        for path in ("/api/school/families", "/api/billing/invoices", "/api/identity/accounts"):
            for client in (self.parent, self.state["teacher_client"]):
                client.get(path, expect=403)
            Client().get(path, expect=401)


if __name__ == "__main__":
    unittest.main()
