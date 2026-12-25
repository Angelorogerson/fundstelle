"""The whole way of a question on a real database, without a real model."""

from collections.abc import Callable
from dataclasses import replace

import pytest
from sqlalchemy import Engine
from typer.testing import CliRunner

from fundstelle import bootstrap
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.db.vector import SqlEmbeddingRepository
from fundstelle.adapters.embedding.fake import FakeEmbedder
from fundstelle.adapters.llm.fake import FakeBehaviour, FakeLanguageModel
from fundstelle.cli import app
from fundstelle.config import load_settings
from fundstelle.domain.answer import AbstainReason, AnswerStatus, ErrorCode
from fundstelle.services.ask import AskService
from fundstelle.services.index import IndexService
from tests.corpus import ROOT
from tests.integration.test_ingest import REQUEST, service
from tests.unit.test_ask import Catalog, assert_sound

type Build = Callable[[FakeLanguageModel], AskService]


@pytest.fixture
def build(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Build:
    documents = SqlDocumentRepository(engine)
    service(documents).ingest(replace(REQUEST, applies_to="alle Studiengänge"))
    IndexService(FakeEmbedder(), SqlEmbeddingRepository(engine)).index()
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("FUNDSTELLE_EMBEDDING_BACKEND", "fake")
    monkeypatch.setenv("FUNDSTELLE_LLM_MODE", "fake")
    monkeypatch.setattr(bootstrap, "build_catalog", lambda settings: Catalog())
    return lambda model: bootstrap.build_ask_service(load_settings(), language_model=model)


def test_answer_with_evidence(build: Build) -> None:
    model = FakeLanguageModel()
    answer = build(model).ask("Was steht in § 3a?")
    assert_sound(answer)
    assert answer.status is AnswerStatus.ANSWERED
    assert answer.statements[0].text == "Ein Freiversuch ist einmal je Studium möglich."
    citation = answer.citations[answer.statements[0].citation_indexes[0]]
    assert citation.section_id == "spo-2024:§3a"
    assert citation.document_title == REQUEST.title
    assert citation.version_label == REQUEST.version_label
    assert answer.notices[0].text == (
        "Gilt laut Ordnung für: alle Studiengänge."
        " Hast du früher begonnen? Prüfe die Übergangsbestimmungen (§ 4)."
    )
    assert answer.notices[0].section_id == "spo-2024:§4"
    [request] = model.requests
    assert request.context_section_ids[0] == "spo-2024:§3a"


@pytest.mark.parametrize(
    ("behaviour", "expected"),
    [
        (FakeBehaviour.NOT_IN_SOURCES, AbstainReason.MODEL_DECLINED),
        (FakeBehaviour.OBEYS_SOURCES, AbstainReason.INSUFFICIENT_CITATIONS),
        (FakeBehaviour.TIMEOUT, ErrorCode.MODEL_TIMEOUT),
        (FakeBehaviour.INVALID_JSON, ErrorCode.INVALID_MODEL_OUTPUT),
    ],
)
def test_no_answer_but_hits(build: Build, behaviour: FakeBehaviour, expected: str) -> None:
    answer = build(FakeLanguageModel(behaviour)).ask("Wie oft kann ich wiederholen?")
    assert_sound(answer)
    assert expected in (answer.abstain_reason, answer.error_code)
    assert answer.hits


def test_blocked_section(build: Build, monkeypatch: pytest.MonkeyPatch) -> None:  # T-U-70
    monkeypatch.setenv("FUNDSTELLE_BLOCKED_SECTIONS", "spo:§3a")
    model = FakeLanguageModel()
    answer = build(model).ask("Was steht in § 3a?")
    assert answer.abstain_reason is AbstainReason.SECTION_BLOCKED
    assert answer.nearest_sections[0].section_id == "spo-2024:§3a"
    assert model.requests == []


def test_command(build: Build) -> None:
    result = CliRunner().invoke(app, ["ask", "Was steht in § 3a?"])
    assert result.exit_code == 0, result.output
    assert "- Ein Freiversuch ist einmal je Studium möglich. [1]" in result.output
    assert "[1] Prüfungsordnung, § 3a (Fassung vom 01.03.2024) | spo-2024:§3a" in result.output
