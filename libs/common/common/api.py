"""Small helpers shared by the services' endpoints."""

import uuid
from collections.abc import Callable, Iterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from common.auth import Identity, require
from common.web import not_found

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]
Language = Annotated[str, StringConstraints(pattern="^(cs|en)$")]


def _session(request: Request) -> Iterator[Session]:
    with request.app.state.db.transaction() as session:
        yield session


# scope="function": the commit happens before the response is sent.
Tx = Annotated[Session, Depends(_session, scope="function")]


def row(obj: Any) -> dict[str, Any]:
    """The columns of a mapped object."""
    return {a.key: getattr(obj, a.key) for a in inspect(obj).mapper.column_attrs}


def get_or_404[T](session: Session, model: type[T], ident: uuid.UUID) -> T:
    found = session.get(model, ident)
    if found is None:
        raise not_found()
    return found


Hook = Callable[[Session, Any, Identity], None]


def resource(
    router: APIRouter,
    path: str,
    model: type,
    schema: type[BaseModel],
    *,
    write: tuple[str, ...] = ("office",),
    read: tuple[str, ...] = ("office", "teacher"),
    check: Hook | None = None,
    changed: Hook | None = None,
    removed: Hook | None = None,
    order: Any = None,
) -> None:
    """List, create, change and delete one kind of set-up record."""
    name = path.strip("/").replace("-", "_")

    def listing(session: Tx, _: Identity = Depends(require(*read))) -> list[dict[str, Any]]:
        query: Any = select(model)
        if order is not None:
            query = query.order_by(order)
        return [row(item) for item in session.scalars(query)]

    def save(session: Session, item: Any, identity: Identity) -> dict[str, Any]:
        if check:
            with session.no_autoflush:
                check(session, item, identity)
        session.add(item)
        session.flush()
        if changed:
            changed(session, item, identity)
        return row(item)

    def create(
        body: schema,  # type: ignore[valid-type]
        session: Tx,
        identity: Identity = Depends(require(*write)),
    ) -> dict[str, Any]:
        return save(session, model(**body.model_dump()), identity)  # type: ignore[attr-defined]

    def change(
        ident: uuid.UUID,
        body: schema,  # type: ignore[valid-type]
        session: Tx,
        identity: Identity = Depends(require(*write)),
    ) -> dict[str, Any]:
        item: Any = get_or_404(session, model, ident)
        for key, value in body.model_dump().items():  # type: ignore[attr-defined]
            setattr(item, key, value)
        return save(session, item, identity)

    def remove(
        ident: uuid.UUID, session: Tx, identity: Identity = Depends(require(*write))
    ) -> dict[str, bool]:
        item: Any = get_or_404(session, model, ident)
        session.delete(item)
        session.flush()
        if removed:
            removed(session, item, identity)
        return {"deleted": True}

    router.add_api_route(path, listing, methods=["GET"], name=f"list_{name}")
    router.add_api_route(path, create, methods=["POST"], name=f"create_{name}", status_code=201)
    router.add_api_route(f"{path}/{{ident}}", change, methods=["PUT"], name=f"change_{name}")
    router.add_api_route(f"{path}/{{ident}}", remove, methods=["DELETE"], name=f"delete_{name}")
