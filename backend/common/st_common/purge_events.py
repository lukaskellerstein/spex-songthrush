"""Drop the events still waiting in NATS. Used after a restore, so that changes made after
the backup are not applied to the restored databases."""
import asyncio

import nats
from nats.js.errors import NotFoundError

from .config import env
from .events import STREAM


async def main() -> None:
    nc = await nats.connect(env("NATS_URL"))
    try:
        await nc.jetstream().purge_stream(STREAM)
    except NotFoundError:
        pass
    await nc.close()


if __name__ == "__main__":
    asyncio.run(main())
