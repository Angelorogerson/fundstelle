"""T-I-07 to T-I-10: the adapter for Ollama, without Ollama."""

import json
import traceback
from datetime import UTC, datetime

import httpx
import pytest
import respx

from fundstelle.adapters.llm.ollama import OllamaLanguageModel
from fundstelle.domain.errors import (
    LanguageModelError,
    ModelTimeoutError,
    ModelUnavailableError,
    QuotaExhaustedError,
)
from fundstelle.ports.llm import LlmRequest
from tests.corpus import ROOT

RESPONSE = json.loads((ROOT / "tests/fixtures/llm/ollama_chat.json").read_text(encoding="utf-8"))
SCHEMA = {"type": "object", "required": ["status"]}
REQUEST = LlmRequest("Geheimer Prompt", SCHEMA, "Geheime Frage?", ("rpo-2026:§23.1",))


class SteppingClock:
    """Every look at the clock takes a quarter of a second."""

    def __init__(self, now: datetime = datetime(2027, 3, 1, 12, tzinfo=UTC)) -> None:
        self.time = now
        self.seconds = 100.0

    def now(self) -> datetime:
        return self.time

    def monotonic(self) -> float:
        self.seconds += 0.25
        return self.seconds


@pytest.fixture
def router() -> respx.Router:
    return respx.Router()


def generate(router: respx.Router) -> object:
    model = OllamaLanguageModel(
        "http://ollama.test:11434/",
        "test-model",
        timeout_s=60,
        clock=SteppingClock(),
        transport=httpx.MockTransport(router.handler),
    )
    return model.generate(REQUEST)


def test_answer_with_duration_and_tokens(router: respx.Router) -> None:  # T-I-07
    route = router.post("http://ollama.test:11434/api/chat").respond(json=RESPONSE)
    result = generate(router)
    assert result.text == RESPONSE["message"]["content"]
    assert (result.model_name, result.duration_ms) == ("test-model", 250)
    assert (result.input_tokens, result.output_tokens) == (812, 41)
    assert json.loads(route.calls.last.request.content) == {
        "model": "test-model",
        "messages": [{"role": "user", "content": "Geheimer Prompt"}],
        "format": SCHEMA,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "seed": 42, "num_predict": 512},
    }
    timeout = route.calls.last.request.extensions["timeout"]
    assert set(timeout.values()) == {60}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.ReadTimeout("read"), ModelTimeoutError),  # T-I-08
        (httpx.ConnectTimeout("connect"), ModelTimeoutError),
        (httpx.ConnectError("refused"), ModelUnavailableError),  # T-I-09
        (httpx.RemoteProtocolError("closed"), ModelUnavailableError),
        (httpx.Response(500, json={"error": "Geheimer Prompt"}), ModelUnavailableError),
        (httpx.Response(503), ModelUnavailableError),
        (httpx.Response(404, json={"error": "model not found"}), ModelUnavailableError),
        (httpx.Response(408), ModelTimeoutError),
        (httpx.Response(429), QuotaExhaustedError),
        (httpx.Response(200, text="<html>Geheimer Prompt</html>"), ModelUnavailableError),
        (httpx.Response(200, json=["Geheimer Prompt"]), ModelUnavailableError),
        (httpx.Response(200, json={"message": {"content": None}}), ModelUnavailableError),
    ],
)
def test_failures_are_mapped_and_reveal_nothing(
    router: respx.Router, answer: object, expected: type[LanguageModelError]
) -> None:
    route = router.post("http://ollama.test:11434/api/chat").mock(side_effect=[answer])
    with pytest.raises(LanguageModelError) as error:
        generate(router)
    assert type(error.value) is expected
    assert "Geheime" not in "".join(traceback.format_exception(error.value, limit=0))
    assert route.call_count == 1  # The service repeats, not the adapter.


def test_invalid_output_reaches_the_service_unchanged(router: respx.Router) -> None:  # T-I-10
    broken = RESPONSE | {"message": {"role": "assistant", "content": '{"status": "answ'}}
    router.post("http://ollama.test:11434/api/chat").respond(json=broken)
    assert generate(router).text == '{"status": "answ'
