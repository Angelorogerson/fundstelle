"""T-U-67: the shipped content fits the published regulation (AP-5.10)."""

import re
from datetime import date

import pytest

from fundstelle.bootstrap import build_catalog
from fundstelle.config import Settings
from fundstelle.domain.content import Term
from fundstelle.domain.content_check import check_content
from fundstelle.domain.questions import normalize_question
from fundstelle.eval.gold import load_gold
from tests.corpus import ROOT, rpo_sections

CATALOG = build_catalog(
    Settings(
        _env_file=None,
        topics_file=ROOT / "data" / "topics.yaml",
        terms_file=ROOT / "data" / "terms.yaml",
        contacts_file=ROOT / "data" / "contacts.yaml",
        examples_file=ROOT / "data" / "examples.yaml",
    )
)
EXAMPLES = [
    *(example for topic in CATALOG.topics() for example in topic.examples),
    *CATALOG.examples(),
]


def test_sections_exist() -> None:
    section_ids = {section.section_id for section in rpo_sections()}
    newest = max(contact.checked_at for contact in CATALOG.contacts())
    report = check_content(
        CATALOG.topics(), CATALOG.terms(), CATALOG.contacts(), section_ids, newest
    )
    assert report.errors == ()
    assert report.warnings == ()


def test_topics_are_those_of_the_gold_standard() -> None:
    assert [topic.key for topic in CATALOG.topics()] == [
        "failed_exam",
        "illness",
        "registration",
        "final_attempt",
        "recognition",
        "disadvantage",
        "thesis",
        "internship",
        "grading",
        "cheating",
        "appeal",
        "study_progress",
    ]
    assert all(topic.section_paths and topic.contact_keys for topic in CATALOG.topics())
    high_stakes = {topic.key for topic in CATALOG.topics() if topic.high_stakes}
    assert high_stakes == {"final_attempt", "cheating", "appeal"}


def test_examples_are_unique_and_not_gold_questions() -> None:
    examples = {normalize_question(example) for example in EXAMPLES}
    assert len(examples) == len(EXAMPLES)
    gold = load_gold(ROOT / "data" / "gold" / "gold.yaml")
    assert examples.isdisjoint(normalize_question(item.question) for item in gold.items)


def test_number_of_terms() -> None:
    assert 15 <= len(CATALOG.terms()) <= 25


@pytest.mark.parametrize("term", CATALOG.terms(), ids=lambda term: term.term)
def test_term_occurs_in_the_regulation(term: Term) -> None:
    pattern = re.compile(rf"\b(?:{'|'.join(map(re.escape, term.variants))})\b", re.IGNORECASE)
    found = {s.section_id for s in rpo_sections() if pattern.search(s.search_text)}
    assert found
    if term.source_section_id is not None:
        assert term.source_section_id in found
    else:
        assert term.source_url.startswith("https://www.gesetze-im-internet.de/")


def test_contacts_are_official_pages() -> None:
    contacts = CATALOG.contacts()
    assert all(contact.url.startswith("https://www.htwsaar.de/") for contact in contacts)
    assert all(contact.checked_at >= date(2026, 12, 25) for contact in contacts)
    used = {key for topic in CATALOG.topics() for key in topic.contact_keys}
    assert {contact.key for contact in contacts if not contact.default} == used
