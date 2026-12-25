"""Imprint, privacy notice and terms of use, written as Markdown in `data/legal`.

A text is a draft as long as it says so in its first line or a placeholder such as
`<Name>` is open. Name, address and e-mail come from the settings, so that they never
become part of the public history of the repository.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from markdown_it import MarkdownIt

from fundstelle.config import ConfigurationError, Environment, Settings

PAGES = {
    "impressum": "Impressum",
    "datenschutz": "Datenschutz",
    "nutzungshinweise": "Nutzungshinweise",
}
_FOLDER = Path("data/legal")
_DRAFT = "Entwurf"
_INTERNAL = "**Vor der Freigabe zu klären"
_PLACEHOLDER = re.compile(r"`<([^<>`]+)>`")
_BOLD_LINE = re.compile(r"^\*\*(.+)\*\*$", re.MULTILINE)
# Without raw HTML, so that a text cannot bring its own scripts or styles.
_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")
# A wide table scrolls sideways. The keyboard can do that only if the box takes the focus.
_TABLE_BOX = '<div class="table-box" role="group" aria-label="Tabelle" tabindex="0"><table>'


@dataclass(frozen=True)
class LegalPage:
    html: str
    is_draft: bool
    placeholders: tuple[str, ...]


def legal_page(name: str, settings: Settings) -> LegalPage:
    text = (_FOLDER / f"{name}.md").read_text(encoding="utf-8")
    is_draft = text.startswith(_DRAFT)
    if is_draft:
        text = text.partition("\n")[2].partition(_INTERNAL)[0]
    operator = {
        "Name": settings.operator_name,
        "Anschrift": settings.operator_address,
        "E-Mail": settings.operator_email and f"<{settings.operator_email}>",
    }
    text = _PLACEHOLDER.sub(lambda found: operator.get(found[1]) or found[0], text)
    placeholders = tuple(dict.fromkeys(_PLACEHOLDER.findall(text)))
    # The texts mark a heading as a bold line. The page needs real headings.
    title, *sections = _BOLD_LINE.split(text.strip())[1:]
    lines = [f"## {title}", sections[0]]
    for heading, body in zip(sections[1::2], sections[2::2], strict=True):
        lines += [f"### {heading}", body]
    html = _MARKDOWN.render("\n\n".join(lines))
    html = html.replace("<table>", _TABLE_BOX).replace("</table>", "</table></div>")
    return LegalPage(html, is_draft, placeholders)


def check_legal_pages(settings: Settings) -> None:
    """Refuse to start in production with a text nobody has approved."""
    if settings.env is not Environment.PRODUCTION:
        return
    problems = []
    for name in PAGES:
        page = legal_page(name, settings)
        if page.is_draft:
            problems.append(f"{name}.md ist noch ein Entwurf")
        elif page.placeholders:
            problems.append(f"in {name}.md fehlt: {', '.join(page.placeholders)}")
    if problems:
        raise ConfigurationError("Rechtstexte nicht freigegeben. " + "; ".join(problems))
