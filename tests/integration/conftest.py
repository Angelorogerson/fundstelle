"""Integration tests need an empty PostgreSQL with pgvector.

They only use FUNDSTELLE_TEST_DATABASE_URL, never FUNDSTELLE_DATABASE_URL, because they
drop what they create. Without the variable they are skipped locally and fail in CI.
"""

import os

import pytest


@pytest.fixture
def test_database_url(monkeypatch: pytest.MonkeyPatch) -> str:
    url = os.environ.get("FUNDSTELLE_TEST_DATABASE_URL", "")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("FUNDSTELLE_TEST_DATABASE_URL is not set")
        pytest.skip("FUNDSTELLE_TEST_DATABASE_URL is not set")
    monkeypatch.setenv("FUNDSTELLE_DATABASE_URL", url)
    return url
