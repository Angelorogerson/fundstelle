"""Run the real application, as `fundstelle serve` starts it."""

import os
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx

from tests.corpus import ROOT

_START_WITHIN_S = 60
# Nothing listens on port 1.
NO_DATABASE = "postgresql+psycopg://nobody:nothing@127.0.0.1:1/nothing"


@contextmanager
def running_server(*, ready: str, **settings: object) -> Iterator[str]:
    """Give the address once `ready` answers with 200. `settings` have the names of `Settings`.

    The output of the process belongs to the test that is running, so pytest shows it when
    that test fails.
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    environment = os.environ | {
        f"FUNDSTELLE_{name.upper()}": str(value) for name, value in settings.items()
    }
    with subprocess.Popen(
        ["fundstelle", "serve", "--port", str(port)], cwd=ROOT, env=environment
    ) as process:
        try:
            url = f"http://127.0.0.1:{port}"
            _wait_for(url + ready, process)
            yield url
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


def _wait_for(url: str, process: "subprocess.Popen[bytes]") -> None:
    deadline = time.monotonic() + _START_WITHIN_S
    last = "no answer"
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"The server ended with exit code {process.returncode}")
        try:
            response = httpx.get(url, timeout=10)
        except httpx.TransportError:
            time.sleep(0.1)
            continue
        if response.status_code == 200:
            return
        last = response.text
        time.sleep(0.5)
    raise RuntimeError(f"{url} was not ready within {_START_WITHIN_S} s: {last}")
