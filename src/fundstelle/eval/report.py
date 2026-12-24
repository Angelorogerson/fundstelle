"""Markdown report of a run (EV-11)."""

from collections.abc import Callable, Iterable

from fundstelle.eval.gold import MIN_PER_TOPIC, Split
from fundstelle.eval.runner import ItemResult, Run, summarize

_METRICS = ("recall_at_5", "recall_at_10", "mrr_at_10", "ndcg_at_10")
_HEADER = "| Gruppe | Fragen | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |\n|---|---|---|---|---|---|"


def build_report(run: Run) -> str:
    answerable = [item for item in run.items if item.recall_at_5 is not None]
    lines = [
        f"**Suchmessung {run.created_at:%d.%m.%Y}, Teil {run.split}**",
        "",
        f"- Verfahren: {run.retriever}, Zerlegung: {run.chunker},"
        f" Modell: {run.embedding_model or 'keines'}",
        f"- Goldstand: {run.gold_version}, Commit: `{run.git_commit[:7]}`",
        "- Einstellungen: " + ", ".join(f"{key}={value}" for key, value in run.config.items()),
        f"- Suchzeit: p50 {_number(run.summary['search_p50_ms'], 1)} ms,"
        f" p95 {_number(run.summary['search_p95_ms'], 1)} ms",
    ]
    if run.git_dirty:
        lines.append("- Ungültig für Vergleiche: Der Lauf enthält nicht eingecheckte Änderungen.")
    if not run.gold_reviewed:
        lines.append("- Vorläufig: Die Goldantworten sind noch nicht von einem Menschen bestätigt.")
    lines += ["", "**Suchmetriken**", "", _HEADER, _row("alle", answerable)]
    lines += _rows(answerable, lambda item: item.category.value)
    lines += ["", "**Je Lebenslage**", "", _HEADER, *_rows(answerable, lambda item: item.topic)]
    lines += ["", "**Je Herkunft**", "", _HEADER]
    lines += _rows(answerable, lambda item: item.source.value)
    if run.split == Split.DEV:
        missed = [item for item in answerable if (item.recall_at_5 or 0) < 1]
        lines += ["", f"**Unter den ersten fünf Treffern unvollständig ({len(missed)})**", ""]
        lines += [
            f"- {item.id}: {item.question} (erwartet {', '.join(item.expected_sections)})"
            for item in missed
        ]
    return "\n".join(lines) + "\n"


def _rows(items: list[ItemResult], group: Callable[[ItemResult], str]) -> Iterable[str]:
    for name in sorted({group(item) for item in items}):
        yield _row(name, [item for item in items if group(item) == name])


def _row(name: str, items: list[ItemResult]) -> str:
    if len(items) < MIN_PER_TOPIC:
        return f"| {name} | {len(items)} | – | – | – | – |"
    summary = summarize(items)
    values = " | ".join(_number(summary[metric], 2) for metric in _METRICS)
    return f"| {name} | {len(items)} | {values} |"


def _number(value: float, digits: int) -> str:
    return f"{value:.{digits}f}".replace(".", ",")
