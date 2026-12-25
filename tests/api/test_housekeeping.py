"""What has a retention period is deleted without anybody asking for it (NFA-10)."""

import asyncio
from threading import Event

import pytest
from fastapi.testclient import TestClient

from fundstelle.api import housekeeping
from fundstelle.api.app import create_app
from tests.api.standins import services


def test_the_service_cleans_up_at_its_start() -> None:
    ran = Event()

    def clean() -> dict[str, int]:
        ran.set()
        return {"query_log": 2}

    with TestClient(create_app(services(), housekeeping=clean)) as client:
        assert ran.wait(timeout=10)
        assert client.get("/health").status_code == 200


@pytest.mark.parametrize("fails", [False, True])
def test_it_runs_again(fails: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    waited: list[float] = []

    async def sleep(seconds: float) -> None:
        waited.append(seconds)
        if len(waited) == 2:
            raise asyncio.CancelledError

    def clean() -> dict[str, int]:
        if fails:
            raise ConnectionError("database is down")
        return {}

    monkeypatch.setattr(housekeeping.asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(housekeeping.repeat_daily(clean))
    assert waited == ([3600, 3600] if fails else [86400, 86400])
