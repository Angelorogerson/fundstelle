"""Normalising and checking a question (FR-AN-07, FR-EN-05)."""

import pytest

from fundstelle.domain.errors import InvalidQuestionError
from fundstelle.domain.questions import checked_question, normalize_question


def test_normalize() -> None:
    assert (
        normalize_question("  Wie oft darf ich eine  Prüfung\nwiederholen?! ")
        == "wie oft darf ich eine prüfung wiederholen"
    )
    assert normalize_question("Was steht in § 15 Abs. 2?") == "was steht in § 15 abs. 2"


def test_length_counts_after_trimming() -> None:
    assert checked_question("  12345678 ", 8, 500) == "12345678"
    for question in ("  1234567  ", "x" * 501):
        with pytest.raises(InvalidQuestionError, match="zwischen 8 und 500"):
            checked_question(question, 8, 500)
