"""No text makes a regular expression slow (T-S-04).

Python cannot stop a search that has begun, and one request blocks a worker thread.
"""

import importlib
import pkgutil
import re
from time import perf_counter

import pytest

import fundstelle.domain

MODULES = [
    *(
        f"fundstelle.domain.{module.name}"
        for module in pkgutil.iter_modules(fundstelle.domain.__path__)
    ),
    "fundstelle.web.views",
]
PATTERNS = {
    f"{module.rpartition('.')[2]}.{name}": value
    for module in MODULES
    for name, value in vars(importlib.import_module(module)).items()
    if isinstance(value, re.Pattern)
}
STARTS = ("", "§ 1", " A")
REPEATED = (" ", ".", "…", "… ", ". ", "?!", "§", "§ 1 ", "Abs. 1 ", ", 1", "und 1 ")
REPEATED += ("a", "A", "Aa", "g", "Gesetz", "des ", "des A", "1", "1.", "1 ", "I", "-", "ein ", "_")
LENGTH = 800
"""More than the longest question (500) and than any line of the documents."""


@pytest.mark.parametrize("name", sorted(PATTERNS))
def test_hostile_text_is_searched_quickly(name: str) -> None:
    slowest = 0.0
    for start in STARTS:
        for repeated in REPEATED:
            text = start + (repeated * LENGTH)[:LENGTH] + "x"
            started = perf_counter()
            PATTERNS[name].search(text)
            slowest = max(slowest, perf_counter() - started)
    assert slowest < 1


def test_all_patterns_are_found() -> None:
    assert {"cleaning._TOC_ENTRY", "references._OTHER_LAW", "views._PATH"} <= PATTERNS.keys()
