"""T-U-67: loading and checking the curated content (FR-HI-03, FR-HI-05, FR-HI-06)."""

from collections.abc import Callable
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

from fundstelle import cli
from fundstelle.adapters.content.yaml_catalog import YamlCatalog
from fundstelle.config import ConfigurationError
from fundstelle.domain.content import Contact, Term, Topic
from fundstelle.domain.content_check import ContentReport, check_content

TODAY = date(2027, 1, 15)
SECTION_IDS = ("rpo-2026:§2.1", "rpo-2026:§23.1~1", "rpo-2026:§23.1~2", "spo-2026:§9")

Files = dict[str, Any]


def valid_files() -> Files:
    return {
        "topics": {
            "version": 1,
            "high_stakes_triggers": ["letzter versuch"],
            "topics": [
                {
                    "key": "failed_exam",
                    "title": "Prüfung nicht bestanden",
                    "description": "Wiederholung, Fristen",
                    "high_stakes": True,
                    "section_paths": ["rpo:§23"],
                    "contacts": ["exam_office"],
                    "examples": ["Frage Nummer eins?", "Frage Nummer zwei?", "Frage Nummer drei?"],
                }
            ],
        },
        "terms": {
            "version": 1,
            "terms": [
                {
                    "term": "Fehlversuch",
                    "variants": ["Fehlversuch", "Fehlversuche"],
                    "explanation": "Ein Versuch, der nicht bestanden ist.",
                    "source": {"kind": "section", "section_id": "rpo-2026:§23.1~1"},
                },
                {
                    "term": "unverzüglich",
                    "variants": ["unverzüglich"],
                    "explanation": "Ohne schuldhaftes Zögern.",
                    "source": {
                        "kind": "external",
                        "label": "§ 121 Abs. 1 BGB",
                        "url": "https://www.gesetze-im-internet.de/bgb/__121.html",
                    },
                },
            ],
        },
        "contacts": {
            "version": 1,
            "contacts": [
                {
                    "key": "exam_office",
                    "role": "Prüfungsamt",
                    "unit": "Hochschule",
                    "url": "https://www.example.org/pruefungsamt",
                    "checked_at": date(2027, 1, 10),
                    "default": True,
                }
            ],
        },
        "examples": {"examples": ["Was steht in § 15?"]},
    }


def catalog_of(folder: Path, files: Files) -> YamlCatalog:
    for name, data in files.items():
        text = yaml.safe_dump(data, allow_unicode=True)
        (folder / f"{name}.yaml").write_text(text, encoding="utf-8")
    return YamlCatalog(
        topics_file=folder / "topics.yaml",
        terms_file=folder / "terms.yaml",
        contacts_file=folder / "contacts.yaml",
        examples_file=folder / "examples.yaml",
    )


def test_files_become_domain_types(tmp_path: Path) -> None:
    catalog = catalog_of(tmp_path, valid_files())
    assert catalog.topics() == (
        Topic(
            key="failed_exam",
            title="Prüfung nicht bestanden",
            description="Wiederholung, Fristen",
            high_stakes=True,
            section_paths=("rpo:§23",),
            contact_keys=("exam_office",),
            examples=("Frage Nummer eins?", "Frage Nummer zwei?", "Frage Nummer drei?"),
        ),
    )
    assert catalog.high_stakes_triggers() == ("letzter versuch",)
    section, external = catalog.terms()
    assert (section.source_section_id, section.source_url) == ("rpo-2026:§23.1~1", None)
    assert (external.source_section_id, external.source_label) == (None, "§ 121 Abs. 1 BGB")
    assert catalog.contacts()[0].default
    assert catalog.contacts()[0].checked_at == date(2027, 1, 10)
    assert catalog.examples() == ("Was steht in § 15?",)


def first_topic(files: Files) -> Files:
    return files["topics"]["topics"][0]


def first_term(files: Files) -> Files:
    return files["terms"]["terms"][0]


