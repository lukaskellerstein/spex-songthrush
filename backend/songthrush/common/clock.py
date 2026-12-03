"""The one clock, so that tests can move time."""

import time


def now() -> float:
    return time.time()
