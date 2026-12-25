"""Requests that another website makes the browser of a visitor send.

There are no accounts and no cookies, so they can change nothing. But every question to the
page may cost a call of the daily quota, and the strangers' addresses avoid the rate limit.
"""

import pytest

from tests.web.stand_ins import HTMX, QUESTION, Site

FOREIGN = {"Origin": "https://evil.example", "Sec-Fetch-Site": "cross-site"}


@pytest.mark.parametrize("headers", [FOREIGN, FOREIGN | HTMX])
def test_question_from_another_site_is_not_asked(headers: dict[str, str]) -> None:
    site = Site()
    page = site.ask(status=403, headers=headers)
    assert "Diese Frage hat eine andere Website abgeschickt." in page.text
    assert QUESTION not in page.text
    assert site.asked.calls == []


@pytest.mark.parametrize("origin", ["same-origin", "same-site", "none", None])
def test_own_questions_are_asked(origin: str | None) -> None:
    """Old browsers and programs do not send the header."""
    site = Site()
    site.ask(headers={"Sec-Fetch-Site": origin} if origin else {})
    assert len(site.asked.calls) == 1


@pytest.mark.parametrize("path", ["/search?q=Frist", "/sections/rpo-2026:%C2%A723.1", "/"])
def test_links_from_other_sites_work(path: str) -> None:
    Site().get(path, headers=FOREIGN)


@pytest.mark.parametrize(
    "content_type", ["text/plain", "application/x-www-form-urlencoded", "multipart/form-data"]
)
def test_api_refuses_what_a_form_can_send(content_type: str) -> None:
    """JSON needs a permission of the service first, which it never gives."""
    site = Site()
    body = f'{{"question": "{QUESTION}"}}'.encode()
    headers = FOREIGN | {"Content-Type": content_type}
    response = site.client.post("/api/v1/ask", content=body, headers=headers)
    assert response.status_code == 415
    asking = {
        "Origin": "https://evil.example",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    }
    preflight = site.client.options("/api/v1/ask", headers=asking)
    assert preflight.status_code == 405
    for answer in (response, preflight):
        assert not [name for name in answer.headers if name.startswith("access-control-")]
    assert site.asked.calls == []
