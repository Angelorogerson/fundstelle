"""Deletes what has reached its retention period, while the service runs."""

import asyncio
import logging
from collections.abc import Callable, Mapping

_LOG = logging.getLogger(__name__)
_DAY = 24 * 60 * 60
_HOUR = 60 * 60


Housekeeping = Callable[[], Mapping[str, int]]
"""Returns the number of deleted rows for each table."""


async def repeat_daily(task: Housekeeping) -> None:
    """Run `task` at the start and then once a day; after a failure again in an hour.

    The free hosting stops the service when nobody uses it, so the start alone is usually
    enough. The repetition keeps the promise if it runs for days.
    """
    while True:
        try:
            deleted = await asyncio.to_thread(task)
        except Exception:  # the service has to keep running, whatever went wrong here
            _LOG.exception("housekeeping_failed")
            await asyncio.sleep(_HOUR)
        else:
            _LOG.info("housekeeping_done", extra={"fields": {"deleted": dict(deleted)}})
            await asyncio.sleep(_DAY)
