"""Browser tests (T-E) against the running application.

They need the dependency group `e2e`, the browsers of Playwright and a database built with
`tools/rebuild_db.py`, whose address is in FUNDSTELLE_DATABASE_URL:

    uv run --group e2e playwright install
    uv run --group e2e pytest tests/e2e

Every test runs in Chromium at two sizes. The tests marked with `every_browser` are also for
the others: `-m every_browser --browser firefox --browser webkit`.
"""

from collections.abc import Iterator
from typing import Any

import pytest
from playwright.sync_api import ConsoleMessage, Page, expect

from tests.corpus import ROOT
from tests.e2e.server import NO_DATABASE, running_server

RECORDINGS = ROOT / "tests" / "fixtures" / "recordings" / "e2e.jsonl"
SIZES = {"phone": (360, 740), "desktop": (1280, 800)}

# The first question after the start may take longer than the 5 seconds of Playwright.
expect.set_options(timeout=15_000)


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "every_browser: worth a run in Firefox and WebKit as well")


@pytest.fixture(scope="session")
def base_url() -> Iterator[str]:
    """Answers come from recordings; a question without one is an error."""
    with running_server(
        ready="/ready",
        llm_mode="replay",
        llm_fallback_mode="",
        replay_file=RECORDINGS,
        rate_limit_per_min=100_000,
    ) as url:
        yield url


@pytest.fixture(scope="session")
def public_url() -> Iterator[str]:
    """Configured like the public service, with one question per minute and a new version."""
    with running_server(
        ready="/health",
        env="staging",
        rate_limit_secret="test",
        rate_limit_per_min=1,
        newer_version_url="https://example.org/ordnung.pdf",
        llm_mode="fake",
        embedding_backend="fake",
    ) as url:
        yield url


@pytest.fixture(scope="session")
def broken_url() -> Iterator[str]:
    """The database is down."""
    with running_server(
        ready="/health", database_url=NO_DATABASE, llm_mode="fake", embedding_backend="fake"
    ) as url:
        yield url


@pytest.fixture(params=SIZES)
def size(request: pytest.FixtureRequest) -> str:
    """Name of the window size. A test for one size sets it with `parametrize`."""
    return request.param


@pytest.fixture
def browser_context_args(browser_context_args: dict[str, Any], size: str) -> dict[str, Any]:
    width, height = SIZES[size]
    return browser_context_args | {
        "viewport": {"width": width, "height": height},
        "has_touch": size == "phone",
        "locale": "de-DE",
    }


@pytest.fixture
def page(page: Page) -> Iterator[Page]:
    """No test may leave an error in a script or a violation of the security policy."""
    problems: list[str] = []

    def keep_violation(message: ConsoleMessage) -> None:
        if message.type == "error" and "security policy" in message.text.lower().replace("-", " "):
            problems.append(message.text)

    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", keep_violation)
    yield page
    assert problems == []
