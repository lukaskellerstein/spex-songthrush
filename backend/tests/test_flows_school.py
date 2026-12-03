from datetime import date

from school import FRI, MON, OFFICE, THU, TUE, WED, School
from st_common.auth import User


def test_joining_timetable_and_conflicts(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(MON, "14:00")
    mondays = s.lessons(last="2027-01-31")
    assert len(mondays) == 19 and "2026-09-28" not in [x["date"] for x in mondays]
    assert any(m["category"] == "offer" and "Anna" in m["subject"]
               for m in w.call(OFFICE, "GET", "messages", "/office/messages"))

    second = s.apply("b@example.com", "Bea")
    assert s.offer(second, MON, "14:15", expect=409)["detail"]["code"] == "room_busy"
    assert s.offer(second, MON, "14:15", room=s.hall, expect=409)["detail"]["code"] == "teacher_busy"
    # 14:30 ends the first lesson: the garden house needs 30 minutes' travel.
    assert s.offer(second, MON, "14:45", room=s.shed, expect=409)["detail"]["code"] == "needs_piano"
    violin = s.apply("c@example.com", "Cyril", instrument="violin")
    assert s.offer(violin, MON, "14:45", room=s.shed, expect=409)["detail"]["code"] == "teacher_travel"
    s.offer(violin, MON, "15:00", room=s.shed)
    # A place that is offered is reserved until the parent answers.
    assert s.offer(second, MON, "15:00", expect=409)["detail"]["code"] == "teacher_busy"
    drums = s.apply("d@example.com", "Dan", instrument="drums")
    assert s.offer(drums, TUE, "14:00", teacher=s.jan, room=s.plain, expect=409)["detail"]["code"] == "needs_drum_room"
    assert s.offer(drums, TUE, "20:00", teacher=s.jan, room=s.drums, expect=409)["detail"]["code"] == "building_closed"


def test_waiting_list_and_group_limits(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    course = s.post("/office/group-courses", {"name_cs": "Teorie 1", "name_en": "Theory 1", "kind": "theory",
                                              "duration": 45, "capacity": 2, "age_min": 6, "age_max": 9})["id"]
    assert s.post("/office/slots", {"term_id": s.term1, "group_course_id": course, "teacher_id": s.eva.id,
                                    "room_id": s.plain, "weekday": TUE, "start": "16:00"})
    slot = s.w.call(OFFICE, "GET", "school", f"/office/timetable?term_id={s.term1}")[0]["id"]

    def offer(app, expect=200):
        return s.post(f"/office/applications/{app}/offer",
                      {"term_id": s.term1, "start_date": "2026-09-01", "slot_id": slot}, expect)

    old = s.apply("old@example.com", "Old", group=course, birth="2010-01-01")
    assert offer(old, 409)["detail"]["code"] == "wrong_age"
    apps = [s.apply(f"p{i}@example.com", f"Kid{i}", group=course, birth="2019-01-01") for i in range(3)]
    offer(apps[0])
    offer(apps[1])
    assert offer(apps[2], 409)["detail"]["code"] == "group_full"
    s.post(f"/office/applications/{apps[2]}/waitlist")
    waiting = s.w.call(OFFICE, "GET", "school", "/office/waiting-list")
    assert waiting[0]["free_places"] == 0 and waiting[0]["applications"][0]["child"] == "Kid2 Test"
    parent = s.parent("p0@example.com")
    s.post(f"/family/offers/{s.portal(parent)['offers'][0]['id']}/decline", user=parent)
    assert s.w.call(OFFICE, "GET", "school", "/office/waiting-list")[0]["free_places"] == 1


def test_excuses_makeups_and_the_teachers_view(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(MON, "14:00")
    other, boris = s.enrol(MON, "15:00", email="x@example.com", first="Boris", teacher=s.jan,
                           instrument="violin", room=s.plain)

    # A teacher sees only their own students, and only name, contacts and notes.
    mine = w.call(s.eva, "GET", "school", "/teacher/students")
    assert [x["name"] for x in mine] == ["Anna Test"] and "birth_date" not in mine[0]
    boris_lesson = s.lesson_of(boris, "2026-09-07")
    w.call(s.eva, "POST", "school", f"/lessons/{boris_lesson['id']}/mark", 403, json={"cancelled": True})
    w.call(s.eva, "GET", "school", "/office/families", 403)
    # A parent cannot touch another family's child.
    w.call(parent, "POST", "school", f"/family/lessons/{boris_lesson['id']}/excuse", 403, json={"child_id": boris})

    # 7 September: excused in time. 14 September: too late.
    w.at(date(2026, 9, 6), 13, 0)
    first = s.lesson_of(anna, "2026-09-07")
    assert s.post(f"/family/lessons/{first['id']}/excuse", {"child_id": anna}, user=parent)["in_time"] is True
    w.at(date(2026, 9, 14), 9, 0)
    late = s.lesson_of(anna, "2026-09-14")
    assert s.post(f"/family/lessons/{late['id']}/excuse", {"child_id": anna}, user=parent)["in_time"] is False
    w.at(date(2026, 9, 14), 21, 0)
    first = s.lesson_of(anna, "2026-09-07")
    assert s.mark(s.eva, first, "not_excused", expect=409)["detail"]["code"] == "excuse_decides"
    s.mark(s.eva, first, "excused", note="Scales")
    s.mark(s.eva, s.lesson_of(anna, "2026-09-14"), "not_excused")
    assert s.portal(parent)["lessons"][0]["students"][0]["note"] == "Scales"

    # The teacher is ill for two weeks: one step, with emails; a text only for the same day.
    w.at(date(2026, 9, 21), 8, 0)
    assert s.post(f"/office/teachers/{s.eva.id}/cancel-days",
                  {"start": "2026-09-21", "end": "2026-10-05", "reason": "ill"})["cancelled"] == 2
    messages = w.call(OFFICE, "GET", "messages", "/office/messages")
    assert len([m for m in messages if m["category"] == "cancelled" and m["channel"] == "email"]) == 2
    assert len([m for m in messages if m["channel"] == "sms"]) == 1
    assert list((w.outbox / "sms").glob("*.txt")) and list((w.outbox / "email").glob("*.eml"))

    rights = s.portal(parent)["makeup_rights"]
    assert sorted(r["reason"] for r in rights) == ["cancelled", "cancelled", "excused"]

    for day in ("2026-10-06", "2026-10-07", "2026-10-08"):
        w.call(s.eva, "POST", "school", "/teacher/free-times",
               json={"room_id": s.piano, "date": day, "start": "17:00", "duration": 30})
    # A time that another teacher offers is not for this child.
    w.call(s.jan, "POST", "school", "/teacher/free-times",
           json={"room_id": s.plain, "date": "2026-10-06", "start": "17:00", "duration": 30})
    excused = next(r for r in rights if r["reason"] == "excused")
    times = w.call(parent, "GET", "school", f"/family/makeup-times?lesson_id={excused['lesson_id']}&child_id={anna}")
    assert len(times) == 3 and {t["teacher_name"] for t in times} == {"Eva"}

    # An invoice unpaid 30 days after its due date blocks booking.
    s.issue()
    invoice = s.invoices(parent)[0]
    w.at(date(2026, 11, 20))
    w.use("billing").close()
    from billing_app import invoicing

    with w.use("billing") as db:
        invoicing.daily(db, w.now.date())
        db.commit()
    w.pump()
    w.at(date(2026, 10, 1))
    booking = {"child_id": anna, "lesson_id": excused["lesson_id"], "free_time_id": times[0]["id"]}
    assert s.post("/family/makeups", booking, 409, user=parent)["detail"]["code"] == "unpaid_invoice"
    content = ("date;amount;currency;variable_symbol;account_name;message\n"
               f"2026-10-01;{invoice['total']}.00;CZK;{invoice['variable_symbol']};N;m\n").encode()
    result = w.call(OFFICE, "POST", "billing", "/office/bank-statement", files={"file": ("a.csv", content)})
    assert result["paid"] == 1
    again = w.call(OFFICE, "POST", "billing", "/office/bank-statement", files={"file": ("a.csv", content)})
    assert again["already_loaded"] == 1 and again["paid"] == 0

    s.post("/family/makeups", booking, user=parent)
    assert any(m["category"] == "makeup" for m in w.call(OFFICE, "GET", "messages", "/office/messages"))
    # Only one make-up for excused lessons per course and term.
    remaining = s.portal(parent)["makeup_rights"]
    assert [r["reason"] for r in remaining] == ["cancelled", "cancelled"]


def test_breaks_slots_concerts_and_continuation(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(FRI, "17:00")
    before = len(s.lessons(last="2027-01-31"))
    brk = s.post("/office/breaks", {"school_year": "2026/27", "name": "x", "start": "2026-09-04", "end": "2026-09-04"})
    assert len(s.lessons(last="2027-01-31")) == before - 1
    w.call(OFFICE, "DELETE", "school", f"/office/breaks/{brk['id']}")
    assert len(s.lessons(last="2027-01-31")) == before

    # Move the weekly time from October on.
    slot = w.call(OFFICE, "GET", "school", f"/office/timetable?term_id={s.term1}")[0]
    w.call(OFFICE, "PATCH", "school", f"/office/slots/{slot['id']}", json={
        "from_date": "2026-10-01", "teacher_id": s.eva.id, "room_id": s.piano, "weekday": THU, "start": "18:00"})
    days = {date.fromisoformat(x["date"]).weekday() for x in s.lessons("2026-10-01", "2027-01-31")}
    assert days == {THU}

    concert = s.post("/office/concerts", {"title": "Winter", "date": "2026-12-17", "start": "18:00",
                                          "duration": 90})["id"]
    w.call(OFFICE, "PUT", "school", f"/office/concerts/{concert}/program",
           json=[{"child_id": anna, "teacher_id": s.eva.id, "piece": "Minuet"}])
    assert s.post(f"/office/concerts/{concert}/book")["cancelled"] == 1
    clash = s.lesson_of(anna, "2026-12-17")
    assert clash["cancelled_by"] == "school"
    assert any(r["lesson_id"] == clash["id"] and r["reason"] == "cancelled"
               for r in s.portal(parent)["makeup_rights"])
    # The hall and the teacher are booked.
    w.call(s.eva, "POST", "school", "/teacher/free-times", 409,
           json={"room_id": s.plain, "date": "2026-12-17", "start": "18:30", "duration": 30})

    w.at(date(2027, 1, 4))
    assert s.post(f"/office/terms/{s.term2}/continuations", {"deadline": "2027-01-15"})["asked"] == 1
    newcomer = s.apply("n@example.com", "Nina")
    assert s.offer(newcomer, THU, "18:00", term=s.term2, start_date="2027-02-01",
                   expect=409)["detail"]["code"] in ("room_busy", "teacher_busy")
    cont = s.portal(parent)["continuations"][0]
    s.post(f"/family/continuations/{cont['id']}/confirm", user=parent)
    spring = s.lessons("2027-02-01", "2027-06-30")
    assert spring and all(x["teacher_id"] == s.eva.id and x["start"] == "18:00" for x in spring)


def test_missed_deadline_frees_the_place(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    parent, anna = s.enrol(WED, "14:00")
    s.w.at(date(2027, 1, 4))
    s.post(f"/office/terms/{s.term2}/continuations", {"deadline": "2027-01-15"})
    s.w.at(date(2027, 1, 16))
    cont = s.portal(parent)["continuations"][0]
    assert s.post(f"/family/continuations/{cont['id']}/confirm", expect=409,
                  user=parent)["detail"]["code"] == "deadline_passed"
    from school_app.main import daily

    with s.w.use("school") as db:
        daily(db, s.w.now.date())
        db.commit()
    newcomer = s.apply("n@example.com", "Nina")
    s.offer(newcomer, WED, "14:00", term=s.term2, start_date="2027-02-01")


def test_signing_in_and_roles(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, _ = s.enrol(MON, "14:00", language="en")
    director = User("director-1", "director", "D")
    new = {"email": "o@example.com", "name": "O", "role": "office", "password": "a-long-password"}
    w.call(OFFICE, "POST", "identity", "/accounts", 403, json=new)
    w.call(director, "POST", "identity", "/accounts", json=new)
    w.call(director, "POST", "identity", "/accounts", 403, json=new | {"role": "teacher", "email": "t@example.com"})
    w.error(None, "POST", "identity", "/auth/login", "wrong_login", 401,
            json={"email": "o@example.com", "password": "no"})
    # (identity compares times that SQLite cannot keep with their zone; sign-in by link is
    # covered by the end-to-end test against PostgreSQL)
    w.call(None, "GET", "school", "/family", 401)
    assert w.call(director, "GET", "school", f"/office/stats?term_id={s.term1}")["students"][0]["students"] == 1


def test_a_family_that_left_is_deleted_after_a_year(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    parent, anna = s.enrol(MON, "14:00")
    s.issue()
    export = w.call(parent, "GET", "school", "/export/me")
    assert export["children"][0]["name"] == "Anna Test" and export["lessons"]
    assert w.call(parent, "GET", "billing", "/export/me")["invoices"]
    assert w.call(parent, "GET", "messages", "/export/me")["messages"]

    w.at(date(2026, 10, 1))
    s.post(f"/office/families/{parent.family_id}/leave")
    assert not s.lessons("2026-10-02", "2027-01-31")
    from school_app.main import daily

    for day, there in ((date(2027, 9, 30), True), (date(2027, 10, 1), False)):
        w.at(day)
        with w.use("school") as db:
            daily(db, day)
            db.commit()
        w.pump()
        assert bool(w.call(OFFICE, "GET", "school", "/office/families")) is there
    assert not list((w.outbox / "email").glob("*.eml"))
    assert not w.call(OFFICE, "GET", "messages", "/office/messages")
    # The invoice stays, as the law says.
    assert w.call(OFFICE, "GET", "billing", "/office/invoices")[0]["family_name"] == "Novak"
    with w.use("billing") as db:
        from billing_app.models import Child, Family

        assert not db.query(Family).count() and not db.query(Child).count()


def test_odd_names_do_not_stop_the_messages(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    s.enrol(MON, "14:00", first="An\nna\r\nBcc: x@y.z", email="řehoř@example.com")
    mail = [p.read_text() for p in (s.w.outbox / "email").glob("*.eml")]
    assert len(mail) == 1 and "\nBcc:" not in mail[0].split("\n\n")[0]


def test_group_students_go_on_and_group_lessons_move(tmp_path, monkeypatch):
    s = School(tmp_path, monkeypatch)
    w = s.w
    course = s.post("/office/group-courses", {"name_cs": "Soubor", "name_en": "Ensemble", "kind": "theory",
                                              "duration": 60, "capacity": 4, "age_min": 6, "age_max": 20})["id"]
    s.post("/office/slots", {"term_id": s.term1, "group_course_id": course, "teacher_id": s.eva.id,
                             "room_id": s.plain, "weekday": TUE, "start": "16:00"})
    slot = w.call(OFFICE, "GET", "school", f"/office/timetable?term_id={s.term1}")[0]["id"]
    app = s.apply("g@example.com", "Gita", group=course)
    s.post(f"/office/applications/{app}/offer", {"term_id": s.term1, "start_date": "2026-09-01", "slot_id": slot})
    parent = s.parent("g@example.com")
    s.post(f"/family/offers/{s.portal(parent)['offers'][0]['id']}/accept", user=parent)

    lesson = s.lessons("2026-09-01", "2026-09-01")[0]
    s.post(f"/office/lessons/{lesson['id']}/cancel", {"by": "teacher"})
    assert s.portal(parent)["makeup_rights"] == []  # a group lesson is moved instead
    assert [x["id"] for x in w.call(OFFICE, "GET", "school", "/office/lessons/to-move")] == [lesson["id"]]
    s.post(f"/office/lessons/{lesson['id']}/move",
           {"date": "2026-09-04", "start": "16:00", "room_id": s.plain, "teacher_id": s.eva.id})
    assert w.call(OFFICE, "GET", "school", "/office/lessons/to-move") == []
    s.issue()
    assert s.invoices(parent)[0]["total"] == 2900

    w.at(date(2027, 1, 4))
    s.post(f"/office/terms/{s.term2}/continuations", {"deadline": "2027-01-15"})
    s.post(f"/family/continuations/{s.portal(parent)['continuations'][0]['id']}/confirm", user=parent)
    spring = w.call(OFFICE, "GET", "school", f"/office/timetable?term_id={s.term2}")
    assert len(spring) == 1 and [x["name"] for x in spring[0]["students"]] == ["Gita Test"]
    assert s.lessons("2027-02-02", "2027-02-02")[0]["students"][0]["name"] == "Gita Test"
