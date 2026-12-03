import time
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class InfraBase(DeclarativeBase):
    """Tables every service database has (event outbox, processed events)."""


class Database:
    def __init__(self, url: str):
        self.engine = create_engine(url, pool_pre_ping=True, pool_size=10, max_overflow=20)
        self.maker = sessionmaker(self.engine, expire_on_commit=False)

    def create(self, base, wait_seconds: int = 60) -> None:
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                with self.engine.begin() as c:
                    c.execute(text("SELECT 1"))
                break
            except OperationalError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(1)
        InfraBase.metadata.create_all(self.engine)
        if base is not None:
            base.metadata.create_all(self.engine)

    @classmethod
    def fresh(cls, url: str, base) -> "Database":
        """For tests: empty schema."""
        db = cls(url)
        with db.engine.begin() as c:
            c.execute(text("DROP SCHEMA public CASCADE"))
            c.execute(text("CREATE SCHEMA public"))
        db.create(base)
        return db

    @contextmanager
    def session(self):
        session: Session = self.maker()
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()
