"""The recordings fit what the search finds.

Without this test a change of the search would only show as a missing statement on a page.
"""

import json
from typing import Any

import httpx
import pytest

from tests.e2e.actions import DECLINED, WITH_INVENTED_CITATION
from tests.e2e.conftest import RECORDINGS

LINES: list[dict[str, Any]] = [
    json.loads(line) for line in RECORDINGS.read_text(encoding="utf-8").splitlines()
]


@pytest.mark.parametrize("recording", LINES, ids=lambda line: line["question"])
def test_the_context_holds_every_cited_section(base_url: str, recording: dict[str, Any]) -> None:
    question = recording["question"]
    response = httpx.post(f"{base_url}/api/v1/ask", json={"question": question}, timeout=30)
    answer = response.json()
    context = {hit["section_id"] for hit in answer["retrieval"]["hits"] if hit["in_context"]}
    numbers = {n for s in recording["response"]["statements"] for n in s["citations"]}
    sections = dict(enumerate(recording["context_section_ids"], 1))
    assert {sections[n] for n in numbers if n in sections} <= context
    assert answer["answer_status"] == ("abstained" if question == DECLINED else "answered")
    assert answer["removed_statements"] == (question == WITH_INVENTED_CITATION)
