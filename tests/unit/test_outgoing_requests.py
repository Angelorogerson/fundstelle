"""The service calls only the addresses of its settings (OWASP A10, SSRF)."""

from collections.abc import Callable
from dataclasses import replace

import httpx
import pytest
from pydantic import SecretStr

from fundstelle.adapters.llm.ollama import OllamaLanguageModel
from fundstelle.adapters.llm.openai_compat import OpenAiCompatibleLanguageModel
from fundstelle.domain.errors import ModelUnavailableError
from fundstelle.ports.llm import LanguageModel
from tests.unit.test_llm_ollama import REQUEST, SteppingClock
from tests.unit.test_llm_openai_compat import MemoryUsage

type Build = Callable[[httpx.BaseTransport], LanguageModel]

INTERNAL = "http://169.254.169.254/latest/meta-data/"


def ollama(transport: httpx.BaseTransport) -> LanguageModel:
    return OllamaLanguageModel(
        "https://llm.test", "model", timeout_s=60, clock=SteppingClock(), transport=transport
    )


def openai_compat(transport: httpx.BaseTransport) -> LanguageModel:
    return OpenAiCompatibleLanguageModel(
        "https://llm.test/v1",
        "model",
        SecretStr("not-a-real-key"),
        timeout_s=60,
        daily_limit=150,
        usage=MemoryUsage(),
        clock=SteppingClock(),
        transport=transport,
    )


@pytest.mark.parametrize("build", [ollama, openai_compat])
@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_redirect_of_the_provider_is_not_followed(build: Build, status: int) -> None:
    """It would carry the question, and to the same host the key, to another address."""
    called: list[str] = []

    def redirect(request: httpx.Request) -> httpx.Response:
        called.append(request.url.host)
        return httpx.Response(status, headers={"Location": INTERNAL})

    model = build(httpx.MockTransport(redirect))
    request = replace(REQUEST, question=INTERNAL, prompt=f"Lies {INTERNAL}")
    with pytest.raises(ModelUnavailableError):
        model.generate(request)
    assert called == ["llm.test"]
