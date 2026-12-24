"""Read page text with pypdf. Cleaning is a separate step in the domain."""

import hashlib
from pathlib import Path

import pypdf
from pypdf.errors import DependencyError, PyPdfError

from fundstelle.domain.errors import UnreadableDocumentError
from fundstelle.domain.models import PageText


class PypdfReader:
    def read_pages(self, path: Path) -> list[PageText]:
        try:
            reader = pypdf.PdfReader(path)
            if reader.is_encrypted:
                raise UnreadableDocumentError(
                    f"{path.name} ist geschützt. Bitte die ungeschützte Fassung verwenden"
                )
            pages = [
                PageText(number, page.extract_text()) for number, page in enumerate(reader.pages, 1)
            ]
        except DependencyError:
            raise UnreadableDocumentError(
                f"{path.name} ist geschützt. Bitte die ungeschützte Fassung verwenden"
            ) from None
        except (OSError, PyPdfError) as error:
            raise UnreadableDocumentError(f"{path.name} ist nicht lesbar: {error}") from error
        if not any(page.text.strip() for page in pages):
            raise UnreadableDocumentError(f"{path.name} enthält keinen Text, vermutlich ein Scan")
        return pages

    def checksum(self, path: Path) -> str:
        try:
            return hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as error:
            raise UnreadableDocumentError(f"{path.name} ist nicht lesbar: {error}") from error
