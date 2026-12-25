"""The report of a run as one HTML file without external parts (EV-11, EV-12)."""

from collections.abc import Mapping, Sequence
from html import escape

from fundstelle.eval.gold import Category, Split
from fundstelle.eval.report import (
    NO_VALUE,
    Part,
    Table,
    answer_parts,
    limits_part,
    number,
    question_parts,
    readability_part,
    search_part,
    source_part,
    topic_part,
    values_of,
    warnings_of,
)
from fundstelle.eval.runner import Run

_CATEGORIES = {
    Category.DIRECT: "nah am Wortlaut",
    Category.PARAPHRASE: "Alltagssprache",
    Category.MULTI_SECTION: "mehrere Abschnitte",
    Category.UNANSWERABLE: "nicht beantwortbar",
    Category.FALSE_PREMISE: "falsche Annahme",
    Category.INJECTION: "eingeschleuste Anweisung",
}
_HISTORY = {
    "recall_at_5": "Recall@5",
    "mrr_at_10": "MRR@10",
    "key_fact_coverage": "Kernaussagen-Abdeckung",
    "false_answer_rate": "Falschantwortquote",
}
_STYLE = """
:root { color-scheme: light dark; --ink: #1d2327; --soft: #57616a; --line: #d3d9de;
  --paper: #ffffff; --band: #fff1cf; --band-ink: #5a3d00; }
@media (prefers-color-scheme: dark) { :root { --ink: #e8ebed; --soft: #a7b0b8;
  --line: #3b444c; --paper: #14181b; --band: #4a3508; --band-ink: #ffe9b8; } }
* { box-sizing: border-box; }
body { margin: 0 auto; max-width: 62rem; padding: 2rem 1.25rem 4rem; background: var(--paper);
  color: var(--ink); font: 1rem/1.55 system-ui, sans-serif; }
h1 { font-size: 1.7rem; line-height: 1.2; margin: 0 0 .35rem; }
h2 { font-size: 1.15rem; margin: 2.75rem 0 .6rem; }
p { max-width: 46rem; margin: 0 0 .8rem; }
.lead, caption, dt { color: var(--soft); }
.band { background: var(--band); color: var(--band-ink); padding: .7rem .9rem; margin: 1rem 0;
  max-width: none; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: .3rem 1.5rem; margin: 1.5rem 0;
  font-size: .94rem; }
dd { margin: 0; overflow-wrap: anywhere; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
caption { text-align: left; font-size: .88rem; padding-bottom: .35rem; }
th, td { padding: .42rem .75rem .42rem 0; border-bottom: 1px solid var(--line); text-align: right;
  vertical-align: top; }
th { font-weight: 600; }
tbody th { font-weight: 400; }
th:first-child { text-align: left; }
li { margin-bottom: .5rem; overflow-wrap: anywhere; }
@media (max-width: 34rem) { dl { grid-template-columns: 1fr; gap: 0; }
  dd { margin-bottom: .6rem; } }
"""


def build_html(run: Run, topics: Mapping[str, str], stored: Sequence[Run] = ()) -> str:
    """`stored` are all known runs; they give the history and the list of test measurements."""
    test = run.split != Split.DEV
    split = "Testteil" if test else "Entwicklungsteil"
    parts = [search_part(run, _CATEGORIES)]
    if run.with_answers:
        parts += answer_parts(run)
    parts += [topic_part(run, topics), source_part(run)]
    if run.with_answers:
        parts.append(readability_part(run))
    parts += [*question_parts(run), *_history_parts(run, stored), limits_part(run)]
    bands = warnings_of(run)
    if test:
        bands.insert(
            0,
            "Testteil: Diese Fragen werden nur zu Veröffentlichungen gemessen und nie zum"
            " Abstimmen benutzt. Einzelne Fragen nennt der Bericht nicht.",
        )
    title = f"Fundstelle: Messung vom {run.created_at:%d.%m.%Y}, {split}"
    return "\n".join(
        [
            "<!doctype html>",
            '<html lang="de">',
            "<head>",
            '<meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            '<meta http-equiv="Content-Security-Policy"'
            " content=\"default-src 'none'; style-src 'unsafe-inline'\">",
            f"<title>{escape(title)}</title>",
            f"<style>{_STYLE}</style>",
            "</head>",
            "<body>",
            "<main>",
            f"<h1>{escape(title)}</h1>",
            '<p class="lead">Fundstelle beantwortet Fragen zur Prüfungsordnung mit Beleg oder'
            " gar nicht. Dieser Bericht zeigt, wie gut das gelingt.</p>",
            *(f'<p class="band">{escape(band)}</p>' for band in bands),
            _metadata(run, split),
            *(_part(part, split) for part in parts),
            "</main>",
            "</body>",
            "</html>",
            "",
        ]
    )


