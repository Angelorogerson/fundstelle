"""T-U-46: replay of recorded answers (FR-AN-07), and the choice of the language model."""

import json
from pathlib import Path
from typing import Any

import pytest

from fundstelle.adapters.llm.fake import FakeLanguageModel
from fundstelle.adapters.llm.ollama import OllamaLanguageModel
from fundstelle.adapters.llm.openai_compat import OpenAiCompatibleLanguageModel
from fundstelle.adapters.llm.replay import ReplayLanguageModel
from fundstelle.bootstrap import build_language_model
from fundstelle.config import ConfigurationError, Settings
from fundstelle.domain.errors import NoRecordingError
from fundstelle.ports.llm import LanguageModel, LlmRequest

LINE: dict[str, Any] = {
    "question": "Wie oft darf ich eine Prüfung wiederholen?",
    "question_normalized": "wie oft darf ich eine prüfung wiederholen",
    "context_section_ids": ["rpo-2026:§23.1", "rpo-2026:§20.2", "rpo-2026:§23.5"],
    "response": {
        "status": "answered",
        "statements": [
            {"text": "Zweimal.\u2028Mehr nicht.", "kind": "answer", "citations": [1, 3]},
            {"text": "Im Folgesemester.", "citations": [2, 7]},
        ],
    },
    "model": "test-model",
    "prompt_version": "answer_v1",
    "recorded_at": "2027-03-20T09:00:00Z",
}


def recordings(folder: Path, *lines: dict[str, Any] | str) -> Path:
    path = folder / "recordings.jsonl"
    texts = [
        line if isinstance(line, str) else json.dumps(line, ensure_ascii=False) for line in lines
    ]
    path.write_text("\n".join(texts) + "\n", encoding="utf-8")
    return path


def request(question: str, *context: str) -> LlmRequest:
    return LlmRequest('<quelle nr="1" stelle="x">Satz.</quelle>', {}, question, context)


def test_citations_follow_the_section_ids(tmp_path: Path) -> None:
    model = ReplayLanguageModel(recordings(tmp_path, LINE))
    result = model.generate(
        request(
            "  wie oft darf ich eine  PRÜFUNG wiederholen ?!",
            "rpo-2026:§23.5",
            "rpo-2026:§1.1",
            "rpo-2026:§23.1",
        )
    )
    assert (result.model_name, result.is_recording) == ("replay", True)
    assert json.loads(result.text) == {
        "status": "answered",
        "statements": [
            {"text": "Zweimal.\u2028Mehr nicht.", "kind": "answer", "citations": [3, 1]},
            # Neither the missing section nor the invented number can become valid.
            {"text": "Im Folgesemester.", "citations": [4, 4]},
        ],
    }


def test_same_context_replays_the_same_answer(tmp_path: Path) -> None:
    line = LINE | {"response": {"status": "not_in_sources", "statements": []}}
    model = ReplayLanguageModel(recordings(tmp_path, line))
    again = [model.generate(request(LINE["question"], "a")).text for _ in range(2)]
    assert [json.loads(text) for text in again] == [line["response"]] * 2


def test_unknown_question(tmp_path: Path) -> None:
    path = recordings(tmp_path, LINE)
    with pytest.raises(NoRecordingError) as error:
        ReplayLanguageModel(path).generate(request("Was kostet das Semester?"))
    assert error.value.code == "no_recording"
    fallback = FakeLanguageModel()
    unknown = request("Was kostet das Semester?", "a")
    assert ReplayLanguageModel(path, fallback).generate(unknown).model_name == "fake"
    ReplayLanguageModel(path, fallback).generate(request(LINE["question"], "a"))
    assert fallback.requests == [unknown]


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([LINE, "{"], "Zeile 2 ist keine gültige Aufzeichnung"),
        ([LINE | {"headers": {}}], "Zeile 1 ist keine gültige Aufzeichnung"),
        ([LINE | {"response": {"statements": [{"citations": "1"}]}}], "keine gültige"),
        ([LINE | {"question": "Wie oft?"}], "question_normalized passt nicht"),
        ([LINE, "", LINE], "Zeile 3: Die Frage ist mehrfach"),
    ],
)
def test_broken_file_stops_the_start(
    tmp_path: Path, lines: list[dict[str, Any] | str], message: str
) -> None:
    with pytest.raises(ConfigurationError, match=message) as error:
        ReplayLanguageModel(recordings(tmp_path, *lines))
    assert "FUNDSTELLE_REPLAY_FILE" in str(error.value)


def test_missing_file_stops_the_start(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match=r"FUNDSTELLE_REPLAY_FILE: .* nicht lesbar"):
        ReplayLanguageModel(tmp_path / "missing.jsonl")


def built(**values: Any) -> LanguageModel:
    return build_language_model(Settings(_env_file=None, **values))


API = {"llm_api_base": "https://llm.test/v1", "llm_api_model": "m", "llm_api_key": "k"}


def test_every_mode_builds_its_model(tmp_path: Path) -> None:
    path = recordings(tmp_path, LINE)
    assert isinstance(built(llm_mode="fake"), FakeLanguageModel)
    assert isinstance(built(llm_mode="ollama", ollama_model="m"), OllamaLanguageModel)
    assert isinstance(built(llm_mode="openai_compat", **API), OpenAiCompatibleLanguageModel)
    assert isinstance(built(llm_mode="replay", replay_file=path), ReplayLanguageModel)
    with pytest.raises(ConfigurationError, match="FUNDSTELLE_OLLAMA_MODEL"):
        built(llm_mode="ollama")


def test_replay_passes_unknown_questions_to_the_fallback_mode(tmp_path: Path) -> None:
    values = {"llm_mode": "replay", "replay_file": recordings(tmp_path, LINE)}
    unknown = request("Was kostet das Semester?", "a")
    with pytest.raises(NoRecordingError):
        built(llm_fallback_mode=None, **values).generate(unknown)
    assert built(llm_fallback_mode="fake", **values).generate(unknown).model_name == "fake"
