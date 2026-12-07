"""A school with one priced summer course, and parents who book it."""

from school_setup import School
from world import World

MONDAY = "2027-07-12"


class Summer(School):
    def __init__(self, world: World) -> None:
        super().__init__(world)
        self.visitor = world.client("school", None)
        self.till = world.client("billing", None)
        self.course = ""

    def open(self, price: int | None = 3000) -> "Summer":
        self.world.at("2027-05-03T10:00")
        self.build()
        self.course = self.office.post("/summer/courses", {"start": MONDAY})["id"]
        if price:
            self.director.put(f"/summer/courses/{self.course}/price", {"price": price})
        return self

    def form(self, child: str, **extra) -> dict:
        return {"parent_name": f"Parent of {child}", "email": f"{child.lower()}@example.test",
                "phone": "+420600000000", "language": "cs", "first_name": child,
                "last_name": "Summer", "birth_date": "2018-03-01", "privacy": True, **extra}

    def hold(self, child: str, expect: int | None = None, **extra) -> dict:
        return self.visitor.post(
            f"/public/summer/{self.course}/book", self.form(child, **extra), expect=expect)

    def pay(self, booking_id: str, answer: str = "success", flush: bool = True) -> dict:
        self.world.flush()
        self.till.post(f"/public/summer/{booking_id}/card")
        result = self.till.post(f"/public/summer/{booking_id}/finish", {"answer": answer})
        if flush:
            self.world.flush()
        return result

    def book(self, child: str, **extra) -> str:
        booking_id = self.hold(child, **extra)["booking_id"]
        self.pay(booking_id)
        return booking_id

    def bookings(self) -> list[dict]:
        return self.office.get(f"/summer/courses/{self.course}/bookings")

    def parent(self, email: str, service: str = "school"):
        for family in self.office.get("/families"):
            for parent in family["parents"]:
                if parent["email"] == email:
                    return self.world.client(service, "parent", parent["id"])
        raise AssertionError(f"no parent {email}")

    def public(self) -> list[dict]:
        return self.visitor.get("/public/summer")
