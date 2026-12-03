"""Load one service's made-up sample data: `songthrush-sample`, in its container.

`scripts/load-sample-data.sh` runs it in every service that has some. A service gets
sample data with a `songthrush/<service>/sample.py` that has `load(db)`, and a place
in SERVICES and in that script.
"""

import importlib
import os
import sys

from songthrush.common.db import session_factory

SERVICES = ("school", "billing")


def main() -> int:
    service = os.environ["SERVICE"]
    if service not in SERVICES:
        print(f"The {service} service has no sample data.", file=sys.stderr)
        return 1
    sessions = session_factory(os.environ["DATABASE_URL"])
    with sessions.begin() as db:
        importlib.import_module(f"songthrush.{service}.sample").load(db)
    print(f"Sample data loaded: {service}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
