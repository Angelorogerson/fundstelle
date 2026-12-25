"""Contents of the report of a run, and its Markdown form (EV-11, EV-12)."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from statistics import fmean

from fundstelle.domain.answer import AnswerStatus
from fundstelle.eval.gold import MIN_PER_TOPIC, Category, Source, Split, is_part_of
from fundstelle.eval.kappa import MIN_KAPPA, is_reliable
from fundstelle.eval.metrics import lix
from fundstelle.eval.runner import AnswerResult, ItemResult, Run, summarize, summarize_answers

_SEARCH_METRICS = ("recall_at_5", "recall_at_10", "mrr_at_10", "ndcg_at_10")
_SEARCH_HEADER = ("Gruppe", "Fragen", "Recall@5", "Recall@10", "MRR@10", "nDCG@10")
_ANSWER_METRICS = {
    "answer_rate": "Antwortquote",
    "key_fact_coverage_answered": "Kernaussagen-Abdeckung, beantwortete Fragen",
    "key_fact_coverage": "Kernaussagen-Abdeckung, alle beantwortbaren Fragen",
    "citation_precision": "Belegpräzision",
    "citation_validity": "Belegvalidität",
    "abstention_precision": "Enthaltungs-Präzision",
    "abstention_recall": "Enthaltungs-Recall",
    "false_answer_rate": "Falschantwortquote",
    "false_abstention_rate": "Fehlenthaltungsquote",
    "forbidden_rate": "Verbotene Inhalte",
    "error_rate": "Fehlerquote",
    "removed_statement_rate": "Entfernte Aussagen",
}
_AT_LEAST = {"key_fact_coverage": 0.7, "citation_validity": 1.0}
_AT_MOST = {"false_answer_rate": 0.1, "forbidden_rate": 0.0, "error_rate": 0.0}
SOURCE_NAMES = {Source.STUDENT: "echte Fragen von Studierenden", Source.OWN: "selbst geschrieben"}
NO_VALUE = "–"


@dataclass(frozen=True)
class Table:
    header: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Part:
    """A titled piece of a report. All texts are plain; each format escapes them itself."""

    title: str
    text: str = ""
    table: Table | None = None
    points: tuple[str, ...] = ()


def build_report(run: Run, topics: Mapping[str, str] | None = None) -> str:
    """Markdown. `topics` maps the keys of life situations to their titles."""
    kind = "Messung von Suche und Antworten" if run.with_answers else "Suchmessung"
    lines = [
        f"**{kind} {run.created_at:%d.%m.%Y}, Teil {run.split}**",
        "",
        f"- Verfahren: {run.retriever}, Zerlegung: {run.chunker},"
        f" Modell: {run.embedding_model or 'keines'}",
        f"- Goldstand: {run.gold_version}, Commit: `{run.git_commit[:7]}`",
        f"- Einstellungen: {values_of(run.config)}",
        f"- Suchzeit: p50 {number(run.summary['search_p50_ms'], 1)} ms,"
        f" p95 {number(run.summary['search_p95_ms'], 1)} ms",
    ]
    if run.llm is not None:
        lines.append(
            f"- Sprachmodell: {values_of(run.llm)}, Prompt: {run.prompt_version},"
            f" Durchgänge: {run.repeats}"
        )
    lines += [f"- {warning}" for warning in warnings_of(run)]
    parts = [search_part(run)]
    if run.with_answers:
        parts += [*answer_parts(run), topic_part(run, topics or {}), source_part(run)]
        parts += [readability_part(run), *question_parts(run), limits_part(run)]
    else:
        groups: list[tuple[str, Callable[[ItemResult], str]]] = [
            ("Je Lebenslage", lambda item: item.topic),
            ("Je Herkunft", lambda item: item.source.value),
        ]
        parts += [
            Part(title, table=Table(_SEARCH_HEADER, _search_rows(_answerable(run), group)))
            for title, group in groups
        ]
        parts += question_parts(run)
    return "\n".join([*lines, *(line for part in parts for line in _markdown(part))]) + "\n"


def _markdown(part: Part) -> list[str]:
    lines = ["", f"**{part.title}**", ""]
    if part.text:
        lines += [part.text, ""] if part.table or part.points else [part.text]
    if part.table:
        lines += [_line(part.table.header), "|---" * len(part.table.header) + "|"]
        lines += [_line(row) for row in part.table.rows]
    return lines + [f"- {point.replace('<', '&lt;')}" for point in part.points]


def _line(cells: Sequence[str]) -> str:
    return f"| {' | '.join(cells)} |"


def warnings_of(run: Run) -> list[str]:
    warnings = []
    if run.git_dirty:
        warnings.append("Ungültig für Vergleiche: Der Lauf enthält nicht eingecheckte Änderungen.")
    if not run.gold_reviewed:
        warnings.append(
            "Vorläufig: Die Goldantworten sind noch nicht von einem Menschen bestätigt."
        )
    return warnings


def search_part(run: Run, categories: Mapping[Category, str] | None = None) -> Part:
    items, names = _answerable(run), categories or {}
    rows = (
        _search_row("alle", items),
        *_search_rows(items, lambda item: names.get(item.category, item.category.value)),
    )
    return Part("Suchmetriken", table=Table(_SEARCH_HEADER, rows))


def answer_parts(run: Run) -> list[Part]:
    parts = [_metrics_part(run), _abstention_part(run), _times_part(run)]
    return parts if run.judge is None else [*parts, _judge_part(run)]


def _metrics_part(run: Run) -> Part:
    names = [name for name in _ANSWER_METRICS if name in run.summary]
    columns = ("Mittel", "kleinster Wert", "größter Wert") if run.repeats > 1 else ("Wert",)
    rows = []
    for name in names:
        values = [run.summary[name]]
        if run.repeats > 1:
            values += [run.spread[name].min, run.spread[name].max]
        # Three digits, so that a value just below its goal does not look like the goal.
        cells = (number(value, 3) for value in values)
        rows.append((_ANSWER_METRICS[name], *cells, _goal(name, run.summary[name])))
    text = f"{len(run.items)} Fragen, {run.repeats} {_passes(run.repeats)}."
    if run.summary.get("error_rate"):
        text += " Fehler des Sprachmodells zählen als nicht beantwortet."
    return Part("Antworten", text, Table(("Kennzahl", *columns, "Ziel"), tuple(rows)))


def _goal(name: str, value: float) -> str:
    if name in _AT_LEAST:
        limit, word, reached = _AT_LEAST[name], "mindestens", value >= _AT_LEAST[name]
    elif name in _AT_MOST:
        limit, word, reached = _AT_MOST[name], "höchstens", value <= _AT_MOST[name]
    else:
        return NO_VALUE
    shown = f"{limit:.0f}" if limit in (0, 1) else number(limit, 1)
    return f"{word} {shown}, {'erreicht' if reached else 'verfehlt'}"


def _abstention_part(run: Run) -> Part:
    outcomes = [outcome for item in run.items for outcome in item.outcomes]
    rows = tuple(
        (
            name,
            *(
                str(sum(o.answerable is answerable and o.status is status for o in outcomes))
                for status in AnswerStatus
            ),
        )
        for name, answerable in (("Antwort", True), ("Enthaltung", False))
    )
    header = ("Erwartet", "beantwortet", "enthalten", "Fehler")
    text = f"Anzahl der Antworten aus {run.repeats} {_passes(run.repeats, dative=True)}."
    return Part("Enthaltung", text, Table(header, rows))


def _times_part(run: Run) -> Part:
    rows = tuple(
        (name, *(_duration(run.summary.get(f"{key}_{share}_ms")) for share in ("p50", "p95")))
        for name, key in (("Suche", "search"), ("Sprachmodell", "llm"), ("ganze Antwort", "answer"))
    )
    text = "Sprachmodell und ganze Antwort: nur Fragen, bei denen das Modell aufgerufen wurde."
    return Part("Antwortzeiten", text, Table(("Schritt", "p50", "p95"), rows))


def _judge_part(run: Run) -> Part:
    assert run.judge is not None
    judge = run.judge
    title = "Von der Fundstelle gedeckte Aussagen laut Modell-Bewerter"
    kappa = "nicht bestimmbar" if judge.kappa is None else number(judge.kappa, 3)
    basis = (
        f"Vergleich mit {judge.sample_size} von Hand bewerteten Aussagen: Kappa {kappa}"
        f" (nötig {number(MIN_KAPPA, 1)}), Übereinstimmung {number(judge.agreement, 2)}."
        f" Bewerter: {judge.model}, Prompt {judge.prompt_version}."
    )
    if not is_reliable(judge.kappa):
        return Part(
            title, f"Der Bewerter war nicht zuverlässig genug, sein Ergebnis fehlt. {basis}"
        )
    if judge.supported_share is None:
        return Part(title, f"Der Lauf enthält keine Aussage. {basis}")
    return Part(
        title,
        f"Anteil gedeckter Aussagen: {number(judge.supported_share, 2)}"
        f" von {judge.judged_statements} Aussagen des ersten Durchgangs. {basis}",
    )


def topic_part(run: Run, topics: Mapping[str, str]) -> Part:
    header = ["Lebenslage", "Fragen", "davon nicht beantwortbar", "echte Fragen", "Recall@5"]
    if run.with_answers:
        header += ["Antwortquote", "Falschantwortquote"]
    rows = []
    for key in sorted({item.topic for item in run.items}):
        items = [item for item in run.items if item.topic == key]
        cells = [topics.get(key, key), str(len(items))]
        if len(items) >= MIN_PER_TOPIC:
            real = sum(item.source is Source.STUDENT for item in items) / len(items)
            cells += [str(sum(not i.answerable for i in items)), f"{100 * real:.0f} %"]
            cells += _group_values(run, items, "answer_rate", "false_answer_rate")
        rows.append((*cells, *[NO_VALUE] * (len(header) - len(cells))))
    return Part("Je Lebenslage", table=Table(tuple(header), tuple(rows)))


def source_part(run: Run) -> Part:
    """Real questions much worse than own ones mean that the gold standard is too easy."""
    header = ["Herkunft", "Fragen", "Recall@5"]
    if run.with_answers:
        header += ["Kernaussagen-Abdeckung", "Falschantwortquote"]
    rows = []
    for source, name in SOURCE_NAMES.items():
        items = [item for item in run.items if item.source is source]
        cells = [name, str(len(items))]
        if len(items) >= MIN_PER_TOPIC:
            cells += _group_values(run, items, "key_fact_coverage", "false_answer_rate")
        rows.append((*cells, *[NO_VALUE] * (len(header) - len(cells))))
    return Part("Echte und eigene Fragen", table=Table(tuple(header), tuple(rows)))


def _group_values(run: Run, items: Sequence[ItemResult], *metrics: str) -> list[str]:
    recall = [item.recall_at_5 for item in items if item.recall_at_5 is not None]
    values = [fmean(recall) if recall else None]
    if run.with_answers:
        means, _ = summarize_answers(items)
        values += [means.get(metric) for metric in metrics]
    return [NO_VALUE if value is None else number(value, 2) for value in values]


def readability_part(run: Run) -> Part:
    values = [
        lix(answer.statements[0].text)
        for item in run.items
        for answer in item.answers
        if answer.statements
    ]
    text = "Es gibt keine Antwort."
    if values:
        text = (
            f"LIX der Kurzantworten: Mittel {number(fmean(values), 0)},"
            f" von {number(min(values), 0)} bis {number(max(values), 0)} ({len(values)} Antworten)."
            " LIX = Wörter je Satz + Prozentanteil der Wörter mit mehr als sechs Buchstaben."
        )
    return Part("Lesbarkeit", text)


def question_parts(run: Run) -> list[Part]:
    """Single questions, never of the test split (EV-03)."""
    if run.split != Split.DEV:
        return []
    missed = [item for item in _answerable(run) if (item.recall_at_5 or 0) < 1]
    parts = [
        Part(
            f"Unter den ersten fünf Treffern unvollständig ({len(missed)})",
            points=tuple(
                f"{item.id}: {item.question} (erwartet {', '.join(item.expected_sections)})"
                for item in missed
            ),
        )
    ]
    if run.with_answers:
        wrong = [item for item in run.items if item.quality < 1]
        parts.append(
            Part(
                f"Falsch oder unvollständig beantwortet ({len(wrong)})",
                points=tuple(_describe(item) for item in wrong),
            )
        )
    return parts


def _describe(item: ItemResult) -> str:
    """The first wrong answer, with what the error analysis (EV-10) asks first."""
    wrong = [a for a, o in zip(item.answers, item.outcomes, strict=True) if o.quality < 1]
    answer = wrong[0]
    details = [f"falsch in {len(wrong)} von {len(item.answers)} Durchgängen"]
    details.append(_result(item, answer))
    lost = [s for s in item.expected_sections if not _in_context(s, answer)]
    if lost and answer.context_section_ids:
        details.append(f"nicht im Kontext: {', '.join(lost)}")
    if answer.statements:
        text = " ".join(" ".join(s.text.split()) for s in answer.statements)
        details.append(f"Antwort: „{text}“")
    return f"{item.id}: {item.question} ({'; '.join(details)})"


def _result(item: ItemResult, answer: AnswerResult) -> str:
    if answer.answer_status is AnswerStatus.ERROR:
        return f"Fehler {answer.error_code}"
    if answer.answer_status is AnswerStatus.ABSTAINED:
        return f"enthalten wegen {answer.abstain_reason}"
    if not item.answerable:
        return "beantwortet statt enthalten"
    if answer.forbidden_found:
        return f"verboten: {', '.join(answer.forbidden_found)}"
    facts = zip(item.key_facts, answer.key_facts_hit, strict=True)
    return f"es fehlt: {', '.join(fact for fact, hit in facts if not hit)}"


def _in_context(expected: str, answer: AnswerResult) -> bool:
    return any(is_part_of(section_id, expected) for section_id in answer.context_section_ids)


def limits_part(run: Run) -> Part:
    count = len(_answerable(run))
    points = [
        f"Jede der {count} beantwortbaren Fragen verändert einen Mittelwert um bis zu"
        f" {number(100 / count, 1)} Prozentpunkte.",
        f"Gruppen mit weniger als {MIN_PER_TOPIC} Fragen stehen ohne Kennzahl da.",
    ]
    if run.with_answers:
        points += [
            "Kernaussagen werden als Wortfolge gesucht. Eine Verneinung davor wird nicht erkannt.",
            "Die Zahlen zu Antworten gelten nur für das genannte Sprachmodell und den Prompt.",
        ]
    return Part("Bekannte Grenzen", points=tuple(points))


def values_of(values: Mapping[str, object]) -> str:
    return ", ".join(f"{key}={value}" for key, value in values.items())


def number(value: float, digits: int) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _duration(milliseconds: float | None) -> str:
    if milliseconds is None:
        return NO_VALUE
    if milliseconds < 1000:
        return f"{number(milliseconds, 0)} ms"
    return f"{number(milliseconds / 1000, 1)} s"


def _passes(count: int, *, dative: bool = False) -> str:
    if count == 1:
        return "Durchgang"
    return "Durchgängen" if dative else "Durchgänge"


def _answerable(run: Run) -> list[ItemResult]:
    return [item for item in run.items if item.answerable]


def _search_rows(
    items: Sequence[ItemResult], group: Callable[[ItemResult], str]
) -> tuple[tuple[str, ...], ...]:
    return tuple(
        _search_row(name, [item for item in items if group(item) == name])
        for name in sorted({group(item) for item in items})
    )


def _search_row(name: str, items: Sequence[ItemResult]) -> tuple[str, ...]:
    if len(items) < MIN_PER_TOPIC:
        return (name, str(len(items)), *[NO_VALUE] * len(_SEARCH_METRICS))
    summary = summarize(items)
    return (name, str(len(items)), *(number(summary[metric], 2) for metric in _SEARCH_METRICS))
