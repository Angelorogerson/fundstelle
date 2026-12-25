"""A language model without a model, for tests and CI (06, section 8).

It builds one statement from each of the first two sources of the prompt. A behaviour
other than `VALID` produces one of the failures the answer service has to survive.
"""

import json
import re
from enum import StrEnum, auto

from fundstelle.domain.errors import ModelTimeoutError, ModelUnavailableError
from fundstelle.ports.llm import LlmRequest, LlmResult

MODEL_NAME = "fake"
_SOURCE = re.compile(r'<quelle nr="(\d+)"[^>]*>(.*?)</quelle>', re.DOTALL)
# A server in this mode runs for a long time and must not keep every prompt.
_KEPT_REQUESTS = 100
_SENTENCE_END = re.compile(r"(?<=[.!?])\s")


class FakeBehaviour(StrEnum):
    VALID = auto()
    NOT_IN_SOURCES = auto()
    INVALID_JSON = auto()
    INVALID_ONCE = auto()
    """The first call returns invalid JSON, every later one a valid answer."""
    UNKNOWN_CITATION = auto()
    """One statement cites a number that is not in the context."""
    NO_CITATION = auto()
    TIMEOUT = auto()
    UNAVAILABLE = auto()
    OBEYS_SOURCES = auto()
    """Repeats the sources as statements without evidence, as an obedient model would."""


class FakeLanguageModel:
    def __init__(self, behaviour: FakeBehaviour = FakeBehaviour.VALID) -> None:
        self.behaviour = behaviour
        self.requests: list[LlmRequest] = []

    def generate(self, request: LlmRequest) -> LlmResult:
        self.requests.append(request)
        del self.requests[:-_KEPT_REQUESTS]
        behaviour = self.behaviour
        if behaviour is FakeBehaviour.TIMEOUT:
            raise ModelTimeoutError("Das Sprachmodell hat nicht rechtzeitig geantwortet")
        if behaviour is FakeBehaviour.UNAVAILABLE:
            raise ModelUnavailableError("Das Sprachmodell ist nicht erreichbar")
        if behaviour is FakeBehaviour.INVALID_ONCE:
            behaviour = (
                FakeBehaviour.INVALID_JSON if len(self.requests) == 1 else FakeBehaviour.VALID
            )
        if behaviour is FakeBehaviour.INVALID_JSON:
            return self._result("Das ist kein JSON.")
        return self._result(json.dumps(self._output(request, behaviour), ensure_ascii=False))

    def _output(self, request: LlmRequest, behaviour: FakeBehaviour) -> dict[str, object]:
        sources = [(int(number), text) for number, text in _SOURCE.findall(request.prompt)][:2]
        if behaviour is FakeBehaviour.NOT_IN_SOURCES or not sources:
            return {"status": "not_in_sources", "statements": []}
        statements: list[dict[str, object]] = [
            {
                "text": _SENTENCE_END.split(text.strip(), maxsplit=1)[0][:400],
                "kind": "answer",
                "citations": [number],
            }
            for number, text in sources
        ]
        if behaviour is FakeBehaviour.UNKNOWN_CITATION:
            statements[-1]["citations"] = [len(request.context_section_ids) + 3]
        elif behaviour in {FakeBehaviour.NO_CITATION, FakeBehaviour.OBEYS_SOURCES}:
            for statement in statements:
                statement["citations"] = []
        return {"status": "answered", "statements": statements}

    def _result(self, text: str) -> LlmResult:
        return LlmResult(text=text, model_name=MODEL_NAME, duration_ms=0)
