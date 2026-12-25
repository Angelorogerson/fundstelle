"""Recording of answers (AP-4.7), T-I-12 and the way back through replay."""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from typer.testing import CliRunner

from fundstelle import bootstrap, cli
from fundstelle.adapters.llm.fake import FakeBehaviour, FakeLanguageModel
from fundstelle.adapters.llm.replay import ReplayLanguageModel
from fundstelle.bootstrap import build_recording_service
from fundstelle.config import ConfigurationError, Settings
from fundstelle.domain.answer import AbstainReason, Answer, AnswerStatus, ErrorCode, Timings
from fundstelle.domain.errors import LanguageModelError
from fundstelle.domain.models import Retriever
from fundstelle.domain.questions import normalize_question
from fundstelle.eval.gold import Split
from fundstelle.ports.llm import LanguageModel, LlmRequest, LlmResult
from fundstelle.services.recording import (
    CapturingLanguageModel,
    RecordingError,
    RecordingOutcome,
    RecordingService,
)
from tests.corpus import ROOT
from tests.unit.test_gold import GOLD
from tests.unit.test_llm_ollama import SteppingClock

QUESTION = "Wie oft darf ich eine Prüfung wiederholen?"
CONTEXT = ("rpo-2026:§23.1", "rpo-2026:§23.2")
PROMPT = "".join(f'<quelle nr="{n}" stelle="x">Satz {n}.</quelle>' for n in (1, 2))
SECRETS = re.compile(r"authorization|bearer|api_key", re.IGNORECASE)


def answer(status: AnswerStatus, **fields: object) -> Answer:
    return Answer(status, Retriever.HYBRID, (), Timings(1, 2), **fields)  # type: ignore[arg-type]


def ask_with(model: LanguageModel) -> Callable[[str], Answer]:
    """As far as recording is concerned, what the answer service does with the model."""

    def ask(question: str) -> Answer:
        if "Mensa" in question:
            return answer(AnswerStatus.ABSTAINED, abstain_reason=AbstainReason.NO_RELEVANT_SECTION)
        for _ in range(2):
            try:
                result = model.generate(LlmRequest(PROMPT, {}, question, CONTEXT))
                json.loads(result.text)
            except LanguageModelError as error:
                return answer(AnswerStatus.ERROR, error_code=ErrorCode(error.code))
            except ValueError:
                continue
            return answer(AnswerStatus.ANSWERED, prompt_version="answer_v1")
        return answer(AnswerStatus.ERROR, error_code=ErrorCode.INVALID_MODEL_OUTPUT)

    return ask


def service(out: Path, behaviour: FakeBehaviour = FakeBehaviour.VALID) -> RecordingService:
    model = CapturingLanguageModel(FakeLanguageModel(behaviour))
    clock = SteppingClock(datetime(2027, 3, 20, 9, tzinfo=UTC))
    return RecordingService(ask_with(model), model, clock, out)


def test_line_has_the_documented_format(tmp_path: Path) -> None:
    out = tmp_path / "new" / "demo.jsonl"
    assert service(out).record(QUESTION) == RecordingOutcome(recorded=True)
    text = out.read_bytes().decode("utf-8")
    assert text.endswith("}\n") and "\r" not in text and "Prüfung" in text
    assert SECRETS.search(text) is None
    assert json.loads(text) == {
        "question": QUESTION,
        "question_normalized": "wie oft darf ich eine prüfung wiederholen",
        "context_section_ids": list(CONTEXT),
        "response": {
            "status": "answered",
            "statements": [
                {"text": "Satz 1.", "kind": "answer", "citations": [1]},
                {"text": "Satz 2.", "kind": "answer", "citations": [2]},
            ],
        },
        "model": "fake",
        "prompt_version": "answer_v1",
        "recorded_at": "2027-03-20T09:00:00Z",
    }
    assert [path.name for path in out.parent.iterdir()] == ["demo.jsonl"]


def test_recording_can_be_replayed(tmp_path: Path) -> None:
    out = tmp_path / "demo.jsonl"
    service(out).record(QUESTION)
    result = ReplayLanguageModel(out).generate(LlmRequest("", {}, QUESTION, CONTEXT[::-1]))
    statements = json.loads(result.text)["statements"]
    assert [statement["citations"] for statement in statements] == [[2], [1]]


def test_errors_and_abstentions_without_a_call_are_not_recorded(tmp_path: Path) -> None:
    out = tmp_path / "demo.jsonl"
    timeout = service(out, FakeBehaviour.TIMEOUT).record(QUESTION)
    invalid = service(out, FakeBehaviour.INVALID_JSON).record(QUESTION)
    assert timeout == RecordingOutcome(False, ErrorCode.MODEL_TIMEOUT)
    assert invalid == RecordingOutcome(False, ErrorCode.INVALID_MODEL_OUTPUT)
    recorder = service(out)
    assert not out.exists()
    recorder.record(QUESTION)
    assert recorder.record("Was gibt es in der Mensa?") == RecordingOutcome(False)
    assert out.read_text(encoding="utf-8").count("\n") == 1


def test_second_attempt_is_the_one_recorded(tmp_path: Path) -> None:
    out = tmp_path / "demo.jsonl"
    assert service(out, FakeBehaviour.INVALID_ONCE).record(QUESTION).recorded
    assert json.loads(out.read_text(encoding="utf-8"))["response"]["status"] == "answered"


