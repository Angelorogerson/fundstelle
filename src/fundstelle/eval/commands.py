"""Commands `fundstelle gold` and `fundstelle eval`."""

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from fundstelle.bootstrap import (
    build_repository,
    build_search_service,
    comparison_search_service,
)
from fundstelle.config import Settings, load_settings
from fundstelle.console import expected_errors
from fundstelle.domain.chunking import chunk_naively, naive_chunk_matches, plain_text
from fundstelle.domain.models import Section
from fundstelle.eval.compare import compare_runs
from fundstelle.eval.gold import (
    Gold,
    Split,
    check_gold,
    is_part_of,
    load_gold,
    load_topics,
)
from fundstelle.eval.report import build_report
from fundstelle.eval.runner import (
    ItemResult,
    build_run,
    git_state,
    hardware,
    load_run,
    run_search,
    save_run,
    summarize,
)
from fundstelle.services.search import SearchService

GOLD_FILE = Path("data/gold/gold.yaml")
RUNS = Path("eval/runs")

gold = typer.Typer(help="Goldstandard verwalten.", no_args_is_help=True)
evaluation = typer.Typer(help="Messen und vergleichen.", no_args_is_help=True)

GoldFile = Annotated[Path, typer.Option("--file", help="Datei mit den Goldfragen.")]


class Chunker(StrEnum):
    STRUCTURE = "structure"
    NAIVE = "naive"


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
    label: Annotated[str, typer.Option(help="Zusatz im Namen des Laufs.")] = "",
    file: GoldFile = GOLD_FILE,
    out: Annotated[Path, typer.Option(help="Ordner für Läufe.")] = RUNS,
) -> None:
    """Suche messen und den Lauf speichern."""
    with expected_errors():
        settings = load_settings()
        found = load_gold(file)
        results = _measure(settings, found, split, chunker)
        now = datetime.now(UTC)
        parts = [f"{now:%Y-%m-%dT%H-%M-%SZ}", "lexical", split.value]
        parts += [
            part for part in (chunker.value if chunker is Chunker.NAIVE else "", label) if part
        ]
        result = build_run(
            {
                "run_id": "_".join(parts),
                "created_at": now,
                **git_state(),
                "gold_version": found.version,
                "gold_reviewed": all(item.reviewed for item in found.items),
                "split": split.value,
                "retriever": "lexical",
                "chunker": chunker.value,
                "embedding_model": None,
                "prompt_version": None,
                "config": {
                    "k_lexical": settings.k_lexical,
                    "lexical_match": settings.lexical_match.value,
                    "chunk_max_chars": settings.chunk_max_chars,
                },
                "hardware": hardware(),
                "repeats": 1,
                "with_answers": False,
                "summary": summarize(results),
                "items": results,
            }
        )
        path = save_run(result, out)
    for name, value in result.summary.items():
        typer.echo(f"{name}: {value}")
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
def report(
    run_file: Annotated[Path, typer.Argument(metavar="LAUF")],
    out: Annotated[Path | None, typer.Option(help="Zieldatei, sonst Ausgabe.")] = None,
) -> None:
    """Bericht zu einem Lauf als Markdown erzeugen."""
    with expected_errors():
        text = build_report(load_run(run_file))
    if out is None:
        typer.echo(text)
    else:
        out.write_text(text, encoding="utf-8", newline="\n")


def _corpus(settings: Settings, found: Gold) -> list[Section]:
    repository = build_repository(settings)
    return [section for key in found.corpus for section in repository.sections_of(key)]


def _measure(settings: Settings, found: Gold, split: Split, chunker: Chunker) -> list[ItemResult]:
    items = [item for item in found.items if item.split is split]

    def ids(service: SearchService, question: str) -> list[str]:
        return [hit.section_id for hit in service.search(question)]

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
