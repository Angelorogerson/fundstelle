"""T-E-10: the smoke test accepts a working instance only. It runs against a real HTTP server."""

import importlib.util
import json
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any

import pytest

SPEC = importlib.util.spec_from_file_location(
    "smoke", Path(__file__).parents[2] / "tools" / "smoke.py"
)
smoke = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke)

ANSWER = {
    "answer_status": "answered",
    "statements": [{"text": "Zweimal.", "kind": "answer", "citation_indexes": [0]}],
    "citations": [{"section_id": "rpo-2026:§23.1"}],
}
GOOD = {
    "/health": {"status": "ok", "version": "0.9.0"},
    "/ready": {"status": "ready"},
    "/api/v1/ask": ANSWER,
}


class Instance:
    """Answers each path with a list of responses; the last one is repeated."""

    def __init__(self) -> None:
        self.responses: dict[str, list[tuple[int, bytes]]] = {}
        self.requests: list[tuple[str, bytes]] = []
        self.url = ""
        for path, body in GOOD.items():
            self.set(path, body)

    def set(self, path: str, *bodies: Any) -> None:
        self.responses[path] = [
            body if isinstance(body, tuple) else (200, json.dumps(body).encode()) for body in bodies
        ]

    def respond(self, path: str, body: bytes) -> tuple[int, bytes]:
        self.requests.append((path, body))
        waiting = self.responses[path]
        return waiting.pop(0) if len(waiting) > 1 else waiting[0]


@pytest.fixture
def instance(monkeypatch: pytest.MonkeyPatch) -> Iterator[Instance]:
    monkeypatch.setattr(smoke, "PAUSE_S", 0.01)
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    found = Instance()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            status, content = found.respond(self.path, self.rfile.read(length))
            self.send_response(status)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        do_POST = do_GET

        def log_message(self, *_: Any) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    found.url = f"http://127.0.0.1:{server.server_port}"
    yield found
    server.shutdown()
    server.server_close()


def paths(instance: Instance) -> list[str]:
    return [path for path, _ in instance.requests]


def test_working_instance(instance: Instance) -> None:
    assert smoke.main([f"{instance.url}/", "--expect-version", "0.9.0"]) == 0
    assert paths(instance) == ["/health", "/ready", "/api/v1/ask"]
    assert json.loads(instance.requests[-1][1]) == {"question": smoke.QUESTION}


def test_address_from_the_environment(instance: Instance, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PUBLIC_URL", instance.url)
    assert smoke.main(["--health-only"]) == 0
    assert paths(instance) == ["/health"]


@pytest.mark.parametrize("address", ["", "file:///etc", "fundstelle.example"])
def test_unusable_address(address: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    with pytest.raises(SystemExit):
        smoke.main([address])


def test_cold_start_is_waited_for(instance: Instance) -> None:
    instance.set("/health", (502, b""), (200, b"<html>waking up</html>"), GOOD["/health"])
    instance.set("/ready", (503, b"{}"), GOOD["/ready"])
    assert smoke.main([instance.url, "--wait", "5"]) == 0
    assert paths(instance) == ["/health"] * 3 + ["/ready"] * 2 + ["/api/v1/ask"]


def test_new_version_is_waited_for(instance: Instance) -> None:
    old = {"status": "ok", "version": "0.8.0"}
    instance.set("/health", old, {"status": "ok"}, GOOD["/health"])
    options = ["--health-only", "--expect-version", "0.9.0"]
    assert smoke.main([instance.url, *options, "--wait", "5"]) == 0
    assert len(instance.requests) == 3


@pytest.mark.parametrize(
    ("path", "response", "message"),
    [
        ("/health", {"status": "ok", "version": "0.8.0"}, "Version 0.8.0 statt 0.9.0"),
        ("/health", {"status": "ok"}, "Version unbekannt statt 0.9.0"),
        ("/health", (200, b"[]"), "kein JSON-Objekt"),
        ("/ready", (503, b"{}"), "/ready antwortet mit Status 503"),
        ("/api/v1/ask", (500, b"{}"), "/api/v1/ask antwortet mit Status 500"),
    ],
)
def test_waiting_ends(
    instance: Instance,
    capsys: pytest.CaptureFixture[str],
    path: str,
    response: Any,
    message: str,
) -> None:
    instance.set(path, response)
    assert smoke.main([instance.url, "--expect-version", "0.9.0", "--wait", "0"]) == 1
    assert message in capsys.readouterr().err
    assert paths(instance).count(path) == 1


def test_no_instance(instance: Instance, capsys: pytest.CaptureFixture[str]) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise ConnectionRefusedError

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(smoke, "urlopen", refuse)
        assert smoke.main([instance.url, "--wait", "0"]) == 1
    assert "/health ist nicht erreichbar" in capsys.readouterr().err


def without_evidence(answer: dict[str, Any]) -> dict[str, Any]:
    return answer | {"statements": [answer["statements"][0] | {"citation_indexes": []}]}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda a: a | {"answer_status": "error", "error_code": "no_recording"}, "no_recording"),
        (lambda a: a | {"answer_status": "abstained", "abstain_reason": "weak"}, "abstained"),
        (lambda a: {}, "Zustand None"),
        (lambda a: a | {"citations": []}, "keine Fundstelle"),
        (lambda a: a | {"statements": []}, "keine Aussage"),
        (without_evidence, "keine Fundstelle"),
    ],
)
def test_bad_answer_fails_at_once(
    instance: Instance,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[dict[str, Any]], dict[str, Any]],
    message: str,
) -> None:
    instance.set("/api/v1/ask", change(ANSWER))
    assert smoke.main([instance.url, "--wait", "5"]) == 1
    assert message in capsys.readouterr().err
    assert paths(instance).count("/api/v1/ask") == 1
