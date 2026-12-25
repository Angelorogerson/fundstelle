"""External language model through an OpenAI-compatible API, with a daily quota (ADR-0016)."""

import json

import httpx
from pydantic import SecretStr

from fundstelle.adapters.llm.http import decoded, send, token_count, unexpected_format
from fundstelle.domain.errors import QuotaExhaustedError
from fundstelle.ports.clock import Clock
from fundstelle.ports.llm import LlmRequest, LlmResult
from fundstelle.ports.usage import UsageCounter

PROVIDER = "openai_compat"
_CLOUDFLARE = "api.cloudflare.com"
_SCHEMA_NOT_MET = "JSON Mode couldn't be met"


class OpenAiCompatibleLanguageModel:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: SecretStr,
        *,
        timeout_s: float,
        daily_limit: int,
        usage: UsageCounter,
        clock: Clock,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key.get_secret_value()}"},
            timeout=timeout_s,
            transport=transport,
        )
        self._model = model
        self._daily_limit = daily_limit
        self._usage = usage
        self._clock = clock

    def generate(self, request: LlmRequest) -> LlmResult:
        # Counted before the call, because providers count failed calls as well (FR-AN-06).
        if not self._usage.try_consume(self._clock.now().date(), PROVIDER, self._daily_limit):
            raise QuotaExhaustedError("Das Tageskontingent für das Sprachmodell ist aufgebraucht")
        started = self._clock.monotonic()
        response = send(self._client, "/chat/completions", self._body(request))
        duration_ms = round((self._clock.monotonic() - started) * 1000)
        if response.is_error and _SCHEMA_NOT_MET in response.text:
            # Not an outage: the model produced nothing valid, so the service may repeat.
            return LlmResult(text="", model_name=self._model, duration_ms=duration_ms)
        answer = decoded(response)
        try:
            content = answer["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise unexpected_format() from None
        usage = answer.get("usage")
        if not isinstance(usage, dict):
            usage = {}
        return LlmResult(
            text=_as_text(content),
            model_name=self._model,
            duration_ms=duration_ms,
            input_tokens=token_count(usage.get("prompt_tokens")),
            output_tokens=token_count(usage.get("completion_tokens")),
        )

    def _body(self, request: LlmRequest) -> dict[str, object]:
        body: dict[str, object] = {
            "model": self._model,
            "messages": [{"role": "user", "content": request.prompt}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": dict(request.schema)},
            },
            "temperature": request.temperature,
            "seed": request.seed,
            "max_tokens": request.max_output_tokens,
        }
        if self._client.base_url.host == _CLOUDFLARE:
            # Reasoning is on by default there and would use up the output tokens. Other
            # providers reject the field.
            body["chat_template_kwargs"] = {"enable_thinking": False}
        return body


def _as_text(content: object) -> str:
    """Some models return the JSON as an object, and nothing if the tokens ran out."""
    if content is None:
        return ""
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
