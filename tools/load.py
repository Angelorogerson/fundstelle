"""Load test of an instance on this computer (AP-7.16). Needs only the standard library.

    python tools/load.py http://127.0.0.1:8000 --users 10 --seconds 120

Every user follows `VISIT` over and over and sends the next request when the last one is
answered, or a while later with `--pause`. Only this computer is a valid target, on purpose
without a switch: a load test would use up the free quotas of the real service.
"""

import argparse
import json
import math
import random
import re
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from html import unescape
from http.client import HTTPConnection, HTTPException
from itertools import cycle, islice
from pathlib import Path
from statistics import median
from threading import Event, Thread
from time import monotonic, perf_counter, sleep
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

LOCAL_NAMES = {"localhost", "127.0.0.1"}
ADDRESS = "127.0.0.1"  # never resolved, so that no hosts file can point somewhere else
SAMPLE_S = 0.5
RETRY_S = 1.0
NO_CONNECTION = "keine Verbindung"

# Heading of the fragment that replaces an answer the model could not give (status 200).
WITHOUT_ANSWER = "Fundstellen ohne Antwort"
_SECTION_LINK = re.compile(r'href="(/sections/[^"]+)"')


class Kind(StrEnum):
    START = "start_page"
    QUESTION = "question"
    SECTION = "section"
    SEARCH = "search"


NAMES = {
    Kind.START: "Startseite",
    Kind.QUESTION: "Frage",
    Kind.SECTION: "Abschnitt",
    Kind.SEARCH: "Suche",
}
# Ten requests of one person. A section is one that the page before it links to.
VISIT = (
    Kind.START,
    Kind.QUESTION,
    Kind.SECTION,
    Kind.QUESTION,
    Kind.QUESTION,
    Kind.SEARCH,
    Kind.SECTION,
    Kind.QUESTION,
    Kind.START,
    Kind.QUESTION,
)
QUESTIONS = (
    "Wie oft darf ich eine Prüfung wiederholen?",
    "Wie melde ich mich von einer Klausur wieder ab?",
    "Was passiert, wenn ich am Tag der Prüfung krank bin?",
    "Wer entscheidet über die Anerkennung von Leistungen aus dem Ausland?",
    "Wie lange habe ich Zeit für die Abschlussarbeit?",
    "Kann ich das Thema meiner Bachelorarbeit zurückgeben?",
    "Wie wird die Gesamtnote berechnet?",
    "Was steht in § 13?",
    "Bis wann muss eine Klausur korrigiert sein?",
    "Darf ich meine korrigierte Klausur einsehen?",
    "Welche Folgen hat ein Täuschungsversuch?",
    "Wie viele Leistungspunkte brauche ich für den Bachelor?",
    "Bekomme ich wegen einer Behinderung mehr Zeit in der Prüfung?",
    "Wer sitzt im Prüfungsausschuss?",
    "Wie lange dauert die praktische Studienphase?",
    "Darf ich eine bestandene Prüfung noch einmal schreiben, um die Note zu verbessern?",
    "Was ist ein Freiversuch und wann gilt er?",
    "Kann ich eine Hausarbeit auch auf Englisch schreiben?",
    "Wer darf meine Abschlussarbeit betreuen?",
    "Wann verliere ich den Prüfungsanspruch endgültig?",
)


@dataclass(frozen=True)
class Result:
    kind: Kind
    seconds: float
    error: str | None = None


@dataclass(frozen=True)
class Plan:
    port: int
    users: int
    seconds: float
    pause: float = 0
    timeout: float = 120


def port_of(url: str) -> int:
    """Return the port of an address on this computer; refuse every other address."""
    message = f"Nur diese Rechneradressen sind erlaubt: {', '.join(sorted(LOCAL_NAMES))}"
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise ValueError(message) from None
    if parts.scheme != "http" or parts.hostname not in LOCAL_NAMES or parts.path.strip("/"):
        raise ValueError(f"{message}, zum Beispiel http://127.0.0.1:8000")
    return port or 80


def fetch(plan: Plan, kind: Kind, target: str, form: str | None = None) -> tuple[Result, str]:
    """Send one request on a connection of its own; nothing is repeated or redirected."""
    headers = {"Connection": "close"}
    if kind in {Kind.QUESTION, Kind.SECTION}:
        headers["HX-Request"] = "true"  # what the page does with JavaScript
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    page, error = "", None
    connection = HTTPConnection(ADDRESS, plan.port, timeout=plan.timeout)
    started = perf_counter()
    try:
        connection.request("GET" if form is None else "POST", target, form, headers)
        response = connection.getresponse()
        page = response.read().decode(errors="replace")
        if response.status != 200:
            error = str(response.status)
        elif kind is Kind.QUESTION and f">{WITHOUT_ANSWER}<" in page:
            error = "ohne Antwort"
    except TimeoutError:
        error = "Zeitüberschreitung"
    except (OSError, HTTPException):
        error = NO_CONNECTION
    finally:
        connection.close()
    return Result(kind, perf_counter() - started, error), page


