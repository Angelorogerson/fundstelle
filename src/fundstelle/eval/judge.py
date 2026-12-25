"""A second model judges whether statements are covered by their evidence (EV-06)."""

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from fundstelle.domain.models import Section
from fundstelle.eval.kappa import Agreement, agreement_of, is_reliable
from fundstelle.eval.runner import Judgement, Run, RunError
from fundstelle.ports.llm import LanguageModel, LlmRequest

PROMPT_FILE = Path("prompts/judge_v1.txt")
SCHEMA: dict[str, object] = {
    "type": "object",
    "required": ["reason", "supported"],
    "properties": {
        "reason": {"type": "string", "maxLength": 300},
        "supported": {"type": "boolean"},
    },
}
_RETRY = "\n\nDeine letzte Antwort war kein gültiges JSON nach Schema."
_PLACEHOLDER = re.compile(r"\{\{(sources|statement)\}\}")
_BRACKETS = str.maketrans("<>", "‹›")

type FindSections = Callable[[Sequence[str]], Sequence[Section]]


@dataclass(frozen=True)
class Claim:
    """A statement with the sections it cites."""

    text: str
    section_ids: tuple[str, ...]


@dataclass(frozen=True)
class Verdict:
    supported: bool
    reason: str


class _Output(BaseModel):
    model_config = ConfigDict(strict=True)

    supported: bool
    reason: str = ""


class Judge:
    def __init__(self, model: LanguageModel, template: str, find_sections: FindSections) -> None:
        self._model = model
        self._template = template
        self._find_sections = find_sections
        self._verdicts: dict[Claim, Verdict] = {}
        self.model_name = ""

    def verdict(self, claim: Claim) -> Verdict:
        """Judge a claim once; repeated claims cost no further call."""
        if claim not in self._verdicts:
            self._verdicts[claim] = self._ask(claim)
        return self._verdicts[claim]

    def _ask(self, claim: Claim) -> Verdict:
        prompt = build_prompt(
            self._template, claim.text, evidence(claim.section_ids, self._find_sections)
        )
        for text in (prompt, prompt + _RETRY):
            result = self._model.generate(
                LlmRequest(
                    prompt=text,
                    schema=SCHEMA,
                    question=claim.text,
                    context_section_ids=claim.section_ids,
                )
            )
            self.model_name = result.model_name
            try:
                output = _Output.model_validate_json(result.text)
            except ValidationError:
                continue
            return Verdict(output.supported, output.reason)
        # Counts against the judge, so one that cannot follow the schema never gets reliable.
        return Verdict(supported=False, reason="Der Bewerter lieferte kein gültiges Urteil.")


def judge_run(
    judge: Judge, run: Run, rated: Sequence[tuple[Claim, bool]], now: datetime
) -> tuple[Judgement, Agreement]:
    """Compare the judge with human ratings; judge the run only if the judge is reliable."""
    agreement = agreement_of(
        [(supported, judge.verdict(claim).supported) for claim, supported in rated]
    )
    claims = claims_of(run) if is_reliable(agreement.kappa) else []
    supported = sum(judge.verdict(claim).supported for claim in claims)
    judgement = Judgement(
        judged_at=now,
        model=judge.model_name,
        prompt_version=PROMPT_FILE.stem,
        sample_size=agreement.size,
        agreement=agreement.observed,
        kappa=agreement.kappa,
        judged_statements=len(claims),
        supported_share=supported / len(claims) if claims else None,
    )
    return judgement, agreement


def load_template(path: Path = PROMPT_FILE) -> str:
    """Read the prompt without its first line, which holds version and date."""
    try:
        first, _, template = path.read_text(encoding="utf-8").partition("\n")
    except OSError as error:
        raise RunError(f"{path} ist nicht lesbar") from error
    if not first.startswith("# ") or set(_PLACEHOLDER.findall(template)) != {
        "sources",
        "statement",
    }:
        raise RunError(f"{path} ist keine gültige Vorlage für den Bewerter")
    return template


def build_prompt(template: str, statement: str, sections: Iterable[Section]) -> str:
    """Fill the template. Inserted text cannot open or close a block of the prompt."""
    values = {
        "statement": statement.translate(_BRACKETS),
        "sources": "\n".join(
            f'<quelle nr="{number}" stelle="{_attribute(section.heading_path)}">'
            f"{section.text.translate(_BRACKETS)}</quelle>"
            for number, section in enumerate(sections, 1)
        ),
    }
    return _PLACEHOLDER.sub(lambda match: values[match[1]], template)


def evidence(section_ids: Sequence[str], find_sections: FindSections) -> list[Section]:
    found = list(find_sections(section_ids))
    if missing := set(section_ids) - {section.section_id for section in found}:
        raise RunError(f"Abschnitte sind nicht gespeichert: {', '.join(sorted(missing))}")
    return found


def claims_of(run: Run) -> list[Claim]:
    """All statements of the first pass."""
    return [
        Claim(statement.text, tuple(statement.section_ids))
        for item in run.items
        for answer in item.answers[:1]
        for statement in answer.statements
    ]


def _attribute(text: str) -> str:
    return text.translate(_BRACKETS).replace('"', "'")
