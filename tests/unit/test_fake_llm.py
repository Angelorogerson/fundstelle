"""The stand-in for the language model behaves as the answer service expects."""

import json

import pytest

from fundstelle.adapters.llm.fake import FakeBehaviour, FakeLanguageModel
from fundstelle.domain.errors import LanguageModelError, ModelTimeoutError
from fundstelle.ports.llm import LlmRequest

PROMPT = (
    '<quelle nr="1" stelle="RPO, § 23 Abs. 1">Erster Satz. Zweiter Satz.</quelle>\n'
    '<quelle nr="2" stelle="RPO, § 23 Abs. 2">Anderer Absatz.</quelle>\n'
    '<quelle nr="3" stelle="RPO, § 24">Dritter.</quelle>\n<frage>Wie oft?</frage>'
)
REQUEST = LlmRequest(PROMPT, {}, "Wie oft?", ("a", "b", "c"))


def output(behaviour: FakeBehaviour) -> dict[str, list[dict[str, object]]]:
    return json.loads(FakeLanguageModel(behaviour).generate(REQUEST).text)  # type: ignore[no-any-return]


def test_valid_answer_cites_the_first_two_sources() -> None:
    assert output(FakeBehaviour.VALID) == {
        "status": "answered",
        "statements": [
            {"text": "Erster Satz.", "kind": "answer", "citations": [1]},
            {"text": "Anderer Absatz.", "kind": "answer", "citations": [2]},
        ],
    }


def test_failures() -> None:
    assert output(FakeBehaviour.NOT_IN_SOURCES)["statements"] == []
    assert output(FakeBehaviour.UNKNOWN_CITATION)["statements"][1]["citations"] == [6]
    assert [s["citations"] for s in output(FakeBehaviour.NO_CITATION)["statements"]] == [[], []]
    with pytest.raises(json.JSONDecodeError):
        output(FakeBehaviour.INVALID_JSON)
    with pytest.raises(ModelTimeoutError) as error:
        FakeLanguageModel(FakeBehaviour.TIMEOUT).generate(REQUEST)
    assert error.value.code == "model_timeout"
    with pytest.raises(LanguageModelError):
        FakeLanguageModel(FakeBehaviour.UNAVAILABLE).generate(REQUEST)


def test_invalid_once_recovers() -> None:
    model = FakeLanguageModel(FakeBehaviour.INVALID_ONCE)
    assert model.generate(REQUEST).text == "Das ist kein JSON."
    assert json.loads(model.generate(REQUEST).text)["status"] == "answered"
    assert len(model.requests) == 2


def test_a_long_running_server_does_not_collect_prompts() -> None:
    model = FakeLanguageModel()
    for _ in range(150):
        model.generate(REQUEST)
    assert len(model.requests) == 100
