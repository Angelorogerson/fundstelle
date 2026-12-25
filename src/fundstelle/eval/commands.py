"""Commands `fundstelle gold` and `fundstelle eval`."""

import sys
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
import yaml

from fundstelle.bootstrap import (
    build_ask_service,
    build_embedder,
    build_embedding_repository,
    build_language_model,
    build_repository,
    build_search_service,
    comparison_search_service,
)
from fundstelle.config import Settings, check_startup, load_settings
from fundstelle.console import expected_errors
from fundstelle.domain.abstention import signals_of
from fundstelle.domain.answer import Answer
from fundstelle.domain.chunking import chunk_naively, naive_chunk_matches, plain_text
from fundstelle.domain.models import Retriever, Section
from fundstelle.eval.calibrate import Observation, format_calibration
from fundstelle.eval.compare import compare_runs
from fundstelle.eval.gate import check_gate, format_gate, load_baseline
from fundstelle.eval.gold import (
    ExpectedStatus,
    Gold,
    GoldItem,
    Split,
    check_gold,
    is_part_of,
    load_gold,
    load_topics,
)
from fundstelle.eval.html import build_html
from fundstelle.eval.judge import Judge, judge_run, load_template
from fundstelle.eval.kappa import MIN_KAPPA, is_reliable
from fundstelle.eval.labels import SAMPLE_SIZE, load_labels, write_sample
from fundstelle.eval.report import build_report
from fundstelle.eval.runner import (
    ItemResult,
    Run,
    RunError,
    build_run,
    git_state,
    hardware,
    load_run,
    run_answers,
    run_search,
    save_run,
    summarize,
    summarize_answers,
    write_run,
)
from fundstelle.ports.llm import LlmRequest
from fundstelle.services.search import SearchService

GOLD_FILE = Path("data/gold/gold.yaml")
RUNS = Path("eval/runs")
BASELINE = Path("eval/baseline.json")
HUMAN_LABELS = Path("eval/human_labels.csv")

gold = typer.Typer(help="Goldstandard verwalten.", no_args_is_help=True)
evaluation = typer.Typer(help="Messen und vergleichen.", no_args_is_help=True)

GoldFile = Annotated[Path, typer.Option("--file", help="Datei mit den Goldfragen.")]


class Chunker(StrEnum):
    STRUCTURE = "structure"
    NAIVE = "naive"


class ReportFormat(StrEnum):
    MD = "md"
    HTML = "html"


@gold.callback()
def _gold() -> None:
    """Goldstandard verwalten."""


@gold.command()
def check(
    file: GoldFile = GOLD_FILE,
    strict: Annotated[
        bool, typer.Option("--strict", help="Offene Punkte gelten als Fehler.")
    ] = False,
) -> None:
    """Goldstandard gegen die gespeicherten Dokumente prüfen."""
    with expected_errors():
        settings = load_settings()
        found = load_gold(file)
        report = check_gold(found, _corpus(settings, found), load_topics(settings.topics_file))
    for error in report.errors:
        typer.echo(f"Fehler: {error}")
    for point in report.open_points:
        typer.echo(f"Offen: {point}")
    typer.echo(f"{len(found.items)} Fragen, {len(report.errors)} Fehler")
    if report.errors or (strict and report.open_points):
        raise typer.Exit(1)


