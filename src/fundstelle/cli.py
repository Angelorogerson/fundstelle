"""Command line interface for the operator."""

import json
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Annotated

import typer
import yaml
from alembic import command
from alembic.config import Config
from pydantic import BaseModel, ValidationError

from fundstelle import __version__
from fundstelle.bootstrap import (
    build_ask_service,
    build_catalog,
    build_index_service,
    build_ingest_service,
    build_recording_service,
    build_reports,
    build_repository,
    build_search_service,
    build_weekly_service,
    delete_expired,
    refresh_role,
    rehearse_alarm,
    set_up_role,
)
from fundstelle.config import Environment, Settings, check_startup, load_settings
from fundstelle.console import expected_errors
from fundstelle.domain.answer import (
    AbstainReason,
    Answer,
    AnswerStatus,
    Citation,
    ErrorCode,
    NoticeType,
    StatementKind,
)
from fundstelle.domain.content_check import check_content
from fundstelle.domain.errors import FundstelleError, UnknownDocumentError
from fundstelle.domain.ingest_report import format_report
from fundstelle.domain.models import Retriever
from fundstelle.domain.questions import normalize_question
from fundstelle.domain.reports import AnswerReport, ReportReason
from fundstelle.domain.weekly import format_weekly
from fundstelle.eval.commands import GOLD_FILE, evaluation, gold, require_index
from fundstelle.eval.gold import Split, load_gold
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
        settings = load_settings()
        command.upgrade(Config("alembic.ini"), "head")
        refreshed = refresh_role(settings)
    typer.echo(
        "Rechte der Rolle fundstelle_app gesetzt"
        if refreshed
        else "Hinweis: Die Rolle fundstelle_app fehlt. Anlegen: 'fundstelle db app-role'"
    )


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


@app.command()
def ask(
    question: str,
    topic: Annotated[
        str | None, typer.Option(help="Schlüssel der Lebenslage, z. B. failed_exam.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Antwort als JSON ausgeben.")] = False,
) -> None:
    """Frage beantworten: mit Beleg oder gar nicht."""
    with expected_errors():
        settings = load_settings()
        check_startup(settings)
        require_index(settings)
        answer = build_ask_service(settings).ask(question, topic=topic)
    if as_json:
        typer.echo(json.dumps(asdict(answer), default=str, ensure_ascii=False, indent=2))
    else:
        typer.echo(_format_answer(answer))
    if answer.status is AnswerStatus.ERROR:
        raise typer.Exit(1)


_KINDS = {
    StatementKind.ANSWER: "",
    StatementKind.CONDITION: "Bedingung: ",
    StatementKind.DEADLINE: "Frist: ",
    StatementKind.RESPONSIBLE: "Zuständig: ",
    StatementKind.CONSEQUENCE: "Folge: ",
}
_ABSTAINED = {
    AbstainReason.NO_RELEVANT_SECTION: (
        "Zu dieser Frage habe ich in den Dokumenten keine passende Regel gefunden."
        " Das heißt nicht, dass es keine Regel gibt."
    ),
    AbstainReason.MODEL_DECLINED: ("Die gefundenen Stellen beantworten die Frage nicht eindeutig."),
    AbstainReason.INSUFFICIENT_CITATIONS: (
        "Ich konnte keine Antwort bilden, die sich vollständig belegen lässt."
    ),
    AbstainReason.SECTION_BLOCKED: (
        "Zu diesem Paragrafen wird gerade eine Antwort überprüft. Bitte lies den Originaltext."
    ),
}
_ERRORS = {
    ErrorCode.MODEL_UNAVAILABLE: "Das Sprachmodell ist nicht erreichbar.",
    ErrorCode.MODEL_TIMEOUT: "Das Sprachmodell hat nicht rechtzeitig geantwortet.",
    ErrorCode.INVALID_MODEL_OUTPUT: "Das Sprachmodell hat zweimal ungültig geantwortet.",
    ErrorCode.QUOTA_EXHAUSTED: "Das Tageskontingent des Sprachmodells ist aufgebraucht.",
    ErrorCode.NO_RECORDING: "Zu dieser Frage gibt es keine Aufzeichnung.",
}


