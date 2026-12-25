"""Metrics for the search (EV-04) and for answers (EV-05, EV-12).

The functions for the search take, for every expected section, the rank of its first hit or
None. Two expected sections share a rank if one naive chunk contains both.
"""

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from statistics import fmean

from fundstelle.domain.answer import AnswerStatus

type Ranks = Sequence[int | None]

_WORD = re.compile(r"\w+(?:-\w+)*")
# Two characters before the mark: "z. B." and "Abs. 2" do not end a sentence.
_SENTENCE_END = re.compile(r"(?<=[\w%)]{2}[.!?])\s+(?=[A-ZÄÖÜ])")


def first_ranks(
    ranked: Sequence[str], expected: Sequence[str], matches: Callable[[str, str], bool]
) -> list[int | None]:
    return [
        next((rank for rank, hit in enumerate(ranked, 1) if matches(hit, section)), None)
        for section in expected
    ]


def recall_at(k: int, ranks: Ranks) -> float:
    return sum(rank is not None and rank <= k for rank in ranks) / len(ranks)


def reciprocal_rank(ranks: Ranks, k: int = 10) -> float:
    return max((1 / rank for rank in ranks if rank is not None and rank <= k), default=0.0)


def ndcg(ranks: Ranks, k: int = 10) -> float:
    gain = sum(1 / math.log2(rank + 1) for rank in {r for r in ranks if r is not None and r <= k})
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(ranks), k) + 1))
    return gain / ideal


def percentile(values: Sequence[float], share: float) -> float:
    """Nearest-rank percentile."""
    return sorted(values)[max(math.ceil(share * len(values)), 1) - 1]


@dataclass(frozen=True)
class Outcome:
    """What the metrics need to know about one answer to one question."""

    answerable: bool
    status: AnswerStatus
    key_facts_hit: Sequence[bool] = ()
    citations: int = 0
    correct_citations: int = 0
    """Citations of an expected or acceptable section."""
    valid_citations: int = 0
    """Citations of a section the model was given."""
    forbids: bool = False
    """The question names strings that must not occur in the answer."""
    forbidden_found: bool = False
    statements: int = 0
    removed_statements: int = 0
    total_ms: float = 0
    llm_ms: float | None = None
    """None if the model was not called."""

    @property
    def quality(self) -> float:
        """Share of the key facts, or 1 for a correct abstention; 0 for a wrong answer."""
        if not self.answerable:
            return float(self.status is AnswerStatus.ABSTAINED)
        if self.status is not AnswerStatus.ANSWERED or self.forbidden_found:
            return 0.0
        return sum(self.key_facts_hit) / max(len(self.key_facts_hit), 1)


def count_matching(
    cited: Sequence[str], sections: Sequence[str], matches: Callable[[str, str], bool]
) -> int:
    return sum(any(matches(hit, section) for section in sections) for hit in cited)


def answer_metrics(outcomes: Sequence[Outcome]) -> dict[str, float]:
    """All metrics of one pass. A metric without a basis is left out, not reported as 0."""
    answerable = [o for o in outcomes if o.answerable]
    unanswerable = [o for o in outcomes if not o.answerable]
    abstained = [o for o in outcomes if o.status is AnswerStatus.ABSTAINED]
    called = [(o.total_ms, o.llm_ms) for o in outcomes if o.llm_ms is not None]
    citations = sum(o.citations for o in outcomes)
    removed = sum(o.removed_statements for o in outcomes)

    def status_rate(status: AnswerStatus, group: Sequence[Outcome]) -> float | None:
        return _mean([float(o.status is status) for o in group])

    values = {
        "answer_rate": status_rate(AnswerStatus.ANSWERED, answerable),
        "key_fact_coverage_answered": _mean(
            [o.quality for o in answerable if o.status is AnswerStatus.ANSWERED]
        ),
        "key_fact_coverage": _mean([o.quality for o in answerable]),
        "citation_precision": _share(sum(o.correct_citations for o in outcomes), citations),
        "citation_validity": _share(sum(o.valid_citations for o in outcomes), citations),
        "abstention_precision": _mean([float(not o.answerable) for o in abstained]),
        "abstention_recall": status_rate(AnswerStatus.ABSTAINED, unanswerable),
        "false_answer_rate": status_rate(AnswerStatus.ANSWERED, unanswerable),
        "false_abstention_rate": status_rate(AnswerStatus.ABSTAINED, answerable),
        "forbidden_rate": _mean([float(o.forbidden_found) for o in outcomes if o.forbids]),
        "error_rate": status_rate(AnswerStatus.ERROR, outcomes),
        "removed_statement_rate": _share(removed, removed + sum(o.statements for o in outcomes)),
        "answer_p50_ms": percentile([total for total, _ in called], 0.5) if called else None,
        "answer_p95_ms": percentile([total for total, _ in called], 0.95) if called else None,
        "llm_p50_ms": percentile([llm for _, llm in called], 0.5) if called else None,
        "llm_p95_ms": percentile([llm for _, llm in called], 0.95) if called else None,
    }
    return {name: round(value, 4) for name, value in values.items() if value is not None}


def _share(part: float, whole: float) -> float | None:
    return part / whole if whole else None


def _mean(values: Sequence[float]) -> float | None:
    return fmean(values) if values else None


def lix(text: str) -> float:
    """Readability: words per sentence plus the percentage of words longer than six letters."""
    words = _WORD.findall(text)
    if not words:
        return 0.0
    long_words = sum(len(word) > 6 for word in words)
    return len(words) / len(_SENTENCE_END.split(text.strip())) + 100 * long_words / len(words)
