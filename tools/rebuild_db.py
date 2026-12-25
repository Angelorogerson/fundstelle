"""Build the whole database from the repository (T-I-20, NFA-19).

    uv run python tools/rebuild_db.py

Runs the migrations, ingests every document of the corpus, computes all vectors and compares
the stored sections with the snapshot in the repository. The database is the one in
FUNDSTELLE_DATABASE_URL; its address is never printed.
"""

import hashlib
import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import Annotated

import typer
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, inspect, make_url, text
from sqlalchemy.exc import OperationalError, ProgrammingError, SQLAlchemyError

from fundstelle.bootstrap import build_index_service, build_ingest_service, build_repository
from fundstelle.config import Settings, load_settings
from fundstelle.console import expected_errors
from fundstelle.domain.errors import FundstelleError
from fundstelle.domain.ingest_report import format_report
from fundstelle.services.ingest import IngestRequest

ROOT = Path(__file__).parents[1]

# The same options as in .github/workflows/retrieval-gate.yml; a test compares them.
DOCUMENTS = (
    IngestRequest(
        path=ROOT / "data" / "corpus" / "rpo-2026.pdf",
        doc_key="rpo-2026",
        title="Rahmenprüfungsordnung der htw saar",
        short_title="RPO",
        version_label="Fassung vom 14.07.2026",
        valid_from=date(2026, 10, 1),
        applies_to="alle Bachelor- und Master-Studiengänge der htw saar",
        source_url=(
            "https://www.htwsaar.de/fileadmin/hochschule/organisation/verwaltung/Justiziariat"
            "/bekanntmachungen/RPO_20260714.pdf"
        ),
    ),
)

# Local variables hold the address of the database.
app = typer.Typer(add_completion=False, pretty_exceptions_show_locals=False)


class RebuildError(FundstelleError):
    """The database was not built, or its content is not the expected one."""


def connect(settings: Settings) -> Engine:
    try:
        url = make_url(settings.database_url.get_secret_value())
    except (SQLAlchemyError, ValueError):  # their messages may contain parts of the address
        raise RebuildError("FUNDSTELLE_DATABASE_URL ist keine gültige Adresse") from None
    if url.drivername != "postgresql+psycopg":
        raise RebuildError("FUNDSTELLE_DATABASE_URL muss mit postgresql+psycopg:// beginnen")
    return create_engine(url)


def content_of(engine: Engine) -> str | None:
    """Say what the database already holds, or None if it is empty."""
    tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    if not tables:
        return None
    if "documents" not in tables:
        return "Tabellen einer anderen Anwendung"
    with engine.connect() as connection:
        count = connection.scalar(text("SELECT count(*) FROM documents"))
    return f"{count} Dokumente" if count else None


def snapshot(doc_key: str) -> dict[str, str]:
    path = ROOT / "tests" / "fixtures" / f"{doc_key}.sections.json"
    result: dict[str, str] = json.loads(path.read_text(encoding="utf-8"))
    return result


def checksum(section_text: str) -> str:
    """The checksum used in the snapshots."""
    return hashlib.sha256(section_text.encode()).hexdigest()[:16]


def differences(stored: Mapping[str, str], expected: Mapping[str, str]) -> list[str]:
    groups = {
        "fehlt": expected.keys() - stored.keys(),
        "unerwartet": stored.keys() - expected.keys(),
        "anderer Text": {
            key for key in stored.keys() & expected.keys() if stored[key] != expected[key]
        },
    }
    return [f"{problem}: {key}" for problem, keys in groups.items() for key in sorted(keys)]


def rebuild(settings: Settings, *, force: bool) -> None:
    engine = connect(settings)
    if not force and (content := content_of(engine)) is not None:
        raise RebuildError(f"Die Datenbank ist nicht leer ({content}). Bewusst fortfahren: --force")

    command.upgrade(Config(ROOT / "alembic.ini"), "head")
    typer.echo("Migrationen ausgeführt")

    ingest = build_ingest_service(settings)
    for document in DOCUMENTS:
        outcome = ingest.ingest(document)
        if outcome.saved is None:
            raise RebuildError(format_report(outcome.info, outcome.report, "nicht gespeichert"))
        typer.echo(f"{document.doc_key}: {len(outcome.report.sections)} Abschnitte gespeichert")

    typer.echo(f"{build_index_service(settings).index(rebuild=force)} Vektoren berechnet")

    repository = build_repository(settings)
    for document in DOCUMENTS:
        sections = repository.sections_of(document.doc_key)
        stored = {section.section_id: checksum(section.text) for section in sections}
        if found := differences(stored, snapshot(document.doc_key)):
            raise RebuildError(
                f"{document.doc_key} weicht vom Stand im Repository ab. " + "; ".join(found)
            )
    typer.echo("Alle Abschnitte stimmen mit dem Stand im Repository überein")


@app.command()
def main(
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            help="Auch eine Datenbank mit Inhalt: Dokumente des Korpus werden aktualisiert und"
            " alle Vektoren neu berechnet. Andere Inhalte bleiben.",
        ),
    ] = False,
) -> None:
    """Leere Datenbank aus dem Repository aufbauen und prüfen."""
    started = perf_counter()
    with expected_errors():
        settings = load_settings()
        typer.echo(f"Umgebung: {settings.env.value}")
        try:
            rebuild(settings, force=force)
        except (OperationalError, ProgrammingError):
            raise  # expected_errors has a message for them
        except SQLAlchemyError as error:
            raise RebuildError(f"Datenbankfehler {type(error).__name__}") from None
    typer.echo(f"Fertig in {perf_counter() - started:.0f} s")


if __name__ == "__main__":
    app()
