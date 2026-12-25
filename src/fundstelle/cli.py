"""Command line interface for the operator."""

from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Annotated

import typer
from alembic import command
from alembic.config import Config

from fundstelle import __version__
from fundstelle.bootstrap import (
    build_catalog,
    build_index_service,
    build_ingest_service,
    build_repository,
    build_search_service,
)
from fundstelle.config import Settings, load_settings
from fundstelle.console import expected_errors
from fundstelle.domain.content_check import check_content
from fundstelle.domain.errors import UnknownDocumentError
from fundstelle.domain.ingest_report import format_report
from fundstelle.domain.models import Retriever
from fundstelle.eval.commands import evaluation, gold, require_index
from fundstelle.ports.repositories import SaveResult
from fundstelle.services.ingest import IngestRequest

app = typer.Typer(help="Fundstelle: Antworten mit Beleg oder gar nicht.", no_args_is_help=True)
db = typer.Typer(help="Datenbank verwalten.", no_args_is_help=True)
documents = typer.Typer(help="Dokumente auflisten und aktivieren.")
app.add_typer(db, name="db")
app.add_typer(documents, name="documents")
app.add_typer(gold, name="gold")
app.add_typer(evaluation, name="eval")

_RESULTS = {
    SaveResult.CREATED: "OK, gespeichert",
    SaveResult.UPDATED: "OK, aktualisiert",
    SaveResult.UNCHANGED: "OK, unverändert",
}


def _show_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_show_version, is_eager=True, help="Version.")
    ] = False,
) -> None:
    """Shared options."""


@db.command()
def upgrade() -> None:
    """Migrationen ausführen (im Hauptordner des Projekts)."""
    with expected_errors():
        load_settings()
        command.upgrade(Config("alembic.ini"), "head")


@app.command()
def ingest(
    pdf: Annotated[Path, typer.Argument(exists=True, dir_okay=False, help="PDF der Ordnung.")],
    doc_key: Annotated[str, typer.Option(help="Kennung mit Jahr, z. B. rpo-2026.")],
    title: Annotated[str, typer.Option(help="Voller Titel laut Dokument.")],
    short_title: Annotated[str, typer.Option(help="Kurztitel für Fundstellen.")],
    version_label: Annotated[str, typer.Option(help='z. B. "Fassung vom 14.07.2026".')],
    valid_from: Annotated[datetime, typer.Option(formats=["%Y-%m-%d"], help="Gültig ab.")],
    source_url: Annotated[str | None, typer.Option(help="Quelle im Netz.")] = None,
    applies_to: Annotated[str | None, typer.Option(help="Für wen die Ordnung gilt.")] = None,
    transition_path: Annotated[
        str | None, typer.Option(help="Pfad der Übergangsbestimmung, z. B. §33.")
    ] = None,
    no_activate: Annotated[bool, typer.Option("--no-activate", help="Nicht aktivieren.")] = False,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Nur prüfen.")] = False,
) -> None:
    """Dokument einlesen, prüfen und speichern."""
    request = IngestRequest(
        path=pdf,
        doc_key=doc_key,
        title=title,
        short_title=short_title,
        version_label=version_label,
        valid_from=valid_from.date(),
        source_url=source_url,
        applies_to=applies_to,
        transition_path=transition_path,
        activate=not no_activate,
        dry_run=dry_run,
    )
    with expected_errors():
        outcome = build_ingest_service(load_settings()).ingest(request)
    if outcome.saved is not None:
        result = _RESULTS[outcome.saved]
    elif outcome.report.ok:
        result = "OK, nicht gespeichert (--dry-run)"
    else:
        result = "FEHLER, nichts gespeichert"
    typer.echo(format_report(outcome.info, outcome.report, result))
    if not outcome.report.ok:
        raise typer.Exit(1)


@app.command()
def sections(
    doc_key: str,
    path: Annotated[str | None, typer.Option(help="Nur dieser Paragraf, z. B. §15.")] = None,
    full: Annotated[bool, typer.Option("--full", help="Ganzen Text zeigen.")] = False,
) -> None:
    """Abschnitte eines Dokuments ansehen."""
    with expected_errors():
        found = build_repository(load_settings()).sections_of(doc_key)
    for section in found:
        if (
            path is not None
            and section.path != path
            and not section.path.startswith((f"{path}.", f"{path}~"))
        ):
            continue
        text = section.text if full else section.text.replace("\n", " ")[:60]
        typer.echo(f"{section.section_id} | {section.label} | {section.char_count} | {text}")


