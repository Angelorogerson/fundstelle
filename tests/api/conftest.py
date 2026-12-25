from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fundstelle.api.app import create_app
from fundstelle.config import Settings
from tests.api.standins import services


@pytest.fixture
def settings() -> Settings:
    """Enough requests per minute that only the tests of the limit reach it."""
    return Settings(_env_file=None, env="local", llm_mode="fake", rate_limit_per_min=1000)


@pytest.fixture
def make_app(settings: Settings) -> Callable[..., FastAPI]:
    def make(**parts: object) -> FastAPI:
        return create_app(services(**{"settings": settings} | parts))

    return make


@pytest.fixture
def make_client(make_app: Callable[..., FastAPI]) -> Callable[..., TestClient]:
    def make(**parts: object) -> TestClient:
        return TestClient(make_app(**parts))

    return make


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client()
