"""Read source files."""

from pathlib import Path
from typing import Protocol

from fundstelle.domain.models import PageText


class PdfReader(Protocol):
    def read_pages(self, path: Path) -> list[PageText]: ...

    def checksum(self, path: Path) -> str: ...
