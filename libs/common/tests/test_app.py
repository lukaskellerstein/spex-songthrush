"""Access declaration, guards, CSRF, error shape and health."""

import uuid
from datetime import timedelta

import jwt
import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel
from sqlalchemy import text

from songthrush_common import auth, clock, testing
from songthrush_common.app import UNFINISHED_RESTORE, check_access_declared, create_app
from songthrush_common.auth import Principal, public, require, require_service
from songthrush_common.config import DEV_INTERNAL_TOKEN_SECRET
from songthrush_common.db import Database
from songthrush_common.errors import ApiError


class Body(BaseModel):
    secret: int


def make_router() -> APIRouter:
    router = APIRouter()

    @router.get("/office")
    def office(principal: Principal = Depends(require("office"))):
        return {"role": principal.role}

    @router.get("/family")
    def family(principal: Principal = Depends(require("parent"))):
        return {"family_id": str(principal.family_id)}

    @router.get("/internal/thing", dependencies=[Depends(require_service)])
    def internal():
        return {}

    @router.post("/open", dependencies=[Depends(public)])
    def open_post():
        return {}

    @router.post("/callback", dependencies=[Depends(public)])
    def callback():
        return {}

    @router.post("/body", dependencies=[Depends(public)])
    def with_body(body: Body):
        return {}

    @router.get("/refused", dependencies=[Depends(public)])
    def refused():
        raise ApiError(409, "email_taken", "Taken", min=10)

    @router.get("/broken", dependencies=[Depends(public)])
    def broken():
        raise RuntimeError("boom with private detail")

    return router


@pytest.fixture
def client(settings):
    app = create_app(settings, routers=[make_router()], csrf_exempt=["/callback"])
    return TestClient(app, raise_server_exceptions=False)


def shape(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"code", "message", "params"}
    assert body["code"] == code
    return body["params"]


def test_endpoint_without_access_declaration_is_refused(settings):
    router = APIRouter()

    @router.get("/forgotten")
    def forgotten():
        return {}

    with pytest.raises(RuntimeError, match="/forgotten declares no access"):
        create_app(settings, routers=[router])


def test_a_nested_router_is_checked_too(settings):
    inner, outer = APIRouter(), APIRouter()

    @inner.get("/deep")
    def deep():
        return {}

    outer.include_router(inner, prefix="/b")
    with pytest.raises(RuntimeError, match="/a/b/deep declares no access"):
        app = FastAPI(openapi_url=None)
        app.include_router(outer, prefix="/a")
        check_access_declared(app)


def test_declaration_on_the_router_counts(settings):
    router = APIRouter(dependencies=[Depends(require("teacher"))])

    @router.get("/mine")
    def mine():
        return {}

    create_app(settings, routers=[router])


def test_a_route_added_later_stops_the_start(settings):
    app = create_app(settings)

    @app.get("/late")
    def late():
        return {}

    with pytest.raises(RuntimeError, match="/late declares no access"):
        with TestClient(app):
            pass


def test_a_mount_is_refused(settings):
    app = create_app(settings)
    app.mount("/files", FastAPI())
    with pytest.raises(RuntimeError, match="cannot declare access"):
        check_access_declared(app)


def test_require_rejects_unknown_roles():
    with pytest.raises(ValueError):
        require("admin")
    with pytest.raises(ValueError):
        require()


def test_not_signed_in(client):
    shape(client.get("/office"), 401, "not_signed_in")
    shape(client.get("/office", headers={auth.TOKEN_HEADER: ""}), 401, "not_signed_in")
    shape(client.get("/office", headers={auth.TOKEN_HEADER: "nonsense"}), 401, "not_signed_in")
    forged = testing.headers("director", secret="another-secret-of-sufficient-length-here")
    shape(client.get("/office", headers=forged), 401, "not_signed_in")


def test_roles(client):
    for role, status in [("office", 200), ("director", 200), ("teacher", 403), ("parent", 403)]:
        assert client.get("/office", headers=testing.headers(role)).status_code == status, role
    shape(client.get("/office", headers=testing.headers("teacher")), 403, "forbidden")
    family = uuid.uuid4()
    response = client.get("/family", headers=testing.headers("parent", family_id=family))
    assert response.json() == {"family_id": str(family)}
    shape(client.get("/family", headers=testing.headers("director")), 403, "forbidden")


def test_service_endpoints(client):
    token = auth.issue_token(
        DEV_INTERNAL_TOKEN_SECRET, sub="billing", role="service", name="billing"
    )
    assert client.get("/internal/thing", headers={auth.TOKEN_HEADER: token}).status_code == 200
    shape(client.get("/internal/thing", headers=testing.headers("director")), 403, "forbidden")
    shape(client.get("/office", headers={auth.TOKEN_HEADER: token}), 403, "forbidden")


def test_tokens_live_at_most_a_minute(client):
    headers = testing.headers("office")
    clock.advance(timedelta(seconds=61))
    shape(client.get("/office", headers=headers), 401, "not_signed_in")
    clock.reset()
    issued = int(clock.now().timestamp())
    long_lived = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "role": "office",
            "name": "x",
            "iat": issued,
            "exp": issued + 3600,
        },
        DEV_INTERNAL_TOKEN_SECRET,
        algorithm="HS256",
    )
    shape(client.get("/office", headers={auth.TOKEN_HEADER: long_lived}), 401, "not_signed_in")


def test_unsafe_methods_need_the_csrf_header(client):
    shape(client.post("/open"), 403, "csrf_header_missing")
    shape(client.post("/open", headers={"X-Requested-With": "other"}), 403, "csrf_header_missing")
    shape(client.delete("/anything"), 403, "csrf_header_missing")
    assert client.post("/open", headers=testing.CSRF_HEADERS).status_code == 200
    assert client.post("/callback").status_code == 200


def test_error_shape(client):
    assert shape(client.get("/refused"), 409, "email_taken") == {"min": 10}
    shape(client.get("/nowhere"), 404, "not_found")
    shape(client.get("/open"), 405, "method_not_allowed")
    response = client.post("/body", json={"secret": "hunter2"}, headers=testing.CSRF_HEADERS)
    assert shape(response, 422, "invalid_request") == {"fields": ["body.secret"]}
    assert "hunter2" not in response.text
    response = client.get("/broken")
    shape(response, 500, "internal_error")
    assert "private detail" not in response.text


def test_healthy_without_nats(settings):
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").json() == {"status": "ok"}


def test_finding_24_no_service_starts_on_a_database_of_an_unfinished_restore(settings):
    url = testing.fresh_database("common_restore_test")
    marked = settings.model_copy(update={"database_url": url})
    database = Database(url)

    def comment(value: str) -> None:
        with database.engine.begin() as connection:
            connection.execute(text(f"COMMENT ON DATABASE common_restore_test IS {value}"))

    comment(f"'{UNFINISHED_RESTORE}'")
    app = create_app(marked)
    response = TestClient(app).get("/health")
    assert (response.status_code, response.json()) == (503, {"status": "restore_unfinished"})
    with pytest.raises(RuntimeError, match="did not finish"), TestClient(app):
        pass
    with database.engine.connect() as connection:  # nothing was migrated
        assert connection.scalar(text("SELECT to_regclass('public.alembic_version')")) is None
    comment("NULL")
    with TestClient(create_app(marked)) as client:
        assert client.get("/health").status_code == 200
    database.dispose()
