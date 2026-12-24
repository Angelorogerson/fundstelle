"""The published regulation as sections, read without a database."""

from functools import cache
from pathlib import Path

from fundstelle.adapters.pdf.pypdf_reader import PypdfReader
from fundstelle.domain.chunking import chunk_blocks
from fundstelle.domain.cleaning import clean_pages
from fundstelle.domain.models import Section
from fundstelle.domain.structure import detect_structure

ROOT = Path(__file__).parents[1]


@cache
def rpo_sections() -> tuple[Section, ...]:
    pages = PypdfReader().read_pages(ROOT / "data" / "corpus" / "rpo-2026.pdf")
    blocks = detect_structure(clean_pages(pages)).blocks
    return tuple(chunk_blocks(blocks, "rpo-2026", "RPO", 1200))
