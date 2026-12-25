"""T-U-58: settings and startup check."""

import re
from pathlib import Path

import pytest

from fundstelle.config import (
    ConfigurationError,
    LlmMode,
    Settings,
    check_startup,
    load_settings,
)

ROOT = Path(__file__).parents[2]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    for name in list(os.environ):
        if name.upper().startswith("FUNDSTELLE_"):
            monkeypatch.delenv(name)


def load(monkeypatch: pytest.MonkeyPatch, **values: str) -> Settings:
    for name, value in values.items():
        monkeypatch.setenv(f"FUNDSTELLE_{name}", value)
    return load_settings(env_file=None)


def test_defaults_without_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = load(monkeypatch)
    assert settings.llm_mode is LlmMode.OLLAMA
    assert settings.llm_daily_limit == 150


def test_unknown_mode_names_variable_and_allowed_values(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigurationError, match="FUNDSTELLE_LLM_MODE.*openai_compat"):
        load(monkeypatch, LLM_MODE="gpt")


def test_rejected_value_is_not_echoed(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ConfigurationError) as caught:
        load(monkeypatch, LLM_DAILY_LIMIT="pasted-by-mistake")
    assert "pasted-by-mistake" not in str(caught.value)


@pytest.mark.parametrize(
    ("values", "missing"),
    [
        ({}, "FUNDSTELLE_OLLAMA_MODEL"),
        ({"LLM_MODE": "openai_compat"}, "FUNDSTELLE_LLM_API_KEY"),
        (
            {"LLM_MODE": "replay", "LLM_FALLBACK_MODE": "openai_compat"},
            "FUNDSTELLE_LLM_API_BASE",
        ),
        ({"LLM_MODE": "fake", "LLM_FALLBACK_MODE": "replay"}, "FUNDSTELLE_LLM_FALLBACK_MODE"),
        ({"LLM_MODE": "replay", "ENV": "production"}, "FUNDSTELLE_RATE_LIMIT_SECRET"),
    ],
)
def test_incomplete_combination_stops_start(
    monkeypatch: pytest.MonkeyPatch, values: dict[str, str], missing: str
) -> None:
    with pytest.raises(ConfigurationError, match=missing):
        check_startup(load(monkeypatch, **values))


@pytest.mark.parametrize(
    ("address", "allowed"),
    [
        ("https://llm.test/v1", True),
        ("HTTPS://llm.test/v1", True),
        ("http://localhost:8080/v1", True),
        ("http://[::1]:8080/v1", True),
        ("http://llm.test/v1", False),
        ("http://localhost.llm.test/v1", False),
        ("http://localhost@llm.test/v1", False),
        ("llm.test/v1", False),
        ("https://", False),
        ("https://[", False),
    ],
)
def test_key_is_only_sent_encrypted(
    monkeypatch: pytest.MonkeyPatch, address: str, allowed: bool
) -> None:
    values = {"LLM_API_BASE": address, "LLM_API_MODEL": "m", "LLM_API_KEY": "k"}
    settings = load(monkeypatch, LLM_MODE="openai_compat", **values)
    if allowed:
        check_startup(settings)
    else:
        with pytest.raises(ConfigurationError, match="LLM_API_BASE muss mit https://"):
            check_startup(settings)


@pytest.mark.parametrize("mode", ["fake", "replay"])
def test_modes_without_external_service_start(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    check_startup(load(monkeypatch, LLM_MODE=mode))


def test_example_file_lists_every_setting_with_its_default() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    names = re.findall(r"^FUNDSTELLE_(\w+)=", text, re.MULTILINE)
    assert sorted(names) == sorted(name.upper() for name in Settings.model_fields)
    from_file = Settings(_env_file=ROOT / ".env.example")
    assert from_file == Settings(_env_file=None)
