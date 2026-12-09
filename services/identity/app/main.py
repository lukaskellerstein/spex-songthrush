from datetime import timedelta
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import FastAPI
from sqlalchemy import delete

from app.api import accounts, auth
from app.db.models import FailedAttempt, LoginSession, SignInLink, shared
from app.events import applications, families, privacy, summer
from common import clock
from common.app import Job, create_app
from common.auth import load_private_key
from common.config import Settings, load_settings
from common.db import Database
from common.events import Bus


def purge(db: Database) -> None:
    now = clock.now()
    with db.transaction() as session:
        session.execute(delete(LoginSession).where(LoginSession.expires_at < now))
        session.execute(delete(SignInLink).where(SignInLink.expires_at < now - timedelta(days=1)))
        session.execute(delete(FailedAttempt).where(FailedAttempt.at < now - timedelta(days=1)))


def build(
    settings: Settings,
    db: Database,
    *,
    start_bus: bool = True,
    public_key=None,
    private_key: Ed25519PrivateKey | None = None,
) -> FastAPI:
    bus = Bus(settings.service, db, shared, settings.nats_url)
    bus.on("school.family_changed")(families.family_changed)
    bus.on("school.family_erased")(families.family_erased)
    bus.reply("export_family")(privacy.exporter(db))
    bus.on("school.teacher_changed")(families.teacher_changed)
    bus.on("school.application_submitted")(applications.submitted(settings.public_url))
    bus.on("school.summer_signup_submitted")(summer.submitted(settings.public_url))

    def forget_link(session, seq: int) -> None:
        outbox = shared.outbox
        session.execute(outbox.update().where(outbox.c.seq == seq).values(data={}))

    bus.after_send["signin_link_requested"] = forget_link
    app = create_app(
        settings,
        db,
        bus,
        [auth.router, accounts.router],
        jobs=[Job("purge", lambda: purge(db), 3600)],
        start_bus=start_bus,
        public_key=public_key,
    )
    app.state.private_key = private_key
    app.state.application_link_used = applications.confirmed
    if private_key is None:
        keys = Path(settings.private_keys_dir)
        app.state.private_key = load_private_key(keys) if (keys / "private.pem").exists() else None
    return app


_settings = load_settings("identity")
app = build(_settings, Database(_settings.database_url))
