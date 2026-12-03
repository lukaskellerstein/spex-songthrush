class ApiError(Exception):
    """Refusal the web UI can translate: a code plus values for the text."""

    def __init__(self, code: str, status: int = 400, /, **params):
        super().__init__(code)
        self.code, self.status, self.params = code, status, params


def not_found() -> ApiError:
    # Also used for "not yours", so ids of other families are not confirmed.
    return ApiError("not_found", 404)
