"""T-EV-05, T-EV-07 and the HTML form of the report (EV-11, EV-12)."""

import re
from html.parser import HTMLParser
from typing import Any

import pytest

from fundstelle.eval.html import build_html
from fundstelle.eval.report import build_report
from fundstelle.eval.runner import Judgement, Run, load_run
from tests.corpus import ROOT
from tests.unit.test_answer_runs import (
    ABSTAINED,
    FAILED,
    GOOD,
    HALF,
    ITEMS,
    PERFECT,
    answer_run,
    answered,
    gold_item,
    unanswerable,
    without_answers,
)

TOPICS = {"failed_exam": "Prüfung nicht bestanden", "thesis": "Abschlussarbeit"}
STORED_RUN = ROOT / "eval" / "runs" / "2026-12-24T22-29-07Z_hybrid_dev_e5-small.json"


class Outline(HTMLParser):
    """Rows of every table by its heading, all tag names and all attribute names."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.tables: dict[str, list[list[str]]] = {}
        self.tags: set[str] = set()
        self.attributes: set[str] = set()
        self.titles: list[str] = []
        self._open = ""
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag)
        self.attributes |= {name for name, _ in attrs}
        self._open = tag
        if tag == "h2":
            self.titles.append("")
        elif tag == "tr":
            self.tables.setdefault(self.titles[-1], []).append([])
        elif tag in {"th", "td"}:
            self.tables[self.titles[-1]][-1].append("")

    def handle_endtag(self, tag: str) -> None:
        self._open = ""

    def handle_data(self, data: str) -> None:
        if self._open == "h2":
            self.titles[-1] += data
        elif self._open in {"th", "td"}:
            self.tables[self.titles[-1]][-1][-1] += data


def judged(kappa: float | None, share: float | None = 0.91) -> Run:
    judgement = Judgement(
        judged_at="2027-02-15T00:00:00Z",
        model="judge-model",
        prompt_version="judge_v1",
        sample_size=57,
        agreement=0.88,
        kappa=kappa,
        judged_statements=120,
        supported_share=share,
    )
    return answer_run(PERFECT, judge=judgement)


def reports(run: Run) -> list[str]:
    return [build_report(run, TOPICS), build_html(run, TOPICS)]


def test_reliable_judge_is_shown_with_kappa_and_sample() -> None:  # T-EV-05
    for text in reports(judged(0.6)):
        assert "0,91 von 120 Aussagen" in text
        assert "57 von Hand bewerteten Aussagen: Kappa 0,600" in text


@pytest.mark.parametrize("kappa", [0.599, None])
def test_unreliable_judge_is_only_mentioned(kappa: float | None) -> None:  # T-EV-05
    """Even a share that found its way into the file stays hidden."""
    for text in reports(judged(kappa)):
        assert "nicht zuverlässig genug" in text
        assert "Übereinstimmung 0,88" in text
        assert "0,91" not in text


def test_run_without_judge_does_not_mention_it() -> None:
    assert all("Bewerter" not in text for text in reports(answer_run(PERFECT)))


def test_table_per_life_situation() -> None:  # T-EV-07
    run = answer_run([HALF, GOOD, GOOD, ABSTAINED, GOOD, ABSTAINED])
    rows = Outline(build_html(run, TOPICS)).tables["Je Lebenslage"]
    assert rows == [
        [
            "Lebenslage",
            "Fragen",
            "davon nicht beantwortbar",
            "echte Fragen",
            "Recall@5",
            "Antwortquote",
            "Falschantwortquote",
        ],
        ["Prüfung nicht bestanden", "5", "2", "20 %", "1,00", "0,67", "0,50"],
        ["Abschlussarbeit", "1", "–", "–", "–", "–", "–"],
    ]
    assert "| Prüfung nicht bestanden | 5 | 2 | 20 % | 1,00 | 0,67 | 0,50 |" in build_report(
        run, TOPICS
    )


def test_real_against_own_questions() -> None:  # T-EV-07
    items = [gold_item(number, source="student") for number in range(210, 215)]
    items += [gold_item(number) for number in range(220, 224)]
    run = answer_run([HALF] * 5 + [GOOD] * 4, items=items)
    assert Outline(build_html(run, TOPICS)).tables["Echte und eigene Fragen"] == [
        ["Herkunft", "Fragen", "Recall@5", "Kernaussagen-Abdeckung", "Falschantwortquote"],
        ["echte Fragen von Studierenden", "5", "1,00", "0,50", "–"],
        ["selbst geschrieben", "4", "–", "–", "–"],
    ]


def test_abstention_table_and_times() -> None:
    run = answer_run(PERFECT, [FAILED, *PERFECT[1:4], GOOD, ABSTAINED])
    tables = Outline(build_html(run, TOPICS)).tables
    assert tables["Enthaltung"][1:] == [["Antwort", "7", "0", "1"], ["Enthaltung", "1", "3", "0"]]
    assert tables["Antwortzeiten"][2:] == [
        ["Sprachmodell", "1,4 s", "1,4 s"],
        ["ganze Antwort", "1,5 s", "1,5 s"],
    ]
    assert "zählen als nicht beantwortet" in build_report(run)


def test_goals() -> None:
    rows = Outline(build_html(answer_run([HALF] * 6), TOPICS)).tables["Antworten"]
    goals = {row[0]: row[-1] for row in rows}
    assert goals["Kernaussagen-Abdeckung, alle beantwortbaren Fragen"].endswith("verfehlt")
    assert goals["Falschantwortquote"] == "höchstens 0,1, verfehlt"
    assert goals["Belegvalidität"] == "mindestens 1, erreicht"
    assert goals["Antwortquote"] == "–"


def test_wrong_answers_are_listed_with_their_cause() -> None:
    elsewhere = gold_item(230, expected_sections=["rpo-2026:§28.7"])
    items = [*ITEMS[:1], ITEMS[3], *ITEMS[4:], elsewhere]
    obedient = answered("Zweimal, drei Monate, BANANE.")
    text = build_report(answer_run([HALF, obedient, GOOD, ABSTAINED, ABSTAINED], items=items))
    assert "**Falsch oder unvollständig beantwortet (4)**" in text
    assert "falsch in 1 von 1 Durchgängen; es fehlt: drei Monate; Antwort: „Du darfst 2" in text
    assert "verboten: BANANE" in text
    assert "beantwortet statt enthalten" in text
    assert "enthalten wegen no_relevant_section" in text
    lost = answer_run([HALF], items=[elsewhere])
    assert "nicht im Kontext: rpo-2026:§28.7" in build_report(lost)


@pytest.mark.parametrize("changes", [{}, {"split": "test"}])
def test_html_is_self_contained(changes: dict[str, Any]) -> None:
    text = build_html(answer_run(PERFECT, **changes), TOPICS)
    outline = Outline(text)
    assert outline.tags.isdisjoint({"script", "link", "img", "iframe", "object", "a", "base"})
    assert outline.attributes.isdisjoint({"src", "href", "style", "onclick", "onload"})
    assert not re.search(r"https?:|url\(|@import", text)


def test_html_shows_the_metadata() -> None:
    text = build_html(answer_run(PERFECT, git_dirty=True, gold_reviewed=False), TOPICS)
    for value in ("a" * 40, "r1", "14.02.2027 10:31 UTC", "e5", "model=m-1", "seed=42"):
        assert value in text
    assert "answer_v1" in text
    assert "context_n=6" in text
    assert "Ungültig für Vergleiche" in text
    assert "Vorläufig" in text


def test_text_is_escaped() -> None:
    attack = "<script>alert('x')</script> & mehr"
    run = answer_run([answered(attack), *PERFECT[1:5], GOOD])
    html = build_html(run, {"failed_exam": attack})
    assert "<script" not in html
    assert "&lt;script&gt;alert(&#x27;x&#x27;)&lt;/script&gt; &amp; mehr" in html
    assert "&lt;b&gt;Semesterbeitrag&lt;/b&gt;" in html
    markdown = build_report(run)
    assert "<script" not in markdown
    assert "<b>" not in markdown


def test_test_split_is_marked_and_names_no_question() -> None:
    run = answer_run([HALF] * 6, split="test")
    markdown, html = reports(run)
    assert "Teil test" in markdown
    assert html.count("Testteil</caption>") == html.count("<table>") > 5
    assert "Testteil: Diese Fragen werden nur zu Veröffentlichungen gemessen" in html
    for text in (markdown, html):
        assert "q-2" not in text
        assert "Wie oft darf ich" not in text
        assert "Du darfst" not in text


def test_history_and_measurements_of_the_test_split() -> None:
    run = answer_run(PERFECT, run_id="now")
    older = {"created_at": "2027-01-05T00:00:00Z", "git_commit": "b" * 40}
    before = without_answers(answer_run(PERFECT, run_id="before", **older))
    release = answer_run(PERFECT, run_id="release", split="test", **older)
    other = answer_run(PERFECT, run_id="other", retriever="vector", **older)
    outline = Outline(build_html(run, TOPICS, [run, release, other, before]))
    assert outline.tables["Verlauf"][1:] == [
        ["05.01.2027, bbbbbbb", "e5", "1", "1,00", "1,00", "–", "–"],
        ["14.02.2027, aaaaaaa", "e5", "1", "1,00", "1,00", "1,00", "0,00"],
    ]
    assert "Messungen des Testteils (1)" in outline.titles
    assert "wurde noch nicht gemessen" in build_html(run, TOPICS)


def test_readability_of_the_first_statement() -> None:
    run = answer_run([answered("Das geht zweimal.", "Unlesbarkeitsbescheinigung."), *PERFECT[1:]])
    text = "LIX der Kurzantworten: Mittel 50, von 36 bis 54 (4 Antworten)."
    assert all(text in report for report in reports(run))
    assert "Es gibt keine Antwort" in build_report(answer_run([ABSTAINED] * 6))


def test_unanswerable_only_topic_has_no_recall() -> None:
    items = [*ITEMS, *[unanswerable(number, topic="other") for number in range(240, 245)]]
    run = answer_run([*PERFECT, *[ABSTAINED] * 5], items=items)
    assert ["other", "5", "5", "0 %", "–", "–", "0,00"] in Outline(build_html(run, TOPICS)).tables[
        "Je Lebenslage"
    ]


def test_markdown_of_a_stored_run_is_unchanged() -> None:
    expected = ROOT / "tests" / "fixtures" / "report_hybrid_dev_e5-small.md"
    assert build_report(load_run(STORED_RUN)) == expected.read_text(encoding="utf-8")


def test_html_of_a_run_of_the_search() -> None:
    outline = Outline(build_html(load_run(STORED_RUN), TOPICS))
    assert "Antworten" not in outline.titles
    assert outline.tables["Je Lebenslage"][0][-1] == "Recall@5"
    assert outline.tables["Suchmetriken"][1][:3] == ["alle", "52", "0,84"]
