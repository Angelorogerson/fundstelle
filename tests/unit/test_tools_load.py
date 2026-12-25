"""AP-7.16: the load test counts and measures correctly, and only ever reaches this computer."""

import importlib.util
import json
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread, local
from typing import Any
from urllib.parse import parse_qs

import pytest

from fundstelle.domain.answer import AnswerStatus, ErrorCode
from fundstelle.web.views import HEADINGS
from tests.web.stand_ins import HTMX, QUESTION, Site, failed

SPEC = importlib.util.spec_from_file_location("load", Path(__file__).parents[2] / "tools/load.py")
load = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(load)

SECTION = "/sections/rpo-2026:%C2%A723.1"
ANSWER = f'<h2>Antwort</h2><a href="{SECTION}">§ 23</a>'

type Respond = Callable[[str], tuple[int, str]]


class Instance:
    def __init__(self) -> None:
        self.requests: list[tuple[str, str]] = []
        self.port = 0
        self.respond: Respond = lambda path: (200, ANSWER if path == "/ask" else "<h1>Seite</h1>")

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}"


@pytest.fixture
def instance() -> Iterator[Instance]:
    found = Instance()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            found.requests.append((self.path, body))
            status, page = found.respond(self.path)
            content = page.encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Location", "http://service.example/")
            self.end_headers()
            self.wfile.write(content)

        do_POST = do_GET

        def log_message(self, *_: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.handle_error = lambda *_: None  # a client that gave up waiting
    Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    found.port = server.server_port
    yield found
    server.shutdown()
    server.server_close()


class Clock(local):
    """Every look at it takes a second, in each thread: ten requests need 20 seconds."""

    now = 0.0

    def __call__(self) -> float:
        self.now += 1
        return self.now


def report_of(
    instance: Instance, path: Path, *options: str, requests: int = 10
) -> tuple[int, dict[str, Any]]:
    file = path / "report.json"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(load, "monotonic", Clock())
        code = load.main(
            [instance.url, "--seconds", str(2 * requests), "--json", str(file), *options]
        )
    return code, json.loads(file.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    "address",
    [
        "https://fundstelle.onrender.com",
        "http://fundstelle.onrender.com",
        "http://localhost.example:8000",
        "http://127.0.0.1.example:8000",
        "http://127.0.0.1:8000@service.example",
        "http://localhost:8000/redirect",
        "https://localhost",
        "http://0.0.0.0:8000",
        "http://192.168.0.7:8000",
        "http://localhost:port",
        "localhost:8000",
        "",
    ],
)
def test_other_computers_are_refused(
    address: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(load, "run", lambda *_: pytest.fail("the test must not start"))
    with pytest.raises(SystemExit) as stopped:
        load.main([address])
    assert stopped.value.code == 2
    assert "Nur diese Rechneradressen sind erlaubt" in capsys.readouterr().err


def test_no_option_allows_another_computer(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        load.main(["--help"])
    text = capsys.readouterr().out
    assert set(load.re.findall(r"--\w+", text)) == {
        "--help",
        "--users",
        "--seconds",
        "--pause",
        "--timeout",
        "--cgroup",
        "--json",
    }


def test_mixed_traffic(
    instance: Instance, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, report = report_of(instance, tmp_path, "--users", "2")
    assert code == 0
    assert (report["users"], report["errors"]) == (2, {})
    assert report["total"]["requests"] == len(instance.requests) == 20
    assert {kind: row["requests"] for kind, row in report["by_kind"].items()} == {
        "start_page": 4,
        "question": 10,
        "section": 4,
        "search": 2,
    }
    paths = [path for path, _ in instance.requests]
    assert (paths.count("/"), paths.count("/ask"), paths.count(SECTION)) == (4, 10, 4)
    assert sum(path.startswith("/search?q=") for path in paths) == 2
    asked = [parse_qs(body)["question"][0] for path, body in instance.requests if path == "/ask"]
    assert set(asked) <= set(load.QUESTIONS)
    assert len(set(asked)) == 10
    text = capsys.readouterr().out
    assert "2 Nutzer gleichzeitig" in text
    assert "Startseite 20 %, Frage 50 %, Abschnitt 20 %, Suche 10 %" in text
    assert "Fehler nach Status: keine" in text


def test_failures_are_counted_apart(
    instance: Instance, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pages = {"/": (503, "Störung"), "/ask": (200, "<h2>Fundstellen ohne Antwort</h2>")}
    instance.respond = lambda path: pages.get(path, (302, ""))
    code, report = report_of(instance, tmp_path, "--users", "1")
    assert code == 1
    # No page offers a section, so the start page takes its place. No redirect is followed.
    assert report["errors"] == {"503": 4, "ohne Antwort": 5, "302": 1}
    assert report["total"]["errors"] == len(instance.requests) == 10
    assert report["total"]["median_s"] is None
    assert report["throughput_per_s"] == 0
    assert "Fehler nach Status: 503: 4, ohne Antwort: 5, 302: 1" in capsys.readouterr().out


def test_nobody_answers(instance: Instance, tmp_path: Path) -> None:
    done = Event()

    def hang(path: str) -> tuple[int, str]:
        done.wait(10)
        return 200, ""

    instance.respond = hang
    options = ("--users", "1", "--timeout", "0.1")
    code, report = report_of(instance, tmp_path, *options, requests=1)
    done.set()
    assert (code, report["errors"]) == (1, {"Zeitüberschreitung": 1})


def test_no_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: Any) -> None:
        raise ConnectionRefusedError

    pauses: list[float] = []
    monkeypatch.setattr(load.HTTPConnection, "request", refuse)
    monkeypatch.setattr(load, "monotonic", Clock())
    monkeypatch.setattr(load, "sleep", pauses.append)
    results = load.visit(load.Plan(1, 1, seconds=20), 0)
    assert {result.error for result in results} == {"keine Verbindung"}
    assert set(pauses[1:-1]) == {1}


def test_pause_between_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    now, pauses = 0.0, []

    def pause(seconds: float) -> None:
        nonlocal now
        now += seconds
        pauses.append(seconds)

    monkeypatch.setattr(load, "monotonic", lambda: now)
    monkeypatch.setattr(load, "sleep", pause)
    monkeypatch.setattr(load, "fetch", lambda plan, kind, *_: (load.Result(kind, 0.1), ""))
    results = load.visit(load.Plan(1, 1, seconds=600, pause=10), 0)
    assert now == pytest.approx(600)
    assert len(results) == len(pauses) - 1
    assert all(5 <= seconds <= 15 for seconds in pauses[1:-1])


def test_numbers() -> None:
    results = [load.Result(load.Kind.QUESTION, seconds / 100) for seconds in range(1, 101)]
    results.append(load.Result(load.Kind.QUESTION, 0.0001, "503"))
    assert load.numbers_of(results) == {
        "requests": 101,
        "errors": 1,
        "median_s": 0.505,
        "p95_s": 0.95,
        "longest_s": 1.0,
    }


def test_memory_and_cpu_of_a_container(tmp_path: Path) -> None:
    mib = 2**20
    (tmp_path / "memory.current").write_text(f"{400 * mib}\n")
    (tmp_path / "memory.stat").write_text(f"anon {250 * mib}\ninactive_file {90 * mib}\n")
    cpu = tmp_path / "cpu.stat"
    cpu.write_text("usage_usec 1000000\nnr_periods 100\nnr_throttled 50\n")
    container = load.Container(tmp_path)
    with container.watched():
        cpu.write_text("usage_usec 3000000\nnr_periods 300\nnr_throttled 230\n")
    assert container.numbers(requests=40) == {
        "ended": False,
        "memory_peak_mb": 310,
        "own_memory_peak_mb": 250,
        "cpu_ms_per_request": 50,
        "throttled_share": 0.9,
    }


def test_container_that_dies_is_reported(
    instance: Instance, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report = report_of(instance, tmp_path, "--cgroup", str(tmp_path / "gone"), requests=1)
    assert report["container"]["ended"]
    assert "Der Container wurde während der Messung beendet." in capsys.readouterr().out


def test_pages_are_read_as_the_application_writes_them() -> None:
    assert HEADINGS[AnswerStatus.ERROR] == load.WITHOUT_ANSWER
    form = {"question": QUESTION}
    broken = Site(failed(ErrorCode.MODEL_TIMEOUT)).client.post("/ask", data=form, headers=HTMX)
    assert f">{load.WITHOUT_ANSWER}<" in broken.text
    answered = Site().client.post("/ask", data=form, headers=HTMX)
    assert f">{load.WITHOUT_ANSWER}<" not in answered.text
    assert SECTION in load._SECTION_LINK.findall(answered.text)
