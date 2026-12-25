"""T-I-11 and T-U-45: the external language model and its daily quota."""

import json
import logging
import traceback
from collections import Counter
from datetime import UTC, date, datetime

import httpx
import pytest
import respx
from pydantic import SecretStr

from fundstelle.adapters.llm.openai_compat import OpenAiCompatibleLanguageModel
from fundstelle.domain.errors import (
    LanguageModelError,
    ModelTimeoutError,
    ModelUnavailableError,
    QuotaExhaustedError,
)
from fundstelle.ports.llm import LlmRequest
from tests.corpus import ROOT
from tests.unit.test_llm_ollama import REQUEST, SCHEMA, SteppingClock

FIXTURES = ROOT / "tests" / "fixtures" / "llm"
RESPONSE = json.loads((FIXTURES / "openai_chat.json").read_text(encoding="utf-8"))
QUOTA = json.loads((FIXTURES / "cloudflare_quota.json").read_text(encoding="utf-8"))
KEY = "not-a-real-key"
BASE = "https://llm.test/v1"
CLOUDFLARE = "https://api.cloudflare.com/client/v4/accounts/0/ai/v1"


class MemoryUsage:
    def __init__(self) -> None:
        self.calls: Counter[tuple[date, str]] = Counter()

    def try_consume(self, day: date, provider: str, limit: int) -> bool:
        if self.calls[day, provider] >= limit:
            return False
        self.calls[day, provider] += 1
        return True


@pytest.fixture
def router() -> respx.Router:
    return respx.Router()


def language_model(
    router: respx.Router,
    *,
    base: str = BASE,
    limit: int = 150,
    usage: MemoryUsage | None = None,
    clock: SteppingClock | None = None,
) -> OpenAiCompatibleLanguageModel:
    return OpenAiCompatibleLanguageModel(
        base,
        "test-model",
        SecretStr(KEY),
        timeout_s=60,
        daily_limit=limit,
        usage=usage or MemoryUsage(),
        clock=clock or SteppingClock(),
        transport=httpx.MockTransport(router.handler),
    )


def test_answer_with_duration_and_tokens(router: respx.Router) -> None:  # T-I-11
    route = router.post(f"{BASE}/chat/completions").respond(json=RESPONSE)
    result = language_model(router).generate(REQUEST)
    assert result.text == RESPONSE["choices"][0]["message"]["content"]
    assert (result.model_name, result.duration_ms) == ("test-model", 250)
    assert (result.input_tokens, result.output_tokens) == (812, 41)
    sent = route.calls.last.request
    assert sent.headers["Authorization"] == f"Bearer {KEY}"
    assert set(sent.extensions["timeout"].values()) == {60}
    assert json.loads(sent.content) == {
        "model": "test-model",
        "messages": [{"role": "user", "content": "Geheimer Prompt"}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": SCHEMA},
        },
        "temperature": 0,
        "seed": 42,
        "max_tokens": 512,
    }


def test_cloudflare_answers_without_reasoning(router: respx.Router) -> None:
    route = router.post(f"{CLOUDFLARE}/chat/completions").respond(json=RESPONSE)
    language_model(router, base=f"{CLOUDFLARE}/").generate(REQUEST)
    body = json.loads(route.calls.last.request.content)
    assert body["chat_template_kwargs"] == {"enable_thinking": False}


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.Response(429, json=QUOTA), QuotaExhaustedError),
        (httpx.Response(500), ModelUnavailableError),
        (httpx.Response(504), ModelUnavailableError),
        (httpx.Response(401, json={"error": KEY}), ModelUnavailableError),
        (httpx.Response(302, headers={"Location": "https://x.test"}), ModelUnavailableError),
        (httpx.Response(200, json={"choices": []}), ModelUnavailableError),
        (httpx.Response(200, json={"result": "Geheimer Prompt"}), ModelUnavailableError),
        (httpx.ReadTimeout("read"), ModelTimeoutError),
        (httpx.ConnectError("refused"), ModelUnavailableError),
        (httpx.LocalProtocolError(f"Illegal header value b'Bearer {KEY}'"), ModelUnavailableError),
    ],
)
def test_failures_are_mapped_and_reveal_nothing(
    router: respx.Router,
    caplog: pytest.LogCaptureFixture,
    answer: object,
    expected: type[LanguageModelError],
) -> None:
    caplog.set_level(logging.DEBUG)
    route = router.post(f"{BASE}/chat/completions").mock(side_effect=[answer])
    model = language_model(router)
    with pytest.raises(LanguageModelError) as error:
        model.generate(REQUEST)
    assert type(error.value) is expected
    assert route.call_count == 1
    logging.getLogger("test").error("failed", exc_info=error.value)
    seen = caplog.text + repr(model) + "".join(traceback.format_exception(error.value, limit=0))
    assert "failed" in seen
    assert KEY not in seen
    assert "Geheime" not in seen


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Das ist kein JSON.", "Das ist kein JSON."),
        ({"status": "not_in_sources"}, '{"status": "not_in_sources"}'),
        (None, ""),
    ],
)
def test_output_reaches_the_service_as_text(
    router: respx.Router, content: object, expected: str
) -> None:
    router.post(f"{BASE}/chat/completions").respond(
        json={"choices": [{"message": {"content": content}}], "usage": None}
    )
    result = language_model(router).generate(REQUEST)
    assert (result.text, result.input_tokens) == (expected, None)


def test_unmet_schema_is_invalid_output_and_no_outage(router: respx.Router) -> None:
    router.post(f"{BASE}/chat/completions").respond(
        400, json={"errors": [{"message": "AiError: JSON Mode couldn't be met"}]}
    )
    assert language_model(router).generate(REQUEST).text == ""


def test_own_limit_stops_the_call_until_the_next_day(router: respx.Router) -> None:  # T-U-45
    route = router.post(f"{BASE}/chat/completions").mock(
        side_effect=[
            httpx.Response(200, json=RESPONSE),
            httpx.Response(500),
            httpx.Response(200, json=RESPONSE),
        ]
    )
    usage = MemoryUsage()
    clock = SteppingClock(datetime(2027, 3, 1, 23, 59, tzinfo=UTC))
    model = language_model(router, limit=2, usage=usage, clock=clock)
    model.generate(REQUEST)
    with pytest.raises(ModelUnavailableError):
        model.generate(REQUEST)  # A failed call counts as well.
    with pytest.raises(QuotaExhaustedError):
        model.generate(REQUEST)
    assert route.call_count == 2
    clock.time = datetime(2027, 3, 2, tzinfo=UTC)
    model.generate(REQUEST)
    assert route.call_count == 3
    assert usage.calls == {
        (date(2027, 3, 1), "openai_compat"): 2,
        (date(2027, 3, 2), "openai_compat"): 1,
    }


def test_request_fields_are_passed_on(router: respx.Router) -> None:
    route = router.post(f"{BASE}/chat/completions").respond(json=RESPONSE)
    language_model(router).generate(
        LlmRequest("p", {}, "f", (), max_output_tokens=9, temperature=0.5, seed=7)
    )
    body = json.loads(route.calls.last.request.content)
    assert (body["max_tokens"], body["temperature"], body["seed"]) == (9, 0.5, 7)