def _format_answer(answer: Answer) -> str:
    lines = [n.text for n in answer.notices if n.type is NoticeType.HIGH_STAKES]
    if answer.abstain_reason:
        lines += [_ABSTAINED[answer.abstain_reason]]
    if answer.error_code:
        lines += [_ERRORS[answer.error_code]]
    for statement in answer.statements:
        numbers = "".join(f"[{index + 1}]" for index in statement.citation_indexes)
        lines.append(f"- {_KINDS[statement.kind]}{statement.text} {numbers}")
    if answer.removed_statements:
        lines.append(f"Ohne gültigen Beleg entfernte Aussagen: {answer.removed_statements}")
    if answer.citations:
        lines += ["", "Fundstellen:"]
        lines += [f"[{n}] {_format_citation(c)}" for n, c in enumerate(answer.citations, 1)]
        lines += [n.text for n in answer.notices if n.type is NoticeType.APPLIES_TO]
    if answer.nearest_sections:
        lines += ["", "Am nächsten kommen diese Stellen (keine Antwort, nur zum Nachlesen):"]
        lines += [f"- {_format_citation(citation)}" for citation in answer.nearest_sections]
    if answer.error_code and answer.hits:
        lines += ["", "Diese Stellen passen am besten:"]
        lines += [
            f"- {hit.document_short_title}, {hit.label} | {hit.hit.section_id}"
            for hit in answer.hits
        ]
    if answer.terms:
        lines += ["", "Begriffe (redaktionell erklärt):"]
        lines += [f"- {t.term}: {t.explanation} ({t.source_label})" for t in answer.terms]
    if answer.contacts:
        lines += ["", "Wer hilft weiter? (nicht aus der Ordnung)"]
        lines += [
            f"- {c.role}, {c.unit}, {c.url}, gepflegt am {c.checked_at:%d.%m.%Y}"
            for c in answer.contacts
        ]
    timings = answer.timings
    facts = [f"Suche {timings.retrieval} ms"]
    if timings.llm is not None:
        facts.append(f"Sprachmodell {timings.llm} ms")
    facts.append(f"Gesamt {timings.total} ms")
    if answer.model:
        facts.append(f"Modell {answer.model}")
    if answer.prompt_version:
        facts.append(f"Prompt {answer.prompt_version}")
    lines += [
        "",
        " | ".join(facts),
        "Keine verbindliche Auskunft. Maßgeblich ist der Originaltext.",
    ]
    return "\n".join(lines)


def _format_citation(citation: Citation) -> str:
    place = f"{citation.document_short_title}, {citation.label} ({citation.version_label})"
    return f"{place} | {citation.section_id}"


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Adresse; im Container 0.0.0.0.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=1, max=65535, help="Port.")] = 8000,
) -> None:
    """API und Oberfläche starten."""
    # Imported here, because the other commands do not need a server.
    import uvicorn

    with expected_errors():
        public = load_settings().env in {Environment.STAGING, Environment.PRODUCTION}
        uvicorn.run(
            "fundstelle.bootstrap:build_app",
            factory=True,
            host=host,
            port=port,
            # The application writes its own lines; those of uvicorn show address and question.
            log_config=None,
            access_log=False,
            # Behind the proxy the original scheme counts, otherwise nobody may set it.
            proxy_headers=public,
            forwarded_allow_ips="*" if public else None,
        )


log = typer.Typer(help="Protokoll der Anfragen verwalten.", no_args_is_help=True)
app.add_typer(log, name="log")


@log.command()
def prune(
    days: Annotated[
        int | None,
        typer.Option(min=1, help="Alter in Tagen; ohne Angabe die eingestellte Löschfrist."),
    ] = None,
) -> None:
    """Alte Einträge des Protokolls und alte erledigte Meldungen löschen."""
    with expected_errors():
        deleted = delete_expired(load_settings(), days)
    typer.echo(
        f"Gelöscht: {deleted['query_log']} Einträge des Protokolls,"
        f" {deleted['answer_reports']} erledigte Meldungen"
    )


@app.command()
def record(
    questions: Annotated[
        Path,
        typer.Option(
            exists=True,
            dir_okay=False,
            help="YAML mit Beispielfragen, Lebenslagen oder Goldfragen (nur Entwicklungsteil).",
        ),
    ],
    out: Annotated[
        Path,
        typer.Option(dir_okay=False, help="JSONL-Datei; neue Aufnahmen ersetzen dort alte."),
    ],
) -> None:
    """Antworten des Sprachmodells für die Wiedergabe aufzeichnen."""
    recorded = valid = 0
    with expected_errors():
        settings = load_settings()
        chosen, withheld = _questions_to_record(questions)
        for question in withheld:
            typer.echo(f"Übersprungen, gehört zum Testteil: {question}")
        service = build_recording_service(settings, out)
        require_index(settings)
        for number, question in enumerate(chosen, start=1):
            typer.echo(f"{number}/{len(chosen)} | {question} | ", nl=False)
            outcome = service.record(question)
            recorded += outcome.recorded
            valid += outcome.error_code is None
            if outcome.recorded:
                typer.echo("aufgezeichnet")
            else:
                typer.echo(outcome.error_code or "Enthaltung ohne Modellaufruf")
    invalid = len(chosen) - valid
    typer.echo(f"{len(chosen)} Fragen | {valid} gültige Antworten | {invalid} ungültige Antworten")
    typer.echo(f"{recorded} aufgezeichnet in {out.as_posix()}")
    if invalid:
        raise typer.Exit(1)


class _Examples(BaseModel):
    examples: list[str] = []


class _QuestionFile(_Examples):
    """Example questions (`examples.yaml`) or life situations with examples (`topics.yaml`)."""

    topics: list[_Examples] = []


