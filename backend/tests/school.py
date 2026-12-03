"""A small school to play with."""
from datetime import date, datetime

from st_common.auth import User

from world import World

DIRECTOR = User("director-1", "director", "Ředitelka")
OFFICE = User("office-1", "office", "Olga")
# 2026-09-01 is a Tuesday.
TERM1 = ("2026/27", 1, "2026-09-01", "2027-01-31")
TERM2 = ("2026/27", 2, "2027-02-01", "2027-06-30")
PRICES = {"individual-30": 5400, "individual-45": 7800, "individual-60": 10200, "theory": 2900,
          "songbirds": 3200, "ensemble": 2400, "instrument-rent": 900, "instrument-deposit": 2000}
MON, TUE, WED, THU, FRI = range(5)


class School:
    def __init__(self, tmp_path, monkeypatch, now=datetime(2026, 8, 17, 12)):
        self.w = w = World(tmp_path, monkeypatch, now)
        o = OFFICE
        self.main = self.post("/office/buildings", {"name": "Main", "hours": {
            str(d): ["13:00", "20:00"] for d in range(5)} | {"5": ["09:00", "13:00"]}})["id"]
        self.garden = self.post("/office/buildings", {"name": "Garden", "hours": {
            str(d): ["14:00", "19:00"] for d in range(4)}})["id"]
        self.hall = self.room("Hall", 20, has_piano=True, is_hall=True)
        self.piano = self.room("Piano", 4, has_piano=True)
        self.drums = self.room("Drums", 4, drum_room=True)
        self.plain = self.room("Plain", 4)
        self.shed = self.room("Shed", 4, building=self.garden)
        for term in (TERM1, TERM2):
            self.post("/office/terms", dict(zip(("school_year", "number", "start", "end"), term)))
        terms = w.call(o, "GET", "school", "/office/terms")["terms"]
        self.term1, self.term2 = terms[0]["id"], terms[1]["id"]
        for name, start, end in [("autumn", "2026-10-29", "2026-10-30"), ("christmas", "2026-12-23", "2027-01-03")]:
            self.post("/office/breaks", {"school_year": "2026/27", "name": name, "start": start, "end": end})
        w.call(DIRECTOR, "PUT", "billing", "/director/prices",
               json={"school_year": "2026/27", "amounts": PRICES})
        self.eva = self.teacher("eva", ["piano", "violin", "theory"])
        self.jan = self.teacher("jan", ["drums", "violin"])

    def post(self, path, body=None, expect=200, user=OFFICE, service="school"):
        return self.w.call(user, "POST", service, path, expect, json=body)

    def room(self, name, capacity, building=None, **extra):
        return self.post("/office/rooms", {"building_id": building or self.main, "name": name,
                                           "capacity": capacity, **extra})["id"]

    def teacher(self, name, teaches):
        w = self.w
        account = w.call(OFFICE, "POST", "identity", "/accounts", json={
            "email": f"{name}@example.com", "name": name.title(), "role": "teacher",
            "password": "a-long-password"})
        w.call(OFFICE, "PATCH", "school", f"/office/teachers/{account['id']}", json={"teaches": teaches})
        hours = [{"building_id": self.main, "weekday": d, "start": "13:00", "end": "20:00"} for d in range(5)]
        hours += [{"building_id": self.garden, "weekday": d, "start": "14:00", "end": "19:00"} for d in range(4)]
        w.call(OFFICE, "PUT", "school", f"/teachers/{account['id']}/availability", json=hours)
        w.call(DIRECTOR, "PUT", "billing", f"/director/rates/{account['id']}",
               json={"individual": 400, "group": 500})
        return User(account["id"], "teacher", name.title())

    def apply(self, email="novak@example.com", first="Anna", instrument="piano", duration=30,
              group=None, birth="2016-05-05", language="cs", phone="+420 700 000 001"):
        body = {"parent_name": email.split("@")[0].title(), "email": email, "phone": phone,
                "language": language, "first_name": first, "last_name": "Test", "birth_date": birth}
        body |= {"group_course_id": group} if group else {"instrument": instrument, "duration": duration}
        self.w.call(None, "POST", "school", "/public/applications", json=body)
        return [a for a in self.applications() if a["email"] == email and a["status"] == "new"][-1]["id"]

    def applications(self):
        return self.w.call(OFFICE, "GET", "school", "/office/applications")

    def offer(self, application, weekday, start, teacher=None, room=None, term=None, expect=200,
              start_date=None, duration=None):
        return self.post(f"/office/applications/{application}/offer", {
            "term_id": term or self.term1, "start_date": start_date or "2026-09-01",
            "teacher_id": (teacher or self.eva).id, "room_id": room or self.piano,
            "weekday": weekday, "start": start, "duration": duration}, expect)

    def enrol(self, weekday, start, **kw):
        """Apply, offer and accept; returns the parent and the child id."""
        offer_args = {k: kw.pop(k) for k in ("teacher", "room", "term", "start_date") if k in kw}
        application = self.apply(**kw)
        self.offer(application, weekday, start, **offer_args)
        app = next(a for a in self.applications() if a["id"] == application)
        parent = self.parent(app["email"])
        offer = self.portal(parent)["offers"][0]
        self.post(f"/family/offers/{offer['id']}/accept", user=parent)
        return parent, app["child_id"]

    def parent(self, email) -> User:
        families = self.w.call(OFFICE, "GET", "school", "/office/families")
        family = next(f for f in families if f["email"] == email)
        return User(f"account-{family['id']}", "parent", family["name"], family["id"])

    def portal(self, parent):
        return self.w.call(parent, "GET", "school", "/family")

    def lessons(self, first="2026-09-01", last="2027-06-30", **params):
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return self.w.call(OFFICE, "GET", "school", f"/office/lessons?first={first}&last={last}&{query}")

    def lesson_of(self, child_id, day: str):
        return next(x for x in self.lessons(day, day) if any(s["child_id"] == child_id for s in x["students"]))

    def mark(self, teacher, lesson, mark="attended", note="", expect=200):
        return self.w.call(teacher, "POST", "school", f"/lessons/{lesson['id']}/mark", expect, json={
            "marks": [{"child_id": s["child_id"], "mark": mark, "note": note} for s in lesson["students"]]})

    def mark_all(self, upto: date):
        for x in self.lessons(last=upto.isoformat()):
            if not x["marked"] and not x["cancelled_by"]:
                teacher = self.eva if x["teacher_id"] == self.eva.id else self.jan
                excused = {s["child_id"]: s["excused_in_time"] for s in x["students"] if s["excused"]}
                self.w.call(teacher, "POST", "school", f"/lessons/{x['id']}/mark", json={"marks": [
                    {"child_id": s["child_id"], "mark": "attended" if s["child_id"] not in excused
                     else "excused" if excused[s["child_id"]] else "not_excused"} for s in x["students"]]})

    def issue(self, term=None):
        return self.w.call(OFFICE, "POST", "billing", f"/office/invoicing/{term or self.term1}", json={})

    def invoices(self, parent):
        return self.w.call(parent, "GET", "billing", "/family/invoices")["invoices"]
