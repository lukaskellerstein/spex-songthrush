"""Internal HTTP calls to another service, authorised by a `role=service` token."""

import httpx

from . import auth, csrf
from .config import Settings


class ServiceError(Exception):
    """The other service answered with an error; `code` and `params` are its AD-7 body."""

    def __init__(self, status: int, code: str, params: dict) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code
        self.params = params


class ServiceClient:
    """`ServiceClient("http://school:8000", settings).get("/internal/...")` returns parsed JSON."""

    def __init__(
        self,
        base_url: str,
        settings: Settings,
        timeout: float = 10,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self._http = httpx.Client(base_url=base_url, timeout=timeout, transport=transport)

    def request(self, method: str, path: str, **kwargs):
        name = self.settings.service_name
        token = auth.issue_token(
            self.settings.internal_token_secret, sub=name, role=auth.SERVICE_ROLE, name=name
        )
        headers = {auth.TOKEN_HEADER: token, csrf.HEADER: csrf.VALUE}
        response = self._http.request(method, path, headers=headers, **kwargs)
        if response.is_error:
            try:
                body = response.json()
                code, params = body["code"], body.get("params", {})
            except (ValueError, KeyError, TypeError):
                code, params = "request_failed", {}
            raise ServiceError(response.status_code, code, params)
        return response.json() if response.content else None

    def get(self, path: str, **kwargs):
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs):
        return self.request("POST", path, **kwargs)

    def close(self) -> None:
        self._http.close()
