"""Smoke test of a running instance (T-E-10). Needs only the standard library.

    python tools/smoke.py https://fundstelle.onrender.com
    PUBLIC_URL=https://… python tools/smoke.py --health-only

Checks `/health`, `/ready` and one example question. A check that cannot pass yet, because
service or database are waking up, is repeated for up to three minutes (`--wait`). An answer
in the state `error`, or one without evidence, fails at once.
"""

import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from http.client import HTTPException
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

QUESTION = "Wie oft darf ich eine Prüfung wiederholen?"
PAUSE_S = 10.0
# The free host may keep a request waiting until the service is awake.
TIMEOUT_S = 90.0


class SmokeError(Exception):
    """A check failed. The message is German and says which one."""


class NotYetError(SmokeError):
    """The check may pass after a cold start or when a deployment is finished."""


def fetch(base: str, path: str, body: dict[str, str] | None = None) -> dict[str, Any]:
    """Return the JSON object of the response, a POST if there is a body."""
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    data = None if body is None else json.dumps(body).encode()
    try:
        with urlopen(Request(base + path, data, headers), timeout=TIMEOUT_S) as response:
            content = json.loads(response.read())
    except HTTPError as error:
        raise NotYetError(f"{path} antwortet mit Status {error.code}") from None
    except (OSError, HTTPException):
        raise NotYetError(f"{path} ist nicht erreichbar") from None
    except ValueError:  # for example the waiting page of the host
        raise NotYetError(f"{path} liefert kein JSON") from None
    if not isinstance(content, dict):
        raise NotYetError(f"{path} liefert kein JSON-Objekt")
    return content


def check_health(base: str, version: str | None) -> str:
    health = fetch(base, "/health")
    if health.get("status") != "ok":
        raise NotYetError("/health meldet nicht den Zustand ok")
    running = health.get("version")
    if version is not None and running != version:
        raise NotYetError(f"/health meldet Version {running or 'unbekannt'} statt {version}")
    return f"/health, Version {running or 'unbekannt'}"


def check_ready(base: str) -> str:
    if fetch(base, "/ready").get("status") != "ready":
        raise NotYetError("/ready meldet nicht den Zustand ready")
    return "/ready"


def check_answer(base: str) -> str:
    answer = fetch(base, "/api/v1/ask", {"question": QUESTION})
    status = answer.get("answer_status")
    if status != "answered":
        reason = answer.get("error_code") or answer.get("abstain_reason") or "ohne Grund"
        raise SmokeError(f"Die Beispielfrage ergibt den Zustand {status} ({reason})")
    statements, citations = answer.get("statements") or [], answer.get("citations") or []
    if not statements or not citations:
        raise SmokeError("Die Antwort hat keine Aussage oder keine Fundstelle")
    if not all(statement.get("citation_indexes") for statement in statements):
        raise SmokeError("Eine Aussage der Antwort hat keine Fundstelle")
    return f"Beispielfrage, {len(statements)} Aussagen, {len(citations)} Fundstellen"


def repeat(check: Callable[[], str], wait: float) -> str:
    deadline = time.monotonic() + wait
    while True:
        try:
            return check()
        except NotYetError:
            if time.monotonic() + PAUSE_S > deadline:
                raise
        time.sleep(PAUSE_S)


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rauchtest einer laufenden Instanz.")
    parser.add_argument(
        "base_url",
        nargs="?",
        default=os.environ.get("PUBLIC_URL", ""),
        help="Adresse des Dienstes, sonst aus PUBLIC_URL.",
    )
    parser.add_argument("--health-only", action="store_true", help="Nur /health abrufen.")
    parser.add_argument("--expect-version", metavar="VERSION", help="Diese Version muss laufen.")
    parser.add_argument(
        "--wait",
        type=float,
        default=180,
        metavar="SEKUNDEN",
        help="So lange wird jede Prüfung wiederholt (Standard 180, 0 für einen Versuch).",
    )
    options = parser.parse_args(arguments)
    base = options.base_url.rstrip("/")
    if not base.startswith(("https://", "http://")):
        parser.error("Die Adresse fehlt oder beginnt nicht mit https:// oder http://")

    checks: list[Callable[[], str]] = [lambda: check_health(base, options.expect_version)]
    if not options.health_only:
        checks += [lambda: check_ready(base), lambda: check_answer(base)]
    try:
        for check in checks:
            print(f"OK: {repeat(check, options.wait)}", flush=True)
    except SmokeError as error:
        print(f"FEHLER: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
