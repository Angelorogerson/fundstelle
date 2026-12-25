"""Jinja2 environment of the pages."""

import hashlib
from datetime import date
from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from fundstelle.web.legal import PAGES
from fundstelle.web.views import path_label, section_url

STATIC = Path(__file__).parent / "static"

_REPOSITORY = "https://github.com/Angelorogerson/fundstelle"
_LINKS = {
    "project": f"{_REPOSITORY}#readme",
    "source": _REPOSITORY,
    "evaluation": f"{_REPOSITORY}/blob/main/docs/evaluation.md",
    "search": f"{_REPOSITORY}/blob/main/docs/architecture.md",
    "limits": f"{_REPOSITORY}/blob/main/docs/architecture.md",
}


@cache
def asset(name: str) -> str:
    """Path of a static file; the checksum makes browsers fetch a changed file."""
    digest = hashlib.sha256((STATIC / name).read_bytes()).hexdigest()[:12]
    return f"/static/{name}?v={digest}"


def german_date(value: date) -> str:
    return f"{value:%d.%m.%Y}"


def german_number(value: float | None, digits: int) -> str:
    return "–" if value is None else f"{value:.{digits}f}".replace(".", ",")


def section_label(section_id: str) -> str:
    return path_label(section_id.partition(":")[2])


def render(template: str, **context: object) -> str:
    return _environment().get_template(template).render(context)


@cache
def _environment() -> Environment:
    environment = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    environment.globals |= {"asset": asset, "links": _LINKS, "legal_pages": PAGES}
    environment.filters |= {
        "date": german_date,
        "number": german_number,
        "section_url": section_url,
        "section_label": section_label,
    }
    return environment
