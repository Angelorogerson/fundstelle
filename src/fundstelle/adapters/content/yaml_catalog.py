"""Curated content from the YAML files in `data/` (07)."""

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from fundstelle.config import ConfigurationError
from fundstelle.domain.content import Contact, Term, Topic
from fundstelle.domain.content_check import contact_problems, term_problems, topic_problems

_PROBLEMS = {
    "extra_forbidden": "unbekanntes Feld",
    "missing": "fehlt",
    "string_too_short": "zu kurz",
    "string_too_long": "zu lang",
    "too_short": "zu wenige Einträge",
    "too_long": "zu viele Einträge",
}

Key = Annotated[str, Field(pattern=r"^[a-z]+(_[a-z]+)*$")]
Text = Annotated[str, Field(min_length=1)]
Question = Annotated[str, Field(min_length=8, max_length=500)]
Url = Annotated[str, Field(pattern=r"^https://[^\s@]+$")]
SectionPath = Annotated[str, Field(pattern=r"^[a-z]+:§\d+[a-z]?(\.\d+[a-z]?)?$")]
SectionId = Annotated[str, Field(pattern=r"^[a-z]+-\d{4}[a-z]?:\S+$")]


class _Model(BaseModel):
    # Unknown fields are errors, so a name or an e-mail address cannot slip in.
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Topic(_Model):
    key: Key
    title: Text
    description: Text
    high_stakes: bool
    section_paths: list[SectionPath]
    contacts: list[Key]
    examples: list[Question] = Field(min_length=3, max_length=5)


class _Topics(_Model):
    version: Literal[1]
    high_stakes_triggers: list[Text]
    topics: list[_Topic] = Field(min_length=1)


class _Contact(_Model):
    key: Key
    role: Text
    unit: Text
    url: Url
    checked_at: date
    default: bool = False


class _Contacts(_Model):
    version: Literal[1]
    contacts: list[_Contact] = Field(min_length=1)


class _SectionSource(_Model):
    kind: Literal["section"]
    section_id: SectionId


class _ExternalSource(_Model):
    kind: Literal["external"]
    label: Text
    url: Url


class _Term(_Model):
    term: Text
    variants: list[Text] = Field(min_length=1)
    explanation: Text
    source: Annotated[_SectionSource | _ExternalSource, Field(discriminator="kind")]


class _Terms(_Model):
    version: Literal[1]
    terms: list[_Term]


class _Examples(_Model):
    examples: list[Question] = Field(min_length=1)


class YamlCatalog:
    """Reads and checks all files at once; raises `ConfigurationError` if one is invalid."""

    def __init__(
        self, *, topics_file: Path, terms_file: Path, contacts_file: Path, examples_file: Path
    ) -> None:
        topics = _load(topics_file, _Topics)
        self._topics = tuple(_to_topic(topic) for topic in topics.topics)
        self._triggers = tuple(topics.high_stakes_triggers)
        self._terms = tuple(_to_term(term) for term in _load(terms_file, _Terms).terms)
        self._contacts = tuple(
            Contact(**contact.model_dump()) for contact in _load(contacts_file, _Contacts).contacts
        )
        self._examples = tuple(_load(examples_file, _Examples).examples)

        contact_keys = {contact.key for contact in self._contacts}
        _reject(topics_file, topic_problems(self._topics, self._triggers, contact_keys))
        _reject(terms_file, term_problems(self._terms))
        _reject(contacts_file, contact_problems(self._contacts))

    def topics(self) -> Sequence[Topic]:
        return self._topics

    def high_stakes_triggers(self) -> Sequence[str]:
        return self._triggers

    def terms(self) -> Sequence[Term]:
        return self._terms

    def contacts(self) -> Sequence[Contact]:
        return self._contacts

    def examples(self) -> Sequence[str]:
        return self._examples


def _to_topic(topic: _Topic) -> Topic:
    return Topic(
        key=topic.key,
        title=topic.title,
        description=topic.description,
        high_stakes=topic.high_stakes,
        section_paths=tuple(topic.section_paths),
        contact_keys=tuple(topic.contacts),
        examples=tuple(topic.examples),
    )


def _to_term(term: _Term) -> Term:
    source = term.source
    if isinstance(source, _SectionSource):
        return Term(
            term.term,
            tuple(term.variants),
            term.explanation,
            source_section_id=source.section_id,
        )
    return Term(
        term.term,
        tuple(term.variants),
        term.explanation,
        source_label=source.label,
        source_url=source.url,
    )


def _load[T: BaseModel](path: Path, model: type[T]) -> T:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise ConfigurationError(f"{path.as_posix()} ist nicht lesbar: {error}") from error
    try:
        return model.model_validate(data)
    except ValidationError as error:
        problems = [
            f"{_place(data, item['loc'])}: {_PROBLEMS.get(item['type'], 'ungültiger Wert')}"
            for item in error.errors(include_input=False, include_url=False)
        ]
        raise _invalid(path, problems) from None


def _place(data: Any, location: Sequence[int | str]) -> str:
    """Name an entry by its key or term, because positions are hard to find in a long file."""
    names = []
    for step in location:
        try:
            data = data[step]
        except (KeyError, IndexError, TypeError):
            data = None
        name = str(step)
        if isinstance(step, int):
            name = f"Eintrag {step + 1}"
            if isinstance(data, dict):
                name = str(data.get("key") or data.get("term") or name)
        names.append(name)
    return ".".join(names) or "Inhalt"


def _reject(path: Path, problems: Sequence[str]) -> None:
    if problems:
        raise _invalid(path, problems)


def _invalid(path: Path, problems: Sequence[str]) -> ConfigurationError:
    return ConfigurationError(f"{path.as_posix()} ist ungültig. " + "; ".join(problems))
