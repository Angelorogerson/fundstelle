"""Replay of recorded answers (FR-AN-07). The format is written by `services/recording.py`."""

import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from fundstelle.config import ConfigurationError
from fundstelle.domain.errors import NoRecordingError
from fundstelle.domain.questions import normalize_question
from fundstelle.ports.llm import LanguageModel, LlmRequest, LlmResult

MODEL_NAME = "replay"


class _Statement(BaseModel):
    model_config = ConfigDict(extra="allow", frozen=True)

    citations: list[int] = []


class _Response(BaseModel):
    """Only what replay has to translate; the service checks the rest like a live answer."""

    model_config = ConfigDict(extra="allow", frozen=True)

    statements: list[_Statement] = []


class _Recording(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str
    question_normalized: str
    context_section_ids: list[str]
    response: _Response
    model: str
    prompt_version: str | None
    recorded_at: AwareDatetime


class ReplayLanguageModel:
    """Reads the file once, so a broken one stops the start and not a visitor."""

    def __init__(self, path: Path, fallback: LanguageModel | None = None) -> None:
        self._recordings = _load(path)
        self._fallback = fallback

    def generate(self, request: LlmRequest) -> LlmResult:
        recording = self._recordings.get(normalize_question(request.question))
        if recording is not None:
            text = _translated(recording, request.context_section_ids)
            return LlmResult(text=text, model_name=MODEL_NAME, duration_ms=0, is_recording=True)
        if self._fallback is not None:
            return self._fallback.generate(request)
        raise NoRecordingError("Zu dieser Frage gibt es keine Aufzeichnung")


def _translated(recording: _Recording, context: Sequence[str]) -> str:
    """The recorded answer with the numbers of the current context.

    A citation without a counterpart gets the first number after the context. It cannot be
    valid, so the check of citations removes it like any other invented number.
    """
    current = {section_id: number for number, section_id in enumerate(context, start=1)}
    numbers = {
        number: current[section_id]
        for number, section_id in enumerate(recording.context_section_ids, start=1)
        if section_id in current
    }
    response = recording.response.model_dump()
    for statement in response["statements"]:
        statement["citations"] = [
            numbers.get(number, len(context) + 1) for number in statement["citations"]
        ]
    return json.dumps(response, ensure_ascii=False)


def _load(path: Path) -> dict[str, _Recording]:
    try:
        # Not splitlines(): it also splits at separators that JSON allows inside a string.
        lines = path.read_text(encoding="utf-8").split("\n")
    except (OSError, UnicodeDecodeError):
        raise ConfigurationError(
            f"FUNDSTELLE_REPLAY_FILE: {path.as_posix()} ist nicht lesbar"
        ) from None
    recordings: dict[str, _Recording] = {}
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        place = f"FUNDSTELLE_REPLAY_FILE: {path.as_posix()}, Zeile {number}"
        try:
            recording = _Recording.model_validate_json(line)
        except ValidationError:
            raise ConfigurationError(f"{place} ist keine gültige Aufzeichnung") from None
        key = recording.question_normalized
        if key != normalize_question(recording.question):
            raise ConfigurationError(f"{place}: question_normalized passt nicht zur Frage")
        if key in recordings:
            raise ConfigurationError(f"{place}: Die Frage ist mehrfach aufgezeichnet")
        recordings[key] = recording
    return recordings
