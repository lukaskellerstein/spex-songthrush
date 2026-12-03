"""Ask another service for a signed-in person's own data, with their session cookie.

Only for answers that a person waits for. Changes still travel as events.
"""

import urllib.request

# Each service is reached by its name, in Compose and in a cluster.
ADDRESS = "http://{service}:8000"
TIMEOUT_SECONDS = 10
# Never through a proxy: the services are next to each other.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def fetch(service: str, path: str, cookie: str) -> bytes:
    """The body of a GET. Raises OSError when the service does not answer with success."""
    request = urllib.request.Request(
        ADDRESS.format(service=service) + path, headers={"Cookie": cookie}
    )
    with _opener.open(request, timeout=TIMEOUT_SECONDS) as response:
        return response.read()
