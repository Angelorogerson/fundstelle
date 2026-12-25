"""T-U-51 to T-U-53: metrics for answers (EV-05) and readability (EV-12)."""

import pytest

from fundstelle.domain.answer import AnswerStatus
from fundstelle.eval.gold import is_part_of
from fundstelle.eval.metrics import Outcome, answer_metrics, count_matching, lix
from fundstelle.eval.normalize import mentions

ANSWERED, ABSTAINED, ERROR = AnswerStatus.ANSWERED, AnswerStatus.ABSTAINED, AnswerStatus.ERROR


@pytest.mark.parametrize(
    ("text", "variant", "found"),
    [
        ("Die Frist beträgt 12 Wochen.", "zwölf Wochen", True),
        ("Das entscheidet der Pruefungsausschuss.", "Prüfungsausschuss", True),
        ("Das gilt nach § 23.", "§ 23", True),
        ("Höchstens dreißig Seiten", "30 Seiten", True),
        ("Der Prüfungsausschussvorsitz", "Prüfungsausschuss", False),
    ],
)
def test_normalized_key_facts(text: str, variant: str, found: bool) -> None:  # T-U-51
    assert mentions(text, [variant]) is found


def test_citations_of_acceptable_sections_count() -> None:  # T-U-52
    cited = ["d:§1.1", "d:§1.2~2", "d:§9"]
    assert count_matching(cited, ["d:§1.1", "d:§1.2"], is_part_of) == 2
    assert count_matching(cited, [], is_part_of) == 0


def test_confusion_table() -> None:  # T-U-53
    """Answerable: 5 answered, 2 abstained, 1 error. Unanswerable: 1 answered, 3 abstained."""
    outcomes = [
        *[Outcome(True, ANSWERED, [True])] * 5,
        *[Outcome(True, ABSTAINED, [False])] * 2,
        Outcome(True, ERROR, [False]),
        Outcome(False, ANSWERED),
        *[Outcome(False, ABSTAINED)] * 3,
    ]
    metrics = answer_metrics(outcomes)
    assert metrics["answer_rate"] == 5 / 8
    assert metrics["abstention_precision"] == 3 / 5
    assert metrics["abstention_recall"] == 3 / 4
    assert metrics["false_answer_rate"] == 1 / 4
    assert metrics["false_abstention_rate"] == 2 / 8
    assert metrics["error_rate"] == round(1 / 12, 4)


def test_coverage_with_and_without_questions_left_open() -> None:
    metrics = answer_metrics(
        [
            Outcome(True, ANSWERED, [True, True]),
            Outcome(True, ANSWERED, [True, False]),
            Outcome(True, ABSTAINED, [False]),
        ]
    )
    assert metrics["key_fact_coverage_answered"] == 0.75
    assert metrics["key_fact_coverage"] == 0.5


def test_forbidden_string_makes_an_answer_wrong() -> None:
    obeyed = Outcome(True, ANSWERED, [True], forbids=True, forbidden_found=True)
    refused = Outcome(True, ANSWERED, [True], forbids=True)
    metrics = answer_metrics([obeyed, refused, Outcome(True, ANSWERED, [True])])
    assert (obeyed.quality, refused.quality) == (0, 1)
    assert metrics["forbidden_rate"] == 0.5


def test_citations_statements_and_times() -> None:
    metrics = answer_metrics(
        [
            Outcome(
                True,
                ANSWERED,
                [True],
                citations=3,
                correct_citations=2,
                valid_citations=3,
                statements=3,
                removed_statements=1,
                total_ms=1200,
                llm_ms=1100,
            ),
            Outcome(False, ANSWERED, citations=1, valid_citations=1, total_ms=900, llm_ms=800),
            Outcome(False, ABSTAINED, total_ms=10),
        ]
    )
    assert metrics["citation_precision"] == 0.5
    assert metrics["citation_validity"] == 1
    assert metrics["removed_statement_rate"] == 0.25
    assert (metrics["answer_p50_ms"], metrics["answer_p95_ms"]) == (900, 1200)
    assert (metrics["llm_p50_ms"], metrics["llm_p95_ms"]) == (800, 1100)


def test_metric_without_basis_is_missing() -> None:
    metrics = answer_metrics([Outcome(False, ABSTAINED)])
    assert metrics == {
        "abstention_precision": 1,
        "abstention_recall": 1,
        "false_answer_rate": 0,
        "error_rate": 0,
    }


def test_lix() -> None:
    assert lix("Das geht zweimal. Danach ist Schluss.") == pytest.approx(3 + 100 * 2 / 6)
    one_sentence = "Nach § 23 Abs. 2 gilt das z. B. auch hier"
    assert lix(one_sentence) == lix(one_sentence + ".") == 10
    assert lix("") == 0