def _questions_to_record(path: Path) -> tuple[list[str], list[str]]:
    """Questions of the file without repetitions, and those withheld.

    A recorded question can be looked up in the demo, so the test split stays out (AP-7.6).
    """
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(content, dict) and "items" in content:
            found = [item.question for item in load_gold(path).items if item.split is Split.DEV]
        else:
            file = _QuestionFile.model_validate(content)
            found = file.examples + [text for topic in file.topics for text in topic.examples]
    except (OSError, UnicodeDecodeError, yaml.YAMLError, ValidationError):
        raise FundstelleError(f"{path.as_posix()} ist keine lesbare Liste von Fragen") from None
    if not found:
        raise FundstelleError(f"{path.as_posix()} enthält keine Fragen")
    test_split = {
        normalize_question(item.question)
        for item in load_gold(GOLD_FILE).items
        if item.split is Split.TEST
    }
    unique = {normalize_question(question): question for question in found}
    return (
        [question for key, question in unique.items() if key not in test_split],
        [question for key, question in unique.items() if key in test_split],
    )


reports = typer.Typer(help="Meldungen zu Antworten ansehen und abschließen.", no_args_is_help=True)
app.add_typer(reports, name="reports")

_REASONS = {
    ReportReason.WRONG: "falsch",
    ReportReason.OUTDATED: "veraltet",
    ReportReason.UNCLEAR: "unklar",
    ReportReason.OTHER: "sonstiges",
}
_STATUS = {
    AnswerStatus.ANSWERED: "Antwort",
    AnswerStatus.ABSTAINED: "Enthaltung",
    AnswerStatus.ERROR: "Fehler",
}


@reports.command("list")
def list_reports(
    show_all: Annotated[bool, typer.Option("--all", help="Auch erledigte Meldungen.")] = False,
) -> None:
    """Offene Meldungen anzeigen. Sie enthalten nie die Frage."""
    with expected_errors():
        found = build_reports(load_settings()).list_reports(include_closed=show_all)
    if not found:
        typer.echo("Keine Meldungen" if show_all else "Keine offenen Meldungen")
    for report in found:
        typer.echo(_format_report(report))


@reports.command("close")
def close_report(
    number: Annotated[int, typer.Argument(min=1, help="Nummer aus 'reports list'.")],
) -> None:
    """Meldung als erledigt kennzeichnen."""
    with expected_errors():
        if not build_reports(load_settings()).close(number):
            raise FundstelleError(f"Eine Meldung mit der Nummer {number} gibt es nicht")
    typer.echo(f"Meldung {number} ist erledigt")


def _format_report(report: AnswerReport) -> str:
    parts = [
        str(report.id),
        _utc(report.created_at),
        _REASONS[report.reason],
        _STATUS[report.answer_status],
        ", ".join(report.section_ids) or "keine Abschnitte",
        report.model or "kein Modell",
        report.prompt_version or "kein Prompt",
        f"Anfrage {report.request_id}",
        "offen" if report.resolved_at is None else f"erledigt am {_utc(report.resolved_at)}",
    ]
    return " | ".join(parts)


def _utc(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%d.%m.%Y %H:%M} UTC"


@db.command("app-role")
def app_role() -> None:
    """Eingeschränkte Rolle des Dienstes einrichten (mit der Eigentümerrolle verbunden).

    Das Passwort steht in FUNDSTELLE_APP_ROLE_PASSWORD. Der Befehl lässt sich wiederholen,
    zum Beispiel für ein neues Passwort.
    """
    with expected_errors():
        count = set_up_role(load_settings())
    typer.echo(f"Rolle fundstelle_app eingerichtet, Rechte für {count} Tabellen gesetzt")


stats = typer.Typer(help="Betrieb auswerten, ohne Fragen zu zeigen.", no_args_is_help=True)
app.add_typer(stats, name="stats")


@stats.command()
def weekly(
    weeks: Annotated[int, typer.Option(min=1, help="Zahl der Wochen bis gestern.")] = 1,
    as_json: Annotated[bool, typer.Option("--json", help="Übersicht als JSON ausgeben.")] = False,
) -> None:
    """Wochenübersicht: Fragen, Enthaltungen, Fehler, Zeiten und Tageslimit."""
    with expected_errors():
        settings = load_settings()
        overview = build_weekly_service(settings).overview(weeks)
    if as_json:
        typer.echo(json.dumps(asdict(overview), default=str, ensure_ascii=False, indent=2))
    else:
        typer.echo(format_weekly(overview))
    if len(overview.days) >= settings.query_log_retention_days:
        typer.echo(
            f"Achtung: Das Protokoll reicht nur {settings.query_log_retention_days} Tage zurück,"
            " ältere Tage sind unvollständig",
            err=True,
        )


@app.command("test-alarm")
def send_rehearsal() -> None:
    """Einen Testfehler an Sentry schicken."""
    with expected_errors():
        rehearse_alarm(load_settings())
    typer.echo(
        "Testfehler abgeschickt. Erscheint in Sentry kein RehearsalError, stimmt die Adresse nicht."
    )
