"""Moves the test clock: `./songthrush clock 2027-02-01T10:00` or `clock reset`."""

import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from common.clock import PRAGUE


def main(argument: str) -> int:
    if os.environ.get("SONGTHRUSH_TEST_CLOCK") != "1":
        print("The test clock is not enabled (SONGTHRUSH_TEST_CLOCK=1). Nothing was changed.")
        return 1
    path = Path(os.environ.get("SONGTHRUSH_CLOCK_FILE", "/clock/offset"))
    if argument == "reset":
        path.unlink(missing_ok=True)
        print("Test clock reset to the real time.")
        return 0
    target = datetime.fromisoformat(argument)
    if target.tzinfo is None:
        target = target.replace(tzinfo=PRAGUE)
    path.write_text(str((target - datetime.now(UTC)).total_seconds()))
    print(f"Test clock set to {target.isoformat()}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