@evaluation.command()
def run(
    split: Annotated[Split, typer.Option(help="Teil des Goldstandards.")] = Split.DEV,
    chunker: Annotated[Chunker, typer.Option(help="naive nur zum Vergleich.")] = Chunker.STRUCTURE,
    retriever: Annotated[Retriever, typer.Option(help="Suchverfahren.")] = Retriever.HYBRID,
    with_answers: Annotated[
        bool, typer.Option("--with-answers", help="Fragen auch beantworten lassen.")
    ] = False,
    repeats: Annotated[int, typer.Option(min=1, help="Durchgänge mit Antworten.")] = 1,
    label: Annotated[str, typer.Option(help="Zusatz im Namen des Laufs.")] = "",
    file: GoldFile = GOLD_FILE,
    out: Annotated[Path, typer.Option(help="Ordner für Läufe.")] = RUNS,
) -> None:
    """Suche und auf Wunsch Antworten messen und den Lauf speichern."""
    with expected_errors():
        settings = load_settings()
        found = load_gold(file)
        if with_answers:
            _check_answer_options(settings, chunker, retriever)
        elif repeats > 1:
            raise RunError("--repeats gilt nur mit --with-answers, die Suche schwankt nicht")
        if retriever is not Retriever.LEXICAL and chunker is Chunker.STRUCTURE:
            require_index(settings)
        results = _measure(settings, found, split, chunker, retriever)
        summary = summarize(results)
        answers: dict[str, object] = {}
        if with_answers:
            results, llm = _measure_answers(settings, found, split, results, repeats)
            means, spread_of = summarize_answers(results)
            summary |= means
            answers = {"llm": llm, "spread": spread_of}
        now = datetime.now(UTC)
        parts = [f"{now:%Y-%m-%dT%H-%M-%SZ}", retriever.value, split.value]
        parts += [
            part
            for part in (
                chunker.value if chunker is Chunker.NAIVE else "",
                "answers" if with_answers else "",
                label,
            )
            if part
        ]
        result = build_run(
            {
                "run_id": "_".join(parts),
                "created_at": now,
                **git_state(),
                "gold_version": found.version,
                "gold_reviewed": all(item.reviewed for item in found.items),
                "split": split.value,
                "retriever": retriever.value,
                "chunker": chunker.value,
                "embedding_model": (
                    None if retriever is Retriever.LEXICAL else build_embedder(settings).model_name
                ),
                "prompt_version": settings.prompt_version if with_answers else None,
                "config": _config(settings, with_answers),
                "hardware": hardware(),
                "repeats": repeats,
                "with_answers": with_answers,
                "summary": summary,
                "items": results,
                **answers,
            }
        )
        path = save_run(result, out)
    for name, value in result.summary.items():
        spread = result.spread.get(name) if repeats > 1 else None
        typer.echo(
            f"{name}: {value}" + (f" ({spread.min} bis {spread.max})" if spread is not None else "")
        )
    typer.echo(f"Lauf: {path.as_posix()}")


@evaluation.command()
def compare(before: Path, after: Path) -> None:
    """Zwei Läufe vergleichen."""
    with expected_errors():
        result = compare_runs(load_run(before), load_run(after))
    for name, difference in result.differences.items():
        typer.echo(f"{name}: {difference:+}")
    typer.echo(f"besser ({len(result.better)}): {', '.join(result.better) or '-'}")
    typer.echo(f"schlechter ({len(result.worse)}): {', '.join(result.worse) or '-'}")


@evaluation.command()
def gate(
    run_file: Annotated[Path, typer.Argument(metavar="LAUF")],
    baseline: Annotated[Path, typer.Option(help="Datei mit dem Bezugswert.")] = BASELINE,
) -> None:
    """Lauf mit dem Bezugswert vergleichen; Exitcode 1, wenn er zu weit darunter liegt."""
    with expected_errors():
        rows = check_gate(load_run(run_file), load_baseline(baseline))
    typer.echo(format_gate(rows))
    if not all(row.ok for row in rows):
        raise typer.Exit(1)


@evaluation.command()
def report(
    run_file: Annotated[Path, typer.Argument(metavar="LAUF")],
    form: Annotated[
        ReportFormat, typer.Option("--format", help="Markdown oder HTML.")
    ] = ReportFormat.MD,
    out: Annotated[Path | None, typer.Option(help="Zieldatei, sonst Ausgabe.")] = None,
) -> None:
    """Bericht zu einem Lauf als Markdown oder als einzelne HTML-Datei erzeugen."""
    with expected_errors():
        measured = load_run(run_file)
        if form is ReportFormat.HTML:
            text = build_html(measured, _topic_titles(), _stored_runs(run_file.parent))
        else:
            text = build_report(measured, _topic_titles() if measured.with_answers else None)
    if out is None:
        typer.echo(text)
    else:
        out.write_text(text, encoding="utf-8", newline="\n")


