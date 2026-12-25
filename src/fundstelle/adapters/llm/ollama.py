"""Local language model through Ollama."""

import httpx

from fundstelle.adapters.llm.http import decoded, send, token_count, unexpected_format
from fundstelle.ports.clock import Clock
from fundstelle.ports.llm import LlmRequest, LlmResult


class OllamaLanguageModel:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        timeout_s: float,
        clock: Clock,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport)
        self._model = model
        self._clock = clock

    def generate(self, request: LlmRequest) -> LlmResult:
        started = self._clock.monotonic()
        answer = decoded(
            send(
                self._client,
                "/api/chat",
                {
                    "model": self._model,
                    "messages": [{"role": "user", "content": request.prompt}],
                    "format": dict(request.schema),
                    "stream": False,
                    # Reasoning would use up the output tokens before the answer starts.
                    "think": False,
                    "options": {
                        "temperature": request.temperature,
                        "seed": request.seed,
                        "num_predict": request.max_output_tokens,
                    },
                },
            )
        )
        try:
            text = answer["message"]["content"]
        except (KeyError, TypeError):
            raise unexpected_format() from None
        if not isinstance(text, str):
            raise unexpected_format()
        return LlmResult(
            text=text,
            model_name=self._model,
            duration_ms=round((self._clock.monotonic() - started) * 1000),
            input_tokens=token_count(answer.get("prompt_eval_count")),
            output_tokens=token_count(answer.get("eval_count")),
        )
