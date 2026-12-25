"""Static files are served from the application itself."""

import hashlib
import re

from fundstelle.web.templating import STATIC
from tests.web.stand_ins import Site


def test_page_loads_its_files() -> None:
    site = Site()
    page = site.get("/")
    addresses = [link.attrs["href"] for link in page.all("link")]
    addresses += [script.attrs["src"] for script in page.all("script")]
    assert len(addresses) == 4
    for address in addresses:
        assert re.search(r"\?v=[0-9a-f]{12}$", address)
        assert site.client.get(address).status_code == 200


def test_stylesheet_loads_nothing() -> None:
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "url(" not in css
    assert "@import" not in css
    assert "@font-face" not in css


def test_vendored_file_is_the_documented_one() -> None:
    digest = hashlib.sha256((STATIC / "vendor" / "htmx.min.js").read_bytes()).hexdigest()
    assert digest in (STATIC / "vendor" / "README.md").read_text(encoding="utf-8")
