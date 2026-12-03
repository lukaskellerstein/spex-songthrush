"""The four services in one process, each with its own database, talking only by events.

The real API routes and event handlers run; SQLite stands in for PostgreSQL and a loop
stands in for NATS. The clock is set by the test.
"""
import os
from datetime import date, datetime

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("AUTH_SECRET", "test-secret-" * 4)
os.environ.setdefault("NATS_URL", "nats://unused")

import billing_app.main  # noqa: E402
import identity_app.main  # noqa: E402
import messages_app.main  # noqa: E402
import school_app.main  # noqa: E402
from billing_app.events import HANDLERS as BILLING  # noqa: E402
from identity_app.events import HANDLERS as IDENTITY  # noqa: E402
from messages_app.events import HANDLERS as MESSAGES  # noqa: E402
from school_app.events import HANDLERS as SCHOOL  # noqa: E402
from st_common import auth, clock, db, events  # noqa: E402

APPS = {"identity": (identity_app, IDENTITY), "school": (school_app, SCHOOL),
        "billing": (billing_app, BILLING), "messages": (messages_app, MESSAGES)}


class World:
    def __init__(self, tmp_path, monkeypatch, now: datetime):
        monkeypatch.setenv("OUTBOX_DIR", str(tmp_path / "outbox"))
        self.outbox = tmp_path / "outbox"
        self.now = now.replace(tzinfo=clock.TZ)
        monkeypatch.setattr(clock, "now", lambda: self.now)
        monkeypatch.setattr(clock, "today", lambda: self.now.date())
        self.factories, self.clients, self.sent = {}, {}, {n: 0 for n in APPS}
        self.log: list[tuple[str, str, dict]] = []
        for name, (package, _) in APPS.items():
            engine = create_engine(f"sqlite:///{tmp_path}/{name}.db")
            event.listen(engine, "connect", lambda c, _: c.execute("PRAGMA foreign_keys=ON"))
            package.models.Base.metadata.create_all(engine)
            self.factories[name] = (sessionmaker(engine, expire_on_commit=False), package.models.Base)
            self.clients[name] = TestClient(package.main.app, base_url="https://testserver")

    def use(self, service: str):
        db._factory, db._bases[0] = self.factories[service]
        return db.session()

    def at(self, day: date, hour: int = 12, minute: int = 0) -> None:
        self.now = datetime(day.year, day.month, day.day, hour, minute, tzinfo=clock.TZ)

    def pump(self) -> None:
        """Deliver every waiting event, as NATS would."""
        again = True
        while again:
            again = False
            for source in APPS:
                self.use(source).close()
                outbox = db.table("outbox")
                with db.session() as s:
                    rows = s.execute(select(outbox).where(outbox.c.seq > self.sent[source])
                                     .order_by(outbox.c.seq)).all()
                for row in rows:
                    again = True
                    self.sent[source] = row.seq
                    self.log.append((source, row.type, row.data))
                    for target, (_, handlers) in APPS.items():
                        self.use(target).close()
                        events.handle(handlers, row.type, row.event_id, row.data)

    def call(self, user: auth.User | None, method: str, service: str, path: str, expect: int = 200, **kw):
        self.use(service).close()
        client = self.clients[service]
        client.cookies.clear()
        if user:
            # Tokens expire by the real clock, which the test does not move.
            token = jwt.encode(
                {"sub": user.id, "role": user.role, "name": user.name, "family_id": user.family_id,
                 "exp": 4_000_000_000}, os.environ["AUTH_SECRET"], algorithm="HS256")
            client.cookies.set(auth.COOKIE, token)
        response = client.request(method, path, **kw)
        assert response.status_code == expect, f"{method} {service}{path}: {response.status_code} {response.text}"
        self.pump()
        if response.headers.get("content-type", "").startswith("application/json"):
            return response.json()
        return response.text

    def error(self, user, method: str, service: str, path: str, code: str, status: int = 409, **kw) -> dict:
        body = self.call(user, method, service, path, status, **kw)
        assert body["detail"]["code"] == code, body
        return body["detail"]["params"]

    def events_of(self, type: str) -> list[dict]:
        return [data for _, t, data in self.log if t == type]
