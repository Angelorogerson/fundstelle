"""What the address of a request may and may not do: host header, redirects, static files."""

import pytest

from tests.web.stand_ins import Site

FORGED = {
    "Host": "evil.example",
    "X-Forwarded-Host": "evil.example",
    "Forwarded": "host=evil.example",
}


@pytest.mark.parametrize(
    "path",
    [
        "/search/?q=Frist",
        "/static",
        "/health/",
        "/impressum/",
        "/datenschutz/",
        "/api/v1/documents/",
        "/api/v1/sections/x%2F",
    ],
)
def test_no_redirect_to_a_forged_host(path: str) -> None:
    """The framework would send `/search/` to `http://<Host header>/search`."""
    response = Site().client.get(path, headers=FORGED, follow_redirects=False)
    assert response.status_code == 404
    assert "location" not in response.headers


@pytest.mark.parametrize("path", ["/", "/nothing", "/search?q=Frist", "/api/v1/topics", "/health"])
def test_forged_host_is_never_repeated(path: str) -> None:
    response = Site().client.get(path, headers=FORGED)
    assert "evil.example" not in response.text
    assert "evil.example" not in str(response.headers)


@pytest.mark.parametrize(
    "path",
    [
        "/static/../templating.py",
        "/static/%2e%2e/templating.py",
        "/static/..%2ftemplating.py",
        "/static/..%5ctemplating.py",
        "/static/vendor/..%2f..%2f..%2froutes.py",
        "/static/%2fetc/passwd",
        "/static/C:%5cWindows%5cwin.ini",
        "/static/app.js%00.css",
        "/static/%ff",
        "/static/" + "a" * 5000,
        "/static/vendor",
    ],
)
def test_nothing_outside_the_static_files_is_served(path: str) -> None:
    response = Site().client.get(path)
    assert response.status_code == 404
    assert "import" not in response.text


@pytest.mark.parametrize("path", ["/search%0A?q=Frist", "/search%00?q=Frist", "//search?q=Frist"])
def test_no_second_address_avoids_the_rate_limit(path: str) -> None:
    """The limit compares the exact path, so no other spelling may reach the search."""
    site = Site()
    assert site.client.request("GET", f"http://testserver{path}").status_code == 404
    assert site.client.head("/search?q=Frist").status_code == 405
    assert site.searched.calls == []


def test_very_long_address() -> None:
    response = Site().client.get("/sections/" + "%C2%A7" * 9000)
    assert response.status_code == 404
    assert "§" * 100 not in response.text
