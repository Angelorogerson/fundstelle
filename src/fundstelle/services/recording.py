"""Record model answers for replay (FR-AN-07).

A recording holds the question, the context and the answer of the model, never headers,
keys or metadata of a provider.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fundstelle.domain.answer import Answer, AnswerStatus, ErrorCode
from fundstelle.domain.errors import FundstelleError
from fundstelle.domain.questions import normalize_question
from fundstelle.ports.clock import Clock
from fundstelle.ports.llm import LanguageModel, LlmRequest, LlmResult


class RecordingError(FundstelleError):
    """The file cannot be extended, or it holds something else than recordings."""


class CapturingLanguageModel:
    """Passes every call on and keeps the last successful one."""

    def __init__(self, model: LanguageModel) -> None:
        self._model = model
        self.last: tuple[LlmRequest, LlmResult] | None = None

    def generate(self, request: LlmRequest) -> LlmResult:
        result = self._model.generate(request)
        self.last = (request, result)
        return result


@dataclass(frozen=True)
class RecordingOutcome:
    """Neither recorded nor an error: the system abstained without asking the model."""

    recorded: bool
    error_code: ErrorCode | None = None


class RecordingService:
    """Adds to the file and replaces older recordings of the same question.

    `ask` has to use the given capturing model.
    """

    def __init__(
        self,
        ask: Callable[[str], Answer],
        model: CapturingLanguageModel,
        clock: Clock,
        out: Path,
    ) -> None:
        self._ask = ask
        self._model = model
        self._clock = clock
        self._out = out
        self._lines = _read(out)

    def record(self, question: str) -> RecordingOutcome:
        self._model.last = None
        answer = self._ask(question)
        if answer.status is AnswerStatus.ERROR:
            return RecordingOutcome(False, answer.error_code)
        if self._model.last is None:
            return RecordingOutcome(False)
        request, result = self._model.last
        try:
            response = json.loads(result.text)
        except ValueError:
            return RecordingOutcome(False, ErrorCode.INVALID_MODEL_OUTPUT)
        key = normalize_question(question)
        self._lines[key] = json.dumps(
            {
                "question": question,
                "question_normalized": key,
                "context_section_ids": request.context_section_ids,
                "response": response,
                "model": result.model_name,
                "prompt_version": answer.prompt_version,
                "recorded_at": f"{self._clock.now():%Y-%m-%dT%H:%M:%SZ}",
            },
            ensure_ascii=False,
        )
        self._write()
        return RecordingOutcome(True)

    def _write(self) -> None:
        """After every question, because a local model needs a long time for a whole file."""
        content = "".join(f"{line}\n" for line in self._lines.values())
        try:
            self._out.parent.mkdir(parents=True, exist_ok=True)
            self._out.write_text(content, encoding="utf-8", newline="\n")
        except OSError:
            raise RecordingError(f"{self._out.as_posix()} ist nicht beschreibbar") from None


def _read(path: Path) -> dict[str, str]:
    """Existing lines by normalised question."""
    if not path.exists():
        return {}
    try:
        lines = [line for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]
        return {json.loads(line)["question_normalized"]: line for line in lines}
    except (OSError, ValueError, KeyError, TypeError):
        raise RecordingError(f"{path.as_posix()} enthält keine lesbaren Aufzeichnungen") from None
