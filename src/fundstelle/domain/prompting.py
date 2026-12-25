"""Build prompts (FR-AN-01).

Sources and question are data. Neither may leave its block and pose as an instruction or
as another source (FR-AN-02). What a model makes of them is checked in `validation`.
"""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from fundstelle.domain.answer import StatementKind

MAX_STATEMENTS = 5
MAX_STATEMENT_CHARS = 400

ANSWER_SCHEMA: Mapping[str, object] = {
    "type": "object",
    "required": ["status", "statements"],
    "properties": {
        "status": {"enum": ["answered", "not_in_sources"]},
        "statements": {
            "type": "array",
            "maxItems": MAX_STATEMENTS,
            "items": {
                "type": "object",
                "required": ["text", "citations"],
                "properties": {
                    "text": {"type": "string", "minLength": 1, "maxLength": MAX_STATEMENT_CHARS},
                    "kind": {"enum": [kind.value for kind in StatementKind]},
                    "citations": {"type": "array", "items": {"type": "integer"}},
                },
            },
        },
    },
}
"""Expected output of the model (FR-AN-03)."""

_RETRY_NOTE = "Deine letzte Antwort war kein gültiges JSON nach Schema."
_PLACEHOLDER = re.compile(r"\{\{(sources|question|schema)\}\}")
_BRACKETS = str.maketrans("<>", "‹›")


@dataclass(frozen=True)
class Source:
    number: int
    """The number the model cites."""
    place: str
    """Where the text stands, for example `RPO, § 23 Abs. 1`."""
    text: str


def build_prompt(template: str, question: str, sources: Sequence[Source]) -> str:
    """Fill the template of a prompt file. Its first line is a comment and is left out."""
    values = {
        "sources": "\n".join(_source_block(source) for source in sources),
        "question": _inert(question),
        "schema": json.dumps(ANSWER_SCHEMA, ensure_ascii=False),
    }
    body = template.partition("\n")[2]
    # One pass, so a placeholder inside a source or the question stays plain text.
    return _PLACEHOLDER.sub(lambda match: values[match[1]], body).strip()


def retry_prompt(prompt: str) -> str:
    """The same prompt for the second attempt after invalid output (FR-AN-04)."""
    return f"{prompt}\n\n{_RETRY_NOTE}"


def _source_block(source: Source) -> str:
    place = _inert(source.place).replace('"', "'")
    return f'<quelle nr="{source.number}" stelle="{place}">{_inert(source.text)}</quelle>'


def _inert(text: str) -> str:
    # All angle brackets, because a model also accepts variants such as `</ QUELLE >`.
    return text.translate(_BRACKETS)
