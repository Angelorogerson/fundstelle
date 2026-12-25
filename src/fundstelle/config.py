"""Settings from environment variables with the prefix FUNDSTELLE_.

Loading validates single values. `check_startup` additionally rejects incomplete
combinations and is called by everything that needs the language model. Commands that
do not need it, such as migrations, work without a model.
"""

from enum import StrEnum
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, HttpUrl, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PREFIX = "FUNDSTELLE_"


class ConfigurationError(Exception):
    """Invalid configuration. The message is German and names the variable."""


class Environment(StrEnum):
    LOCAL = "local"
    CI = "ci"
    STAGING = "staging"
    PRODUCTION = "production"


class EmbeddingBackend(StrEnum):
    ONNX = "onnx"
    FAKE = "fake"


class LexicalMatch(StrEnum):
    ALL = "all"
    ANY = "any"


class LlmMode(StrEnum):
    OLLAMA = "ollama"
    FAKE = "fake"
    REPLAY = "replay"
    OPENAI_COMPAT = "openai_compat"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=PREFIX, env_file=".env", env_file_encoding="utf-8", env_ignore_empty=True
    )

    env: Environment = Environment.LOCAL
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://fundstelle:fundstelle@localhost:5432/fundstelle"
    )

    embedding_backend: EmbeddingBackend = EmbeddingBackend.ONNX
    embedding_model: str = "intfloat/multilingual-e5-small"

    chunk_max_chars: int = Field(default=1200, gt=0)
    lexical_match: LexicalMatch = LexicalMatch.ANY
    k_lexical: int = Field(default=20, gt=0)
    k_vector: int = Field(default=20, gt=0)
    rrf_k: int = Field(default=60, gt=0)
    rrf_weight_lexical: float = Field(default=0.5, ge=0)
    rrf_weight_vector: float = Field(default=1.0, ge=0)
    context_n: int = Field(default=6, gt=0)
    context_max_chars: int = Field(default=6000, gt=0)
    # Measured with the default embedding model only (ADR-0008)
    abstain_min_cos: float = 0.88
    abstain_min_lex: float = 0.01

    llm_mode: LlmMode = LlmMode.OLLAMA
    llm_fallback_mode: LlmMode | None = None
    llm_timeout_s: float = Field(default=60, gt=0)
    prompt_version: str = "answer_v1"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = ""
    llm_api_base: str = ""
    llm_api_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    llm_daily_limit: int = Field(default=150, ge=0)
    replay_file: Path = Path("data/recordings/demo.jsonl")

    examples_file: Path = Path("data/examples.yaml")
    topics_file: Path = Path("data/topics.yaml")
    terms_file: Path = Path("data/terms.yaml")
    contacts_file: Path = Path("data/contacts.yaml")

    rate_limit_per_min: int = Field(default=10, gt=0)
    rate_limit_secret: SecretStr = SecretStr("")
    blocked_sections: str = ""
    min_question_chars: int = Field(default=8, gt=0)
    max_question_chars: int = Field(default=500, gt=0)
    # Shown in the imprint and the privacy notice; not in the repository, because it is public
    operator_name: str = ""
    operator_address: str = ""
    operator_email: str = ""
    # Shows a warning on every page until the new version has been ingested
    newer_version_url: HttpUrl | None = None

    log_level: str = "INFO"
    query_log_retention_days: int = Field(default=30, gt=0)
    sentry_dsn: SecretStr = SecretStr("")
    # Read by `fundstelle db app-role` only, never by the running service
    app_role_password: SecretStr = SecretStr("")

    @model_validator(mode="after")
    def _question_bounds(self) -> Self:
        if self.min_question_chars > self.max_question_chars:
            raise ValueError("MIN_QUESTION_CHARS ist größer als MAX_QUESTION_CHARS")
        return self


def load_settings(env_file: str | None = ".env") -> Settings:
    """Read settings; raise ConfigurationError without echoing the rejected values."""
    try:
        return Settings(_env_file=env_file)
    except ValidationError as error:
        problems = []
        for item in error.errors(include_input=False, include_url=False):
            name = PREFIX + str(item["loc"][0]).upper() if item["loc"] else "Einstellungen"
            expected = item.get("ctx", {}).get("expected")
            problems.append(f"{name}: erlaubt sind {expected}" if expected else f"{name}: ungültig")
        raise ConfigurationError("Ungültige Konfiguration. " + "; ".join(problems)) from None


def _keeps_the_key_private(address: str) -> bool:
    """The key goes to this address: encrypted, or without leaving this computer."""
    try:
        url = urlsplit(address)
        local = url.hostname in {"localhost", "127.0.0.1", "::1"}
    except ValueError:
        return False
    return bool(url.hostname) and (url.scheme == "https" or (url.scheme == "http" and local))


def check_startup(settings: Settings) -> None:
    """Reject incomplete combinations before the application starts (AK-13.1)."""
    problems: list[str] = []
    modes = {settings.llm_mode}
    if settings.llm_fallback_mode is not None:
        modes.add(settings.llm_fallback_mode)
        if settings.llm_mode is not LlmMode.REPLAY:
            problems.append("FUNDSTELLE_LLM_FALLBACK_MODE ist nur bei LLM_MODE=replay erlaubt")
        elif settings.llm_fallback_mode is LlmMode.REPLAY:
            problems.append("FUNDSTELLE_LLM_FALLBACK_MODE darf nicht replay sein")
    if LlmMode.OLLAMA in modes and not settings.ollama_model:
        problems.append("FUNDSTELLE_OLLAMA_MODEL fehlt")
    if LlmMode.OPENAI_COMPAT in modes:
        required = {
            "LLM_API_BASE": settings.llm_api_base,
            "LLM_API_MODEL": settings.llm_api_model,
            "LLM_API_KEY": settings.llm_api_key.get_secret_value(),
        }
        problems += [f"{PREFIX}{name} fehlt" for name, value in required.items() if not value]
        if settings.llm_api_base and not _keeps_the_key_private(settings.llm_api_base):
            problems.append(f"{PREFIX}LLM_API_BASE muss mit https:// beginnen")
    public = settings.env in {Environment.STAGING, Environment.PRODUCTION}
    if public and not settings.rate_limit_secret.get_secret_value():
        problems.append("FUNDSTELLE_RATE_LIMIT_SECRET fehlt")
    if problems:
        raise ConfigurationError("Unvollständige Konfiguration. " + "; ".join(problems))