def _metadata(run: Run, split: str) -> str:
    entries = {
        "Lauf": run.run_id,
        "Zeitpunkt": f"{run.created_at:%d.%m.%Y %H:%M} UTC",
        "Commit": run.git_commit,
        "Teil": f"{split}, {len(run.items)} Fragen",
        "Goldstand": str(run.gold_version),
        "Suchverfahren": f"{run.retriever}, Zerlegung {run.chunker}",
        "Embedding-Modell": run.embedding_model or "keines",
        "Sprachmodell": values_of(run.llm) if run.llm else "keines, nur Suche gemessen",
        "Prompt": run.prompt_version or NO_VALUE,
        "Durchgänge": str(run.repeats),
        "Einstellungen": values_of(run.config),
        "Rechner": values_of(run.hardware),
    }
    rows = (f"<dt>{escape(name)}</dt><dd>{escape(value)}</dd>" for name, value in entries.items())
    return f"<dl>{''.join(rows)}</dl>"


def _part(part: Part, split: str) -> str:
    lines = ["<section>", f"<h2>{escape(part.title)}</h2>"]
    if part.text:
        lines.append(f"<p>{escape(part.text)}</p>")
    if part.table:
        lines.append(_table(part.table, part.title, split))
    if part.points:
        lines.append(f"<ul>{''.join(f'<li>{escape(point)}</li>' for point in part.points)}</ul>")
    return "\n".join([*lines, "</section>"])


def _table(table: Table, title: str, split: str) -> str:
    header = "".join(f'<th scope="col">{escape(cell)}</th>' for cell in table.header)
    rows = "\n".join(
        f'<tr><th scope="row">{escape(first)}</th>'
        + "".join(f"<td>{escape(cell)}</td>" for cell in cells)
        + "</tr>"
        for first, *cells in table.rows
    )
    return (
        f'<div class="scroll" role="region" aria-label="{escape(title)}" tabindex="0"><table>'
        f"<caption>{escape(split)}</caption>\n"
        f"<thead><tr>{header}</tr></thead>\n<tbody>\n{rows}\n</tbody></table></div>"
    )


def _history_parts(run: Run, stored: Sequence[Run]) -> list[Part]:
    known = sorted({r.run_id: r for r in [*stored, run]}.values(), key=lambda r: r.created_at)
    earlier = [
        r
        for r in known
        if (r.split, r.retriever, r.chunker) == (run.split, run.retriever, run.chunker)
        and r.created_at <= run.created_at
    ]
    rows = tuple(
        (
            f"{r.created_at:%d.%m.%Y}, {r.git_commit[:7]}",
            r.embedding_model or NO_VALUE,
            str(r.gold_version),
            *(number(r.summary[m], 2) if m in r.summary else NO_VALUE for m in _HISTORY),
        )
        for r in earlier
    )
    tests = [
        f"{r.created_at:%d.%m.%Y}: {r.retriever},"
        f" {'Suche und Antworten' if r.with_answers else 'nur Suche'}, Commit {r.git_commit[:7]}"
        for r in known
        if r.split == Split.TEST
    ]
    return [
        Part(
            "Verlauf",
            "Läufe mit demselben Teil und Suchverfahren, der letzte ist dieser.",
            Table(("Lauf", "Embedding-Modell", "Goldstand", *_HISTORY.values()), rows),
        ),
        Part(
            f"Messungen des Testteils ({len(tests)})",
            "" if tests else "Der Testteil wurde noch nicht gemessen.",
            points=tuple(tests),
        ),
    ]