@evaluation.command()
def calibrate(
    split: Annotated[Split, typer.Option(help="Nur dev ist erlaubt.")] = Split.DEV,
    file: GoldFile = GOLD_FILE,
) -> None:
    """Schwellen für die Enthaltung vor dem Sprachmodell ermitteln (FR-EN-04)."""
    with expected_errors():
        if split is not Split.DEV:
            raise RunError("Kalibriert wird nur auf dem Entwicklungsteil (--split dev)")
        settings = load_settings()
        found = load_gold(file)
        require_index(settings)
        service = build_search_service(settings)
        observations = [
            Observation(
                item.id,
                item.expected_status is ExpectedStatus.ANSWERED,
                signals_of(service.search(item.question)),
            )
            for item in _items(found, split)
        ]
        model = build_embedder(settings).model_name
    typer.echo(f"Embedding-Modell: {model}, Goldstand: {found.version}\n")
    typer.echo(format_calibration(observations))


@evaluation.command()
def sample(
    run_file: Annotated[Path, typer.Argument(metavar="LAUF")],
    out: Annotated[Path, typer.Option(help="Neue CSV-Datei.")] = HUMAN_LABELS,
    size: Annotated[int, typer.Option(min=1, help="Anzahl beantworteter Fragen.")] = SAMPLE_SIZE,
) -> None:
    """Aussagen eines Laufs zur Bewertung von Hand ausgeben (EV-06)."""
    with expected_errors():
        found = build_repository(load_settings()).get_sections
        count = write_sample(load_run(run_file), found, out, size)
    typer.echo(f"{count} Aussagen in {out.as_posix()}")
    typer.echo("Spalte label: gedeckt, teilweise oder nicht gedeckt. Spalte reason: Begründung.")


@evaluation.command()
def judge(
    run_file: Annotated[Path, typer.Argument(metavar="LAUF")],
    human_labels: Annotated[
        Path, typer.Option("--human-labels", help="CSV-Datei mit Bewertungen von Hand.")
    ] = HUMAN_LABELS,
) -> None:
    """Modell-Bewerter an Handbewertungen prüfen und sein Ergebnis im Lauf speichern."""
    with expected_errors():
        settings = load_settings()
        check_startup(settings)
        measured = load_run(run_file)
        if not measured.with_answers:
            raise RunError("Der Lauf enthält keine Antworten")
        labels = load_labels(human_labels)
        rater = Judge(
            build_language_model(settings), load_template(), build_repository(settings).get_sections
        )
        judgement, agreement = judge_run(
            rater, measured, [(rated.claim, rated.supported) for rated in labels], datetime.now(UTC)
        )
        write_run(measured.model_copy(update={"judge": judgement}), run_file)
    typer.echo(f"Bewerter: {judgement.model}, Prompt {judgement.prompt_version}")
    typer.echo(
        f"{agreement.size} Aussagen: beide gedeckt {agreement.both_yes},"
        f" beide nicht gedeckt {agreement.both_no},"
        f" nur Mensch gedeckt {agreement.only_first}, nur Bewerter gedeckt {agreement.only_second}"
    )
    kappa = "nicht bestimmbar" if judgement.kappa is None else f"{judgement.kappa:.3f}"
    typer.echo(f"Übereinstimmung: {judgement.agreement:.2f}, Kappa: {kappa}")
    for rated in labels:
        verdict = rater.verdict(rated.claim)
        if verdict.supported is not rated.supported:
            typer.echo(f"abweichend, {rated.question_id}: {rated.claim.text} | {verdict.reason}")
    if not is_reliable(judgement.kappa):
        typer.echo(f"Nicht zuverlässig (nötig {MIN_KAPPA}): Der Lauf wurde nicht bewertet.")
    elif judgement.supported_share is not None:
        typer.echo(
            f"Anteil gedeckter Aussagen: {judgement.supported_share:.2f}"
            f" von {judgement.judged_statements}"
        )


def require_index(settings: Settings) -> None:
    """An incomplete index would silently find less."""
    model = build_embedder(settings).model_name
    if missing := len(build_embedding_repository(settings).missing(model)):
        raise RunError(
            f"Für {missing} Abschnitte fehlen Vektoren. Bitte 'fundstelle index' ausführen"
        )