@app.command()
def index(
    rebuild: Annotated[
        bool, typer.Option("--rebuild", help="Alle Vektoren des Modells neu berechnen.")
    ] = False,
) -> None:
    """Fehlende Vektoren für die Vektorsuche berechnen."""
    with expected_errors():
        settings = load_settings()
        started = perf_counter()
        count = build_index_service(settings).index(rebuild=rebuild)
    typer.echo(f"{count} Abschnitte berechnet in {perf_counter() - started:.1f} s")


@app.command()
def search(
    question: str,
    retriever: Annotated[Retriever, typer.Option(help="Suchverfahren.")] = Retriever.HYBRID,
    limit: Annotated[int, typer.Option(min=1, help="Anzahl Treffer.")] = 10,
) -> None:
    """Passende Abschnitte zu einer Frage suchen."""
    with expected_errors():
        settings = load_settings()
        if retriever is not Retriever.LEXICAL:
            require_index(settings)
        hits = build_search_service(settings).search(question, retriever)[:limit]
        found = build_repository(settings).get_sections([hit.section_id for hit in hits])
    if not hits:
        typer.echo("Keine Treffer")
    for hit, section in zip(hits, found, strict=True):
        ranks = f"Text {hit.lexical_rank or '-'} | Vektor {hit.vector_rank or '-'}"
        named = " | genannt" if hit.direct else ""
        typer.echo(f"{hit.rank:2} | {section.section_id} | {section.heading_path} | {ranks}{named}")


@documents.callback(invoke_without_command=True)
def list_documents(
    context: typer.Context,
    show_all: Annotated[bool, typer.Option("--all", help="Auch inaktive Fassungen.")] = False,
) -> None:
    """Dokumente auflisten."""
    if context.invoked_subcommand is not None:
        return
    with expected_errors():
        found = build_repository(load_settings()).list_documents(include_inactive=show_all)
    for document in found:
        state = "aktiv" if document.is_active else "inaktiv"
        info = document.info
        typer.echo(
            f"{info.doc_key} | {info.short_title} | {info.version_label}"
            f" | {document.section_count} Abschnitte | {state}"
        )


@documents.command()
def activate(doc_key: str) -> None:
    """Fassung aktivieren; die bisherige Fassung derselben Art wird inaktiv."""
    with expected_errors():
        build_repository(load_settings()).activate(doc_key)
    typer.echo(f"{doc_key} ist aktiv")


content = typer.Typer(help="Kuratierte Inhalte verwalten.", no_args_is_help=True)
app.add_typer(content, name="content")


@content.command("check")
def content_check(
    offline: Annotated[
        bool, typer.Option("--offline", help="Ohne Vergleich mit den gespeicherten Dokumenten.")
    ] = False,
) -> None:
    """Lebenslagen, Begriffe, Anlaufstellen und Beispielfragen prüfen."""
    with expected_errors():
        settings = load_settings()
        catalog = build_catalog(settings)
        section_ids = None if offline else _active_section_ids(settings)
    topics, terms, contacts = catalog.topics(), catalog.terms(), catalog.contacts()
    report = check_content(topics, terms, contacts, section_ids, datetime.now(UTC).date())
    for error in report.errors:
        typer.echo(f"Fehler: {error}")
    for warning in report.warnings:
        typer.echo(f"Warnung: {warning}")
    if offline:
        typer.echo("Abschnitte nicht geprüft (--offline)")
    typer.echo(
        f"{len(topics)} Lebenslagen, {len(terms)} Begriffe, {len(contacts)} Anlaufstellen,"
        f" {len(report.errors)} Fehler, {len(report.warnings)} Warnungen"
    )
    if report.errors:
        raise typer.Exit(1)


def _active_section_ids(settings: Settings) -> set[str]:
    repository = build_repository(settings)
    active = repository.list_documents(include_inactive=False)
    if not active:
        raise UnknownDocumentError(
            "Kein aktives Dokument gespeichert. Bitte erst einlesen oder --offline angeben"
        )
    return {
        section.section_id
        for document in active
        for section in repository.sections_of(document.info.doc_key)
    }
