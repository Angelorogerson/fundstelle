"""The sentence above the question that says where a question goes (12)."""

from urllib.parse import urlsplit

from fundstelle.config import LlmMode, Settings

_BETA = "Öffentliche Beta."
_BY_AI = "Antworten erzeugt eine KI aus der Prüfungsordnung."
_NO_PERSONAL_DATA = "Gib keine persönlichen Daten ein."


def beta_notice(settings: Settings) -> str:
    """Depends on the settings, because the privacy notice promises that it is true."""
    modes = {settings.llm_mode, settings.llm_fallback_mode} - {None}
    if modes == {LlmMode.REPLAY}:
        return (
            f"{_BETA} Fundstelle beantwortet zurzeit nur die Beispielfragen. Zu eigenen Fragen"
            f" zeigt es die passenden Stellen der Prüfungsordnung. {_NO_PERSONAL_DATA}"
        )
    if LlmMode.OPENAI_COMPAT in modes:
        receiver = _receiver(settings.llm_api_base)
        return (
            f"{_BETA} {_BY_AI} Eigene Fragen werden dafür an {receiver} gesendet."
            f" {_NO_PERSONAL_DATA}"
        )
    return f"{_BETA} {_BY_AI} {_NO_PERSONAL_DATA}"


def _receiver(address: str) -> str:
    host = urlsplit(address).hostname or "einen anderen Dienst"
    return "Cloudflare" if host.endswith(".cloudflare.com") else host