def visit(plan: Plan, number: int) -> list[Result]:
    """What one person does until the time is over."""
    chance = random.Random(number)
    # Neighbours start far apart in the list, so that they rarely ask the same.
    questions = islice(cycle(QUESTIONS), number * 7 % len(QUESTIONS), None)
    end = monotonic() + plan.seconds
    results: list[Result] = []
    links: list[str] = []
    sleep(chance.uniform(0, plan.pause))
    for kind in cycle(VISIT):
        if monotonic() >= end:
            return results
        if kind is Kind.QUESTION:
            result, page = fetch(plan, kind, "/ask", urlencode({"question": next(questions)}))
        elif kind is Kind.SEARCH:
            result, page = fetch(plan, kind, f"/search?q={quote(next(questions))}")
        elif kind is Kind.SECTION and links:
            result, page = fetch(plan, kind, chance.choice(links))
        else:
            result, page = fetch(plan, Kind.START, "/")
        results.append(result)
        links = [unescape(link) for link in _SECTION_LINK.findall(page)] or links
        # A refusal takes no time. Without a wait, one dead service would count thousands.
        least = RETRY_S if result.error == NO_CONNECTION else 0
        pause = max(least, chance.uniform(0.5, 1.5) * plan.pause)
        sleep(min(pause, max(0.0, end - monotonic())))
    raise AssertionError("the visit never ends by itself")


def numbers_of(results: Sequence[Result]) -> dict[str, Any]:
    """Times of the successful requests only: a quick refusal must not improve them."""
    times = sorted(result.seconds for result in results if result.error is None)
    return {
        "requests": len(results),
        "errors": len(results) - len(times),
        "median_s": round(median(times), 3) if times else None,
        "p95_s": round(times[math.ceil(0.95 * len(times)) - 1], 3) if times else None,
        "longest_s": round(times[-1], 3) if times else None,
    }


def numbers_in(file: Path) -> dict[str, int]:
    """The lines `name number` of a file such as memory.stat."""
    lines = (line.split() for line in file.read_text().splitlines())
    return {name: int(value) for name, value in lines}


class Container:
    """Memory and CPU time of a container from its control group (version 2, Linux)."""

    def __init__(self, group: Path) -> None:
        self._group = group
        self._used = self._own = 0
        self._before: dict[str, int] = {}
        self._cpu: dict[str, int] = {}
        self._ended = False

    def _sample(self) -> None:
        try:
            memory = numbers_in(self._group / "memory.stat")
            current = int((self._group / "memory.current").read_text())
            cpu = numbers_in(self._group / "cpu.stat")
        except OSError:  # the group disappears together with the container
            self._ended = True
            return
        # The same as in `docker stats`: without files the kernel can drop at once.
        self._used = max(self._used, current - memory["inactive_file"])
        self._own = max(self._own, memory["anon"])
        self._before = self._before or cpu
        self._cpu = {name: value - self._before.get(name, 0) for name, value in cpu.items()}

    @contextmanager
    def watched(self) -> Iterator[None]:
        done = Event()

        def watch() -> None:
            while not done.wait(SAMPLE_S):
                self._sample()

        self._sample()
        thread = Thread(target=watch)
        thread.start()
        try:
            yield
        finally:
            done.set()
            thread.join()
            self._sample()

    def numbers(self, requests: int) -> dict[str, Any]:
        periods = self._cpu.get("nr_periods", 0)
        throttled = self._cpu.get("nr_throttled", 0) / periods if periods else 0
        cpu_ms = self._cpu.get("usage_usec", 0) / 1000
        return {
            "ended": self._ended,
            "memory_peak_mb": round(self._used / 2**20),
            "own_memory_peak_mb": round(self._own / 2**20),
            "cpu_ms_per_request": round(cpu_ms / requests) if requests else None,
            "throttled_share": round(throttled, 2),
        }


