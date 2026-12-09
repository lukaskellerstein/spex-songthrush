from datetime import date, datetime, timedelta

from school import DIRECTOR, OFFICE, School

START = date(2027, 7, 12)  # a Monday
PRICE = 3500


def course(s, start=START, price=PRICE):
    id = s.post("/office/summer-courses", {"start": start.isoformat()})["id"]
    if price:
        s.w.call(DIRECTOR, "PUT", "billing", f"/director/summer-courses/{id}/price", json={"price": price})
    return id


def family(s, n, birth="2018-03-03", language="cs"):
    """A family known to the school; returns the parent and the child."""
    email = f"f{n}@example.com"
    application = s.apply(email, f"Kid{n}", birth=birth, language=language)
    s.post(f"/office/applications/{application}/trial", {
        "date": (date(2027, 5, 10) + timedelta(weeks=n // 5, days=n % 5)).isoformat(), "start": "15:00",
        "teacher_id": s.eva.id, "room_id": s.piano})
    app = next(a for a in s.applications() if a["id"] == application)
    return s.parent(email), app["child_id"]


def book(s, parent, child, course_id, expect=200):
    return s.w.call(parent, "POST", "billing", f"/family/summer-courses/{course_id}/book", expect,
                    json={"child_id": child})


def pay(s, parent, answer, outcome="pay"):
    session = answer["url"].rsplit("/", 1)[1]
    return s.w.call(parent, "POST", "billing", f"/family/card/{session}/test-result", json={"outcome": outcome})


def office_view(s):
    return s.w.call(OFFICE, "GET", "billing", "/office/summer-courses")[0]


def daily(s, day):
    from billing_app.main import daily as run

    s.w.at(day)
    with s.w.use("billing") as db:
        run(db, day)
        db.commit()
    s.w.pump()


def mails(s, text):
    return [p for p in (s.w.outbox / "email").iterdir() if text in p.read_text()]


def test_book_pay_and_cancel_for_too_few(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch, now=datetime(2027, 5, 3, 12))
    w = s.w
    id = course(s, price=None)
    parent, child = family(s, 1, language="en")
    w.error(parent, "POST", "billing", f"/family/summer-courses/{id}/book", "summer_course_closed",
            json={"child_id": child})  # no price yet
    w.call(OFFICE, "PUT", "billing", f"/director/summer-courses/{id}/price", 403, json={"price": PRICE})
    w.call(DIRECTOR, "PUT", "billing", f"/director/summer-courses/{id}/price", json={"price": PRICE})

    declined = book(s, parent, child, id)
    assert pay(s, parent, declined, "decline")["status"] == "declined"
    assert office_view(s)["booked"] == 0 and not mails(s, "Paid by card")
    assert pay(s, parent, book(s, parent, child, id))["status"] == "paid"
    assert len(mails(s, "Paid by card: 3 500 CZK")) == 1
    book(s, parent, child, id, expect=409)
    assert s.invoices(parent) == []  # no invoice

    for n in range(2, 6):  # five paid places in all
        other, kid = family(s, n)
        pay(s, other, book(s, other, kid, id))

    daily(s, START - timedelta(days=8))
    assert not office_view(s)["cancelled"]
    daily(s, START - timedelta(days=7))
    daily(s, START - timedelta(days=6))
    view = office_view(s)
    assert view["cancelled"] and view["cancel_reason"] == "too_few"
    assert [b["status"] for b in view["bookings"]] == ["refunded"] * 5
    assert len(mails(s, "goes back to the card")) == 1 and len(mails(s, "vracíme na kartu, kterou")) == 4
    book(s, parent, child, id, expect=409)
    assert w.call(parent, "GET", "billing", "/family/summer-courses")["courses"][0]["cancelled"]
    assert w.call(parent, "GET", "billing", "/export/me")["summer_course_bookings"]


def test_six_go_ahead_twelve_at_most_and_ages(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch, now=datetime(2027, 5, 3, 12))
    w = s.w
    id = course(s)
    young, kid = family(s, 20, birth="2020-07-13")  # 7 the day after the start
    w.error(young, "POST", "billing", f"/family/summer-courses/{id}/book", "wrong_age", json={"child_id": kid})
    old, teen = family(s, 21, birth="2014-07-12")  # 13 on the first day
    w.error(old, "POST", "billing", f"/family/summer-courses/{id}/book", "wrong_age", json={"child_id": teen})

    people = [family(s, n) for n in range(1, 14)]
    for parent, child in people[:6]:
        pay(s, parent, book(s, parent, child, id))
    daily(s, START - timedelta(days=7))
    assert office_view(s)["confirmed"] and not office_view(s)["cancelled"]

    # Booking goes on after the decision; a place is held while the parent pays.
    for parent, child in people[6:11]:
        pay(s, parent, book(s, parent, child, id))
    slow, slow_child = people[11]
    held = book(s, slow, slow_child, id)
    late, late_child = people[12]
    w.error(late, "POST", "billing", f"/family/summer-courses/{id}/book", "summer_course_full",
            json={"child_id": late_child})
    # After half an hour the place is free; the slow payment then gets its money back.
    w.at(w.now.date(), 13)
    pay(s, late, book(s, late, late_child, id))
    assert pay(s, slow, held)["status"] == "refunded"
    assert office_view(s)["booked"] == 12
    assert len(mails(s, "kurz je už plný")) == 1
    book(s, slow, slow_child, id, expect=409)
    w.at(START)
    w.error(OFFICE, "POST", "billing", f"/office/summer-courses/{id}/cancel", "in_the_past")


def test_the_hall_and_a_failed_refund(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch, now=datetime(2027, 5, 3, 12))
    w = s.w
    parent, child = family(s, 1)
    s.post("/office/summer-courses", {"start": "2027-05-10"}, expect=409)  # less than 8 days ahead
    id = course(s)
    s.post("/office/summer-courses", {"start": (START + timedelta(days=4)).isoformat()}, expect=409)
    concert = s.post("/office/concerts", {"title": "Morning", "date": START.isoformat(), "start": "11:00",
                                          "duration": 60})["id"]
    w.call(OFFICE, "PUT", "school", f"/office/concerts/{concert}/program",
           json=[{"child_id": child, "teacher_id": s.eva.id, "piece": "x"}])
    w.error(OFFICE, "POST", "school", f"/office/concerts/{concert}/book", "room_busy")

    pay(s, parent, book(s, parent, child, id))
    from billing_app import cards

    def broken(self, session_id, amount):
        raise RuntimeError("the provider is down")

    with monkeypatch.context() as m:
        m.setattr(cards.TestCardProvider, "refund", broken)
        w.call(OFFICE, "POST", "billing", f"/office/summer-courses/{id}/cancel")
    assert office_view(s)["bookings"][0]["status"] == "refund_due"
    daily(s, w.now.date() + timedelta(days=1))
    assert office_view(s)["bookings"][0]["status"] == "refunded"
    w.call(OFFICE, "POST", "school", f"/office/concerts/{concert}/book")  # the hall is free again

