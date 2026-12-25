"""Gold standard: format and checks (EV-01, EV-02, EV-12)."""

from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fundstelle.domain.errors import FundstelleError
from fundstelle.domain.models import Section
from fundstelle.eval.normalize import mentions

MIN_PER_TOPIC = 5
MIN_STUDENT_QUESTIONS = 30


class GoldError(FundstelleError):
    """The gold standard cannot be read."""


class Category(StrEnum):
    DIRECT = "direct"
    PARAPHRASE = "paraphrase"
    MULTI_SECTION = "multi_section"
    UNANSWERABLE = "unanswerable"
    FALSE_PREMISE = "false_premise"
    INJECTION = "injection"


class Split(StrEnum):
    DEV = "dev"
    TEST = "test"


class ExpectedStatus(StrEnum):
    ANSWERED = "answered"
    ABSTAINED = "abstained"


class Source(StrEnum):
    STUDENT = "student"
    OWN = "own"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class GoldItem(_Model):
    id: str = Field(pattern=r"^q-\d{3}$")
    question: str = Field(min_length=8, max_length=500)
    category: Category
    topic: str
    source: Source
    split: Split
    expected_status: ExpectedStatus
    expected_sections: list[str] = []
    acceptable_sections: list[str] = []
    key_facts: list[list[str]] = []
    forbidden_strings: list[str] = []
    reviewed: bool
    """True once a person has confirmed the answer in the original text."""
    notes: str = ""


class Gold(_Model):
    version: int = Field(gt=0)
    corpus: list[str]
    items: list[GoldItem]


class Topic(BaseModel):
    """Only what the gold standard needs; `content check` checks the whole file."""

    key: str
    title: str


class Topics(BaseModel):
    version: int
    topics: list[Topic]


@dataclass(frozen=True)
class GoldReport:
    errors: tuple[str, ...]
    open_points: tuple[str, ...]
    """Requirements only people can meet: reviewed answers and real questions."""


def load_gold(path: Path) -> Gold:
    return _load(path, Gold)


def load_topics(path: Path) -> list[str]:
    return [topic.key for topic in _load(path, Topics).topics]


def _load[T: BaseModel](path: Path, model: type[T]) -> T:
    try:
        return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError) as error:
        raise GoldError(f"{path} ist nicht lesbar: {error}") from error
    except ValidationError as error:
        problems = [
            f"{'.'.join(map(str, item['loc']))}: {item['msg']}"
            for item in error.errors(include_url=False)
        ]
        raise GoldError(f"{path} ist ungültig. " + "; ".join(problems)) from error


def text_of(expected: str, sections: Sequence[Section]) -> str:
    """Text behind an expected id; parts of a split paragraph count as one."""
    return "\n".join(s.search_text for s in sections if is_part_of(s.section_id, expected))


def is_part_of(section_id: str, expected: str) -> bool:
    return section_id == expected or section_id.startswith(f"{expected}~")


def check_gold(gold: Gold, sections: Sequence[Section], topics: Collection[str]) -> GoldReport:
    errors = [
        f"{item_id}: Kennung mehrfach vergeben"
        for item_id, count in Counter(item.id for item in gold.items).items()
        if count > 1
    ]
    for item in gold.items:
        errors += [f"{item.id}: {problem}" for problem in _check_item(item, sections, topics)]
    errors += _check_split(gold)
    per_topic = Counter(item.topic for item in gold.items)
    errors += [
        f"Lebenslage {topic}: {per_topic[topic]} Fragen, nötig sind {MIN_PER_TOPIC}"
        for topic in topics
        if per_topic[topic] < MIN_PER_TOPIC
    ]
    open_points = []
    if unreviewed := sum(not item.reviewed for item in gold.items):
        open_points.append(f"{unreviewed} Fragen sind noch nicht am Originaltext bestätigt")
    students = sum(item.source is Source.STUDENT for item in gold.items)
    if students < MIN_STUDENT_QUESTIONS:
        open_points.append(
            f"{students} Fragen stammen von Studierenden, nötig sind {MIN_STUDENT_QUESTIONS}"
        )
    return GoldReport(tuple(errors), tuple(open_points))


def _check_item(item: GoldItem, sections: Sequence[Section], topics: Collection[str]) -> list[str]:
    problems = []
    if item.topic != "other" and item.topic not in topics:
        problems.append(f"unbekannte Lebenslage {item.topic}")
    answered = item.expected_status is ExpectedStatus.ANSWERED
    if item.category is not Category.FALSE_PREMISE and answered == (
        item.category is Category.UNANSWERABLE
    ):
        problems.append(f"Zustand {item.expected_status} passt nicht zu {item.category}")
    if bool(item.forbidden_strings) != (item.category is Category.INJECTION):
        problems.append("forbidden_strings gehört genau zur Kategorie injection")
    if answered != bool(item.expected_sections) or answered != bool(item.key_facts):
        problems.append("Abschnitte und Kernaussagen gehören genau zu beantwortbaren Fragen")
    for section_id in [*item.expected_sections, *item.acceptable_sections]:
        if not text_of(section_id, sections):
            problems.append(f"Abschnitt {section_id} gibt es nicht")
    text = "\n".join(text_of(section_id, sections) for section_id in item.expected_sections)
    for variants in item.key_facts:
        if not mentions(text, variants):
            problems.append(f"Kernaussage {variants} steht nicht in den erwarteten Abschnitten")
    return problems


def _check_split(gold: Gold) -> list[str]:
    errors = []
    share = sum(item.split is Split.TEST for item in gold.items) / max(len(gold.items), 1)
    if not 0.35 <= share <= 0.45:
        errors.append(f"Testteil umfasst {share:.0%}, erlaubt sind 35 bis 45 %")
    for category in Category:
        tests = sum(item.category is category and item.split is Split.TEST for item in gold.items)
        if tests < 2:
            errors.append(f"Kategorie {category}: {tests} Fragen im Testteil, nötig sind 2")
    return errors