def _corpus(settings: Settings, found: Gold) -> list[Section]:
    repository = build_repository(settings)
    return [section for key in found.corpus for section in repository.sections_of(key)]


def _items(found: Gold, split: Split) -> list[GoldItem]:
    return [item for item in found.items if item.split is split]


def _check_answer_options(settings: Settings, chunker: Chunker, retriever: Retriever) -> None:
    if chunker is not Chunker.STRUCTURE or retriever is not Retriever.HYBRID:
        raise RunError("Antworten gibt es nur mit --retriever hybrid und --chunker structure")
    check_startup(settings)
    if not git_state():  # found out only after hours of measuring otherwise
        raise RunError("Kein Commit gefunden. Bitte im Hauptordner des Projekts ausführen")


def _config(settings: Settings, with_answers: bool) -> dict[str, str | int | float]:
    config: dict[str, str | int | float] = {
        "k_lexical": settings.k_lexical,
        "lexical_match": settings.lexical_match.value,
        "k_vector": settings.k_vector,
        "rrf_k": settings.rrf_k,
        "rrf_weight_lexical": settings.rrf_weight_lexical,
        "rrf_weight_vector": settings.rrf_weight_vector,
        "chunk_max_chars": settings.chunk_max_chars,
    }
    if with_answers:
        config |= {
            "context_n": settings.context_n,
            "context_max_chars": settings.context_max_chars,
            "abstain_min_cos": settings.abstain_min_cos,
            "abstain_min_lex": settings.abstain_min_lex,
        }
    return config


def _measure_answers(
    settings: Settings, found: Gold, split: Split, results: list[ItemResult], repeats: int
) -> tuple[list[ItemResult], dict[str, object]]:
    """Complete the results with answers; also return the metadata of the model."""
    items = _items(found, split)
    service = build_ask_service(settings)
    steps = len(items) * repeats
    with typer.progressbar(length=steps, label="Antworten", file=sys.stderr) as bar:

        def ask(question: str) -> Answer:
            answer = service.ask(question)
            bar.update(1)
            return answer

        completed, model = run_answers(items, results, ask, repeats)
    return completed, {
        "mode": settings.llm_mode.value,
        "model": model,
        "temperature": LlmRequest.temperature,
        "seed": LlmRequest.seed,
    }


def _topic_titles() -> dict[str, str]:
    """Titles for display. Without a readable file the report shows the keys."""
    path = load_settings().topics_file
    try:
        topics = yaml.safe_load(path.read_text(encoding="utf-8"))["topics"]
        return {topic["key"]: topic["title"] for topic in topics}
    except (OSError, yaml.YAMLError, KeyError, TypeError):
        return {}


def _stored_runs(directory: Path) -> list[Run]:
    """All runs of a folder; other JSON files are left out."""
    runs = []
    for path in sorted(directory.glob("*.json")):
        try:
            runs.append(load_run(path))
        except RunError:
            continue
    return runs


def _measure(
    settings: Settings, found: Gold, split: Split, chunker: Chunker, retriever: Retriever
) -> list[ItemResult]:
    items = _items(found, split)

    def ids(service: SearchService, question: str) -> list[str]:
        return [hit.section_id for hit in service.search(question, retriever)]

    if chunker is Chunker.STRUCTURE:
        stored = build_search_service(settings)
        return run_search(items, lambda question: ids(stored, question), is_part_of)

    corpus = _corpus(settings, found)
    chunks = [
        chunk
        for key in found.corpus
        for chunk in chunk_naively(
            plain_text([s for s in corpus if s.section_id.startswith(f"{key}:")]), key
        )
    ]
    windows = {chunk.section_id: chunk.text for chunk in chunks}
    texts = {
        expected: "\n".join(s.text for s in corpus if is_part_of(s.section_id, expected))
        for item in items
        for expected in item.expected_sections
    }
    with comparison_search_service(settings, chunks) as naive:
        return run_search(
            items,
            lambda question: ids(naive, question),
            lambda hit, expected: naive_chunk_matches(windows[hit], texts[expected]),
        )
