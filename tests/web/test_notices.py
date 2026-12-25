"""What the page says about itself has to match the settings (12)."""

import pytest

from fundstelle.config import Settings
from fundstelle.web.notices import beta_notice
from tests.web.stand_ins import Site

CLOUDFLARE = "https://api.cloudflare.com/client/v4/accounts/0/ai/v1"
RECEIVER = "Eigene Fragen werden dafür an {} gesendet."
RECORDINGS = "Fundstelle beantwortet zurzeit nur die Beispielfragen."


def notice(**settings: object) -> str:
    return beta_notice(Settings(_env_file=None, **settings))


@pytest.mark.parametrize(
    ("address", "receiver"),
    [
        (CLOUDFLARE, "Cloudflare"),
        ("https://llm.example.org/v1", "llm.example.org"),
        ("https://cloudflare.com.example.org/v1", "cloudflare.com.example.org"),
    ],
)
def test_the_receiver_of_questions_is_named(address: str, receiver: str) -> None:
    modes = [
        {"llm_mode": "openai_compat"},
        {"llm_mode": "replay", "llm_fallback_mode": "openai_compat"},
    ]
    for mode in modes:
        assert RECEIVER.format(receiver) in notice(**mode, llm_api_base=address)


def test_nobody_is_named_if_nothing_is_sent() -> None:
    assert "gesendet" not in notice(llm_mode="ollama")
    assert "gesendet" not in notice(llm_mode="replay")


def test_recordings_only() -> None:
    assert RECORDINGS in Site(llm_mode="replay").get("/").by_id("controls").text
    assert RECORDINGS not in Site(llm_mode="ollama").get("/").by_id("controls").text


NEWER = "https://www.htwsaar.de/rpo-neu.pdf"


@pytest.mark.parametrize("path", ["/", "/search", "/sections/rpo-2026:§23.1", "/impressum"])
def test_newer_version_is_announced_on_every_page(path: str) -> None:
    page = Site(newer_version_url=NEWER).get(path)
    assert page.by_class("newer-version")[0].one("a").attrs["href"] == NEWER
    assert not Site().get(path).by_class("newer-version")


def test_newer_version_has_to_be_a_web_address() -> None:
    with pytest.raises(ValueError, match="newer_version_url"):
        Settings(_env_file=None, newer_version_url="javascript:alert(1)")
