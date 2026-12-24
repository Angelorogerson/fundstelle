"""The PDF reader with the fixture, and the published corpus without a database."""

import hashlib
import json
from pathlib import Path

import pytest

from fundstelle.adapters.pdf.pypdf_reader import PypdfReader
from fundstelle.domain.chunking import chunk_blocks
from fundstelle.domain.cleaning import clean_pages
from fundstelle.domain.errors import UnreadableDocumentError
from fundstelle.domain.ingest_report import build_report
from fundstelle.domain.structure import detect_structure
from tests.fixtures.make_pdf import SOURCE, TARGET, make_pdf

ROOT = Path(__file__).parents[2]
SNAPSHOT = ROOT / "tests" / "fixtures" / "rpo-2026.sections.json"


def test_fixture_matches_its_source() -> None:
    assert TARGET.read_bytes() == make_pdf(SOURCE.read_text(encoding="utf-8"))


def test_reader_returns_text_per_page() -> None:
    pages = PypdfReader().read_pages(TARGET)
    assert [page.number for page in pages] == [1, 2, 3, 4]
    assert "§ 3a Freiversuch" in pages[2].text


@pytest.mark.parametrize("content", [b"no pdf", make_pdf("")])
def test_unreadable_file(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "file.pdf"
    path.write_bytes(content)
    with pytest.raises(UnreadableDocumentError):
        PypdfReader().read_pages(path)


def test_published_regulation_keeps_its_sections() -> None:
    """Ids are used by the gold standard: a change here needs a deliberate new snapshot."""
    pages = PypdfReader().read_pages(ROOT / "data" / "corpus" / "rpo-2026.pdf")
    structure = detect_structure(clean_pages(pages))
    sections = chunk_blocks(structure.blocks, "rpo-2026", "RPO", 1200)
    report = build_report(len(pages), structure, sections, 1200)
    assert (report.errors, report.warnings) == ((), ())
    assert structure.section_numbers == tuple(f"§{n}" for n in range(1, 34))
    actual = {s.section_id: hashlib.sha256(s.text.encode()).hexdigest()[:16] for s in sections}
    assert actual == json.loads(SNAPSHOT.read_text(encoding="utf-8"))