def first_contact(files: Files) -> Files:
    return files["contacts"]["contacts"][0]


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            lambda f: first_contact(f).update(name="Erika Muster"),
            "contacts.yaml ist ungültig. contacts.exam_office.name: unbekanntes Feld",
        ),
        (
            lambda f: first_contact(f).update(email="amt@example.org"),
            "contacts.exam_office.email: unbekanntes Feld",
        ),
        (
            lambda f: first_contact(f).update(unit="Hochschule, amt@example.org"),
            "exam_office: E-Mail-Adressen und Telefonnummern sind nicht erlaubt",
        ),
        (
            lambda f: first_contact(f).update(role="Prüfungsamt, 0681 123"),
            "exam_office: E-Mail-Adressen und Telefonnummern sind nicht erlaubt",
        ),
        (
            lambda f: first_contact(f).update(url="mailto:amt@example.org"),
            "contacts.exam_office.url: ungültiger Wert",
        ),
        (
            lambda f: first_contact(f).update(checked_at="gestern"),
            "contacts.exam_office.checked_at: ungültiger Wert",
        ),
        (
            lambda f: first_contact(f).update(default=False),
            "0 allgemeine Anlaufstellen (default: true), nötig ist genau eine",
        ),
        (
            lambda f: f["contacts"]["contacts"].append(first_contact(f)),
            "exam_office: Schlüssel mehrfach vergeben; 2 allgemeine Anlaufstellen",
        ),
        (
            lambda f: first_topic(f).update(contacts=["dean"]),
            "topics.yaml ist ungültig. failed_exam: unbekannte Anlaufstelle dean",
        ),
        (
            lambda f: f["topics"]["topics"].append(first_topic(f)),
            "failed_exam: Schlüssel mehrfach vergeben",
        ),
        (
            lambda f: first_topic(f).update(examples=["Nur eine Frage?"]),
            "topics.failed_exam.examples: zu wenige Einträge",
        ),
        (
            lambda f: first_topic(f).update(section_paths=["rpo-2026:§23"]),
            "topics.failed_exam.section_paths.Eintrag 1: ungültiger Wert",
        ),
        (
            lambda f: f["topics"].update(high_stakes_triggers=["Letzter Versuch!"]),
            "Auslösewort 'Letzter Versuch!' muss klein",
        ),
        (
            lambda f: first_term(f).pop("source"),
            "terms.yaml ist ungültig. terms.Fehlversuch.source: fehlt",
        ),
        (
            lambda f: first_term(f).update(source={"kind": "external", "label": "§ 1 BGB"}),
            "terms.Fehlversuch.source.external.url: fehlt",
        ),
        (
            lambda f: first_term(f).update(explanation="x" * 201),
            "Fehlversuch: Erklärung hat 201 Zeichen, erlaubt sind 200",
        ),
        (
            lambda f: first_term(f).update(variants=["Unverzüglich"]),
            "unverzüglich: Schreibweise mehrfach vergeben",
        ),
        (
            lambda f: f["terms"]["terms"].append(first_term(f) | {"variants": ["Versuch"]}),
            "Fehlversuch: Begriff mehrfach vergeben",
        ),
        (
            lambda f: f["examples"].update(examples=["Kurz?"]),
            "examples.yaml ist ungültig. examples.Eintrag 1: zu kurz",
        ),
        (lambda f: f.update(examples=None), "examples.yaml ist ungültig. Inhalt: ungültiger Wert"),
    ],
)
def test_invalid_content_is_rejected(
    tmp_path: Path, change: Callable[[Files], None], expected: str
) -> None:
    files = valid_files()
    change(files)
    with pytest.raises(ConfigurationError) as caught:
        catalog_of(tmp_path, files)
    assert expected in str(caught.value)


def test_longest_explanation_is_accepted(tmp_path: Path) -> None:
    files = valid_files()
    first_term(files).update(explanation="x" * 200)
    assert len(catalog_of(tmp_path, files).terms()[0].explanation) == 200


def test_unreadable_file_is_named(tmp_path: Path) -> None:
    catalog_of(tmp_path, valid_files())
    broken = tmp_path / "terms.yaml"
    broken.write_text("terms: [", encoding="utf-8")
    with pytest.raises(ConfigurationError, match=r"terms\.yaml ist nicht lesbar"):
        YamlCatalog(
            topics_file=tmp_path / "topics.yaml",
            terms_file=broken,
            contacts_file=tmp_path / "contacts.yaml",
            examples_file=tmp_path / "examples.yaml",
        )


