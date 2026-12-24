"""T-I-02 and T-I-03: ingest into a real database (US-08)."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError
from typer.testing import CliRunner

from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.adapters.pdf.pypdf_reader import PypdfReader
from fundstelle.cli import app
from fundstelle.domain.errors import InvalidDocumentError, UnknownDocumentError
from fundstelle.domain.models import PageText
from fundstelle.ports.repositories import SaveResult
from fundstelle.services.ingest import IngestRequest, IngestService
from tests.fixtures.make_pdf import SOURCE, TARGET, make_pdf

REQUEST = IngestRequest(
    path=TARGET,
    doc_key="spo-2024",
    title="Prüfungsordnung der Musterhochschule",
    short_title="Prüfungsordnung",
    version_label="Fassung vom 01.03.2024",
    valid_from=date(2024, 4, 1),
    transition_path="§4",
)
PATHS = ["praeambel", "§1", "§2.1", "§2.3", "§3.1", "§3.2~1", "§3.2~2", "§3a", "§4"]


@pytest.fixture
def repository(engine: Engine) -> SqlDocumentRepository:
    return SqlDocumentRepository(engine)


def service(repository: SqlDocumentRepository, max_chars: int = 250) -> IngestService:
    return IngestService(PypdfReader(), repository, max_chars)


def test_document_is_stored(repository: SqlDocumentRepository) -> None:  # T-I-02
    outcome = service(repository).ingest(REQUEST)
    assert outcome.saved is SaveResult.CREATED
    assert outcome.report.structure.omitted == ("§2.2",)
    assert len(outcome.report.structure.annexes) == 1
    [document] = repository.list_documents(include_inactive=False)
    assert document.info == outcome.info
    assert document.info.transition_section_id == "spo-2024:§4"
    sections = {section.path: section for section in repository.sections_of("spo-2024")}
    assert list(sections) == PATHS
    assert sections["§2.1"].text.startswith("Für jeden Studiengang wird ein Prüfungsausschuss")
    assert sections["§3.1"].refs == ("§2.1",)
    assert (sections["§3.1"].page_from, sections["§3.1"].page_to) == (2, 3)
    assert repository.get_sections(["spo-2024:§4", "none", "spo-2024:§1"]) == [
        sections["§4"],
        sections["§1"],
    ]


def test_same_file_again_changes_nothing(repository: SqlDocumentRepository) -> None:  # T-I-03
    service(repository).ingest(REQUEST)
    before = repository.sections_of("spo-2024")
    assert service(repository).ingest(REQUEST).saved is SaveResult.UNCHANGED
    assert repository.sections_of("spo-2024") == before


def test_new_settings_replace_sections(repository: SqlDocumentRepository) -> None:
    service(repository).ingest(REQUEST)
    assert service(repository, max_chars=1200).ingest(REQUEST).saved is SaveResult.UPDATED
    paths = [section.path for section in repository.sections_of("spo-2024")]
    assert "§3.2" in paths
    assert "§3.2~1" not in paths


def test_other_file_under_the_same_key_is_rejected(
    repository: SqlDocumentRepository, tmp_path: Path
) -> None:
    service(repository).ingest(REQUEST)
    changed = tmp_path / "changed.pdf"
    changed.write_bytes(make_pdf(SOURCE.read_text(encoding="utf-8").replace("zweimal", "einmal")))
    with pytest.raises(InvalidDocumentError, match="neue Kennung"):
        service(repository).ingest(replace(REQUEST, path=changed))
    assert "zweimal" in repository.get_sections(["spo-2024:§3.1"])[0].text


class BrokenReader(PypdfReader):
    def read_pages(self, path: Path) -> list[PageText]:
        text = "§ 1 Titel\nText.\n§ 1 Titel\nText."
        return [PageText(1, text)]


def test_report_with_errors_stores_nothing(repository: SqlDocumentRepository) -> None:  # T-I-03
    outcome = IngestService(BrokenReader(), repository, 1200).ingest(
        replace(REQUEST, transition_path=None)
    )
    assert not outcome.report.ok
    assert outcome.saved is None
    assert repository.list_documents(include_inactive=True) == []


def test_failure_while_storing_leaves_nothing_behind(repository: SqlDocumentRepository) -> None:
    outcome = service(repository).ingest(replace(REQUEST, dry_run=True))
    assert outcome.saved is None
    sections: Sequence = [outcome.report.sections[0]] * 2
    with pytest.raises(IntegrityError):
        repository.save(outcome.info, sections, activate=True)
    assert repository.list_documents(include_inactive=True) == []


def test_only_one_version_is_active(repository: SqlDocumentRepository) -> None:
    def active() -> list[str]:
        return [d.info.doc_key for d in repository.list_documents(include_inactive=False)]

    service(repository).ingest(REQUEST)
    service(repository).ingest(replace(REQUEST, doc_key="spo-2025", activate=False))
    assert active() == ["spo-2024"]
    repository.activate("spo-2025")
    assert active() == ["spo-2025"]
    with pytest.raises(UnknownDocumentError):
        repository.activate("spo-1999")
    assert active() == ["spo-2025"]


def test_commands(repository: SqlDocumentRepository) -> None:
    runner = CliRunner()
    options = ["--doc-key", "spo-2024", "--title", "T", "--short-title", "PO"]
    options += ["--version-label", "V", "--valid-from", "2024-04-01"]
    result = runner.invoke(app, ["ingest", str(TARGET), *options])
    assert result.exit_code == 0, result.output
    assert "Paragrafen 5" in result.output
    assert "Ergebnis: OK, gespeichert" in result.output
    assert "spo-2024 | PO" in runner.invoke(app, ["documents"]).output
    shown = runner.invoke(app, ["sections", "spo-2024", "--path", "§2"]).output
    assert [line.split(" | ")[0] for line in shown.splitlines()] == [
        "spo-2024:§2.1",
        "spo-2024:§2.3",
    ]
    assert runner.invoke(app, ["documents", "activate", "spo-1999"]).exit_code == 1
