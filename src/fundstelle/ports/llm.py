"""Language model."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LlmRequest:
    prompt: str
    schema: Mapping[str, object]
    """JSON schema of the expected output (FR-AN-03)."""
    question: str
    """Only for the lookup of recordings. Adapters never log or store it elsewhere."""
    context_section_ids: tuple[str, ...]
    """Sections of the context; position + 1 is the number the model may cite."""
    max_output_tokens: int = 512
    temperature: float = 0.0
    seed: int = 42


@dataclass(frozen=True)
class LlmResult:
    text: str
    """Raw output. The service parses and checks it; adapters do not."""
    model_name: str
    duration_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    is_recording: bool = False
    """The answer was recorded earlier, nobody computed it for this request."""


class LanguageModel(Protocol):
    def generate(self, request: LlmRequest) -> LlmResult:
        """One call without retries. Failures raise a `LanguageModelError` (domain.errors)."""
        ...