def checked(
    *paths: str,
    source: str | None = None,
    checked_at: date = TODAY,
    section_ids: tuple[str, ...] | None = SECTION_IDS,
) -> ContentReport:
    return check_content(
        [Topic("failed_exam", "Prüfung nicht bestanden", section_paths=paths)],
        [Term("Fehlversuch", ("Fehlversuch",), "…", source_section_id=source)],
        [Contact("exam_office", "Prüfungsamt", "Hochschule", "https://…", checked_at)],
        section_ids,
        TODAY,
    )


@pytest.mark.parametrize("path", ["rpo:§23", "rpo:§23.1", "rpo:§2", "spo:§9"])
def test_path_covers_its_parts(path: str) -> None:
    assert checked(path).errors == ()


@pytest.mark.parametrize("path", ["rpo:§3", "rpo:§9", "rpo:§23.2", "rpo:§2.10", "rp:§23"])
def test_unknown_path_is_an_error(path: str) -> None:
    assert checked(path).errors == (f"failed_exam: Abschnittspfad {path} gibt es nicht",)


def test_source_must_be_a_stored_section() -> None:
    assert checked(source="rpo-2026:§2.1").errors == ()
    assert checked(source="rpo-2026:§23.1").errors == (
        "Fehlversuch: Abschnitt rpo-2026:§23.1 gibt es nicht",
    )


def test_sections_can_be_skipped() -> None:
    assert checked("rpo:§99", source="rpo-2026:§99", section_ids=None).errors == ()


@pytest.mark.parametrize(
    ("checked_at", "warnings"),
    [
        (date(2026, 7, 19), 0),
        (date(2026, 7, 18), 1),
        (TODAY, 0),
        (date(2028, 1, 15), 1),
    ],
)
def test_age_of_contacts(checked_at: date, warnings: int) -> None:
    report = checked(checked_at=checked_at)
    assert report.errors == ()
    assert len(report.warnings) == warnings


class StoredDocuments:
    """Stands in for the database."""

    def __init__(self, *section_ids: str) -> None:
        self.section_ids = section_ids

    def list_documents(self, *, include_inactive: bool) -> list[Any]:
        assert not include_inactive
        info = SimpleNamespace(doc_key="rpo-2026")
        return [SimpleNamespace(info=info)] if self.section_ids else []

    def sections_of(self, doc_key: str) -> list[Any]:
        return [SimpleNamespace(section_id=section_id) for section_id in self.section_ids]


@pytest.fixture
def content_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    catalog_of(tmp_path, valid_files())
    for name in ("topics", "terms", "contacts", "examples"):
        monkeypatch.setenv(f"FUNDSTELLE_{name.upper()}_FILE", str(tmp_path / f"{name}.yaml"))
    return tmp_path


def run_check(*options: str) -> tuple[int, str]:
    result = CliRunner().invoke(cli.app, ["content", "check", *options])
    return result.exit_code, result.output


def test_command_compares_with_stored_sections(
    content_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "build_repository", lambda _: StoredDocuments(*SECTION_IDS))
    exit_code, output = run_check()
    assert exit_code == 0
    assert "1 Lebenslagen, 2 Begriffe, 1 Anlaufstellen, 0 Fehler" in output

    monkeypatch.setattr(cli, "build_repository", lambda _: StoredDocuments("rpo-2026:§1"))
    exit_code, output = run_check()
    assert exit_code == 1
    assert "Fehler: failed_exam: Abschnittspfad rpo:§23 gibt es nicht" in output
    assert "Fehler: Fehlversuch: Abschnitt rpo-2026:§23.1~1 gibt es nicht" in output


def test_command_needs_a_document_or_offline(
    content_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "build_repository", lambda _: StoredDocuments())
    exit_code, output = run_check()
    assert exit_code == 1
    assert "Kein aktives Dokument gespeichert" in output
    exit_code, output = run_check("--offline")
    assert exit_code == 0
    assert "Abschnitte nicht geprüft (--offline)" in output


def test_command_reports_invalid_files(content_files: Path) -> None:
    files = valid_files()
    first_contact(files).update(phone="0681 1234")
    text = yaml.safe_dump(files["contacts"], allow_unicode=True)
    (content_files / "contacts.yaml").write_text(text, encoding="utf-8")
    exit_code, output = run_check("--offline")
    assert exit_code == 1
    assert "contacts.exam_office.phone: unbekanntes Feld" in output