def run(plan: Plan, group: Path | None = None) -> dict[str, Any]:
    container = Container(group) if group else None
    started = monotonic()
    with ThreadPoolExecutor(plan.users) as pool:
        if container:
            with container.watched():
                visits = list(pool.map(visit, [plan] * plan.users, range(plan.users)))
        else:
            visits = list(pool.map(visit, [plan] * plan.users, range(plan.users)))
    elapsed = monotonic() - started
    results = [result for one in visits for result in one]
    total = numbers_of(results)
    report: dict[str, Any] = {
        "users": plan.users,
        "pause_s": plan.pause,
        "elapsed_s": round(elapsed, 1),
        "throughput_per_s": round((total["requests"] - total["errors"]) / elapsed, 2),
        "total": total,
        "by_kind": {
            kind.value: numbers_of([result for result in results if result.kind is kind])
            for kind in Kind
        },
        "errors": dict(Counter(result.error for result in results if result.error)),
    }
    if container:
        report["container"] = container.numbers(len(results))
    return report


def german(value: float | None, digits: int = 2) -> str:
    return "–" if value is None else f"{value:.{digits}f}".replace(".", ",")


def as_text(report: dict[str, Any]) -> str:
    shares = Counter(VISIT)
    lines = [
        f"{report['users']} Nutzer gleichzeitig, {german(report['elapsed_s'], 0)} s,"
        f" Pause zwischen zwei Anfragen {german(report['pause_s'], 0)} s",
        "Geplante Anteile: "
        + ", ".join(f"{NAMES[kind]} {shares[kind] * 100 // len(VISIT)} %" for kind in Kind),
        "",
        f"{'':<12}{'Anfragen':>9}{'Fehler':>8}{'Median':>9}{'95 %':>9}{'längste':>9}",
    ]
    rows = {"Gesamt": report["total"]} | {
        NAMES[kind]: report["by_kind"][kind.value] for kind in Kind
    }
    lines += [
        f"{name:<12}{row['requests']:>9}{row['errors']:>8}"
        f"{german(row['median_s']):>9}{german(row['p95_s']):>9}{german(row['longest_s']):>9}"
        for name, row in rows.items()
    ]
    errors = ", ".join(f"{name}: {count}" for name, count in report["errors"].items())
    lines += [
        "",
        "Zeiten in Sekunden, nur erfolgreiche Anfragen",
        f"Fehler nach Status: {errors or 'keine'}",
        f"Durchsatz: {german(report['throughput_per_s'])} Anfragen je Sekunde",
    ]
    if container := report.get("container"):
        lines += [
            f"Speicherspitze: {container['memory_peak_mb']} MB,"
            f" davon eigener Speicher {container['own_memory_peak_mb']} MB",
            f"Rechenzeit: {container['cpu_ms_per_request']} ms je Anfrage,"
            f" gebremst in {german(container['throttled_share'] * 100, 0)} % der Zeitscheiben",
        ]
        if container["ended"]:
            lines.append("Der Container wurde während der Messung beendet.")
    return "\n".join(lines)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lasttest einer Instanz auf diesem Rechner.")
    parser.add_argument("base_url", help="http://127.0.0.1 oder http://localhost, mit Port.")
    parser.add_argument("--users", type=int, default=5, help="Nutzer gleichzeitig (Standard 5).")
    parser.add_argument(
        "--seconds", type=float, default=60, help="So lange werden Anfragen gestellt (Standard 60)."
    )
    parser.add_argument(
        "--pause",
        type=float,
        default=0,
        metavar="SEKUNDEN",
        help="Mittlere Pause zwischen Antwort und nächster Anfrage (Standard 0).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120,
        metavar="SEKUNDEN",
        help="So lange wartet ein Nutzer auf eine Antwort (Standard 120).",
    )
    parser.add_argument(
        "--cgroup", type=Path, metavar="ORDNER", help="Control Group des Containers (Linux)."
    )
    parser.add_argument(
        "--json", type=Path, metavar="DATEI", help="Ergebnis zusätzlich als JSON speichern."
    )
    options = parser.parse_args(arguments)
    try:
        port = port_of(options.base_url)
    except ValueError as error:
        parser.error(str(error))
    if options.users < 1 or options.seconds <= 0 or options.pause < 0 or options.timeout <= 0:
        parser.error("Nutzer, Sekunden und Zeitlimit müssen größer als 0 sein")

    plan = Plan(port, options.users, options.seconds, options.pause, options.timeout)
    report = run(plan, options.cgroup)
    print(as_text(report))
    if options.json:
        options.json.write_text(json.dumps(report, ensure_ascii=False) + "\n", encoding="utf-8")
    return 1 if report["errors"] or not report["total"]["requests"] else 0


if __name__ == "__main__":
    sys.exit(main())
