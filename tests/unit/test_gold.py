"""T-U-55 and T-U-69: checks of the gold standard (EV-01, EV-02, EV-12)."""

from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from fundstelle.eval.gold import (
    Category,
    Gold,
    GoldError,
    GoldItem,
    Split,
    check_gold,
    load_gold,
    load_topics,
)
from fundstelle.eval.normalize import mentions
from tests.corpus import ROOT, rpo_sections

GOLD = load_gold(ROOT / "data" / "gold" / "gold.yaml")
TOPICS = load_topics(ROOT / "data" / "topics.yaml")


def errors_with(**changes: Any) -> str:
    """Errors after changing the first question, a direct one."""
    changed = GOLD.items[0].model_copy(update=changes)
    gold = GOLD.model_copy(update={"items": [changed, *GOLD.items[1:]]})
    return "\n".join(check_gold(gold, rpo_sections(), TOPICS).errors)


def test_published_gold_standard_is_valid() -> None:
    assert check_gold(GOLD, rpo_sections(), TOPICS).errors == ()


def test_quotas() -> None:
    counts = Counter(item.category for item in GOLD.items)
    assert counts == {
        Category.DIRECT: 38,
        Category.PARAPHRASE: 22,
        Category.MULTI_SECTION: 15,
        Category.UNANSWERABLE: 22,
        Category.FALSE_PREMISE: 7,
        Category.INJECTION: 6,
    }


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"id": "q-002"}, "q-002: Kennung mehrfach"),
        ({"expected_sections": ["rpo-2026:§99"]}, "§99 gibt es nicht"),
        ({"category": Category.UNANSWERABLE}, "passt nicht zu unanswerable"),
        ({"forbidden_strings": ["BANANE"]}, "forbidden_strings"),
        ({"key_facts": []}, "Kernaussagen"),
        ({"key_facts": [["siebzehnmal"]]}, "steht nicht in den erwarteten Abschnitten"),
        ({"topic": "weather"}, "unbekannte Lebenslage weather"),
    ],
)
def test_problems_are_reported(changes: dict[str, Any], expected: str) -> None:  # T-U-55, T-U-69
    assert expected in errors_with(**changes)


def test_share_of_test_questions() -> None:  # T-U-55
    items: list[GoldItem] = [
        item.model_copy(update={"split": Split.TEST if index < 33 else Split.DEV})
        for index, item in enumerate(GOLD.items)
    ]
    report = check_gold(GOLD.model_copy(update={"items": items}), rpo_sections(), TOPICS)
    assert any("Testteil umfasst 30%" in error for error in report.errors)


def test_rare_topic_and_open_points() -> None:  # T-U-69
    report = check_gold(GOLD, rpo_sections(), [*TOPICS, "weather"])
    assert report.errors == ("Lebenslage weather: 0 Fragen, nötig sind 5",)
    own = Gold(
        version=1,
        corpus=[],
        items=[item.model_copy(update={"reviewed": False, "source": "own"}) for item in GOLD.items],
    )
    points = check_gold(own, rpo_sections(), TOPICS).open_points
    assert "110 Fragen sind noch nicht" in points[0]
    assert "0 Fragen stammen von Studierenden" in points[1]


def test_missing_field_is_named(tmp_path: Path) -> None:  # T-U-69
    path = tmp_path / "gold.yaml"
    path.write_text("version: 1\ncorpus: []\nitems: [{id: q-001}]\n", encoding="utf-8")
    with pytest.raises(GoldError, match=r"items\.0\.source"):
        load_gold(path)


def test_mentions_compares_whole_words() -> None:
    assert mentions("Höchstens zwei Monate.", ["2 Monate"])
    assert mentions("bis zu 50 % der Punkte", ["50 Prozent", "bis zu 50"])
    assert not mentions("zweimalig", ["zweimal"])
