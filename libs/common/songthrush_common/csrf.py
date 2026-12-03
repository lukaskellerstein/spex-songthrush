"""AD-4: unsafe methods need `X-Requested-With: songthrush`."""

from collections.abc import Iterable

from .errors import error_response

HEADER = "X-Requested-With"
VALUE = "songthrush"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


class CsrfMiddleware:
    def __init__(self, app, exempt: Iterable[str] = ()) -> None:
        self.app = app
        self.exempt = frozenset(exempt)  # exact paths, as the service sees them

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] == "http"
            and scope["method"] not in SAFE_METHODS
            and scope["path"] not in self.exempt
            and dict(scope["headers"]).get(HEADER.lower().encode()) != VALUE.encode()
        ):
            response = error_response(403, "csrf_header_missing", f"Header {HEADER} is required")
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)