def test_file_is_extended_and_a_failure_keeps_the_old_recording(tmp_path: Path) -> None:
    out = tmp_path / "demo.jsonl"
    service(out).record(QUESTION)
    service(out).record("Was gilt bei Krankheit?")
    service(out, FakeBehaviour.TIMEOUT).record(QUESTION)
    service(out, FakeBehaviour.NOT_IN_SOURCES).record("wie oft darf ich eine Prüfung wiederholen")
    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [line["response"]["status"] for line in lines] == ["not_in_sources", "answered"]


def test_foreign_file_is_not_overwritten(tmp_path: Path) -> None:
    out = tmp_path / "examples.yaml"
    out.write_text("examples: []\n", encoding="utf-8")
    with pytest.raises(RecordingError, match="keine lesbaren Aufzeichnungen"):
        service(out)
    blocked = tmp_path / "file"
    blocked.touch()
    with pytest.raises(RecordingError, match="nicht beschreibbar"):
        service(blocked / "demo.jsonl").record(QUESTION)


def test_replay_mode_cannot_record(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="replay"):
        build_recording_service(Settings(_env_file=None, llm_mode="replay"), tmp_path / "x.jsonl")


def test_configured_model_is_captured(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(
        bootstrap,
        "build_ask_service",
        lambda settings, *, language_model: SimpleNamespace(ask=ask_with(language_model)),
    )
    out = tmp_path / "demo.jsonl"
    assert build_recording_service(Settings(_env_file=None, llm_mode="fake"), out).record(QUESTION)
    assert recorded_questions(out) == {normalize_question(QUESTION)}


@pytest.fixture
def command(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Callable[..., tuple[int, str]]:
    """Runs `fundstelle record` without database and model."""
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(cli, "require_index", lambda settings: None)

    def run(content: object, behaviour: FakeBehaviour = FakeBehaviour.VALID) -> tuple[int, str]:
        monkeypatch.setattr(
            cli, "build_recording_service", lambda settings, out: service(out, behaviour)
        )
        source = tmp_path / "questions.yaml"
        source.write_text(yaml.safe_dump(content, allow_unicode=True), encoding="utf-8")
        result = CliRunner().invoke(
            cli.app,
            ["record", "--questions", str(source), "--out", str(tmp_path / "out.jsonl")],
            catch_exceptions=False,
        )
        return result.exit_code, result.output

    return run


def test_command_counts_answers(command: Callable[..., tuple[int, str]], tmp_path: Path) -> None:
    questions = ["Was gilt für Testfrage eins?", "Was gibt es heute in der Mensa?"]
    code, output = command({"examples": [*questions, "was gilt für Testfrage eins"]})
    assert code == 0
    assert "2 Fragen | 2 gültige Antworten | 0 ungültige Antworten" in output
    assert "1 aufgezeichnet in" in output
    code, output = command({"topics": [{"key": "x", "examples": questions}]}, FakeBehaviour.TIMEOUT)
    assert code == 1
    assert "2 Fragen | 1 gültige Antworten | 1 ungültige Antworten" in output
    assert "model_timeout" in output
    assert len((tmp_path / "out.jsonl").read_text(encoding="utf-8").splitlines()) == 1


def test_command_never_records_the_test_split(
    command: Callable[..., tuple[int, str]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    items = [
        GOLD.items[0].model_copy(update={"id": f"q-00{n}", "question": question, "split": split})
        for n, (question, split) in enumerate(
            [("Frage zum Üben?", Split.DEV), ("Frage zum Messen?", Split.TEST)]
        )
    ]
    gold = GOLD.model_copy(update={"items": items}).model_dump(mode="json")
    gold_file = tmp_path / "gold.yaml"
    gold_file.write_text(yaml.safe_dump(gold), encoding="utf-8")
    monkeypatch.setattr(cli, "GOLD_FILE", gold_file)
    code, output = command({"examples": ["frage zum  messen", "Freie Frage?"]})
    assert code == 0
    assert "Übersprungen, gehört zum Testteil: frage zum  messen" in output
    assert recorded_questions(tmp_path / "out.jsonl") == {"freie frage"}
    (tmp_path / "out.jsonl").unlink()
    assert command(gold)[0] == 0
    assert recorded_questions(tmp_path / "out.jsonl") == {"frage zum üben"}


@pytest.mark.parametrize("content", [None, ["Eine Frage"], {"examples": [1]}, {"terms": []}])
def test_command_needs_questions(command: Callable[..., tuple[int, str]], content: object) -> None:
    code, output = command(content)
    assert code == 1
    assert "Fragen" in output and "Traceback" not in output


def recorded_questions(path: Path) -> set[str]:
    lines = path.read_text(encoding="utf-8").split("\n")
    return {json.loads(line)["question_normalized"] for line in lines if line}


def test_published_recordings_are_clean() -> None:  # T-I-12
    withheld = {normalize_question(i.question) for i in GOLD.items if i.split is Split.TEST}
    for path in (ROOT / "data" / "recordings").rglob("*.jsonl"):
        ReplayLanguageModel(path)
        assert SECRETS.search(path.read_text(encoding="utf-8")) is None, path
        assert recorded_questions(path).isdisjoint(withheld), path


def test_capture_keeps_the_last_success_only() -> None:
    model = CapturingLanguageModel(FakeLanguageModel(FakeBehaviour.UNAVAILABLE))
    with pytest.raises(LanguageModelError):
        model.generate(LlmRequest(PROMPT, {}, QUESTION, CONTEXT))
    assert model.last is None
    model = CapturingLanguageModel(FakeLanguageModel())
    request = LlmRequest(PROMPT, {}, QUESTION, CONTEXT)
    result: LlmResult = model.generate(request)
    assert model.last == (request, result)
