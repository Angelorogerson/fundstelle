"""One request to a language model over HTTP; failures become domain errors (FR-AN-05).

The errors name neither the request nor the response body, and the original exception is
suppressed: httpx may quote a header in it, and with it the API key.
"""

from collections.abc import Mapping
from typing import Any

import httpx

from fundstelle.domain.errors import (
    ModelTimeoutError,
    ModelUnavailableError,
    QuotaExhaustedError,
)


def send(client: httpx.Client, path: str, body: Mapping[str, object]) -> httpx.Response:
    try:
        return client.post(path, json=body)
    except httpx.TimeoutException:
        raise _timeout() from None
    except httpx.HTTPError:
        raise ModelUnavailableError("Das Sprachmodell ist nicht erreichbar") from None


def decoded(response: httpx.Response) -> Any:
    """JSON body of a successful response."""
    status = response.status_code
    if status == httpx.codes.TOO_MANY_REQUESTS:
        raise QuotaExhaustedError("Der Anbieter des Sprachmodells nimmt keine Anfragen mehr an")
    if status == httpx.codes.REQUEST_TIMEOUT:
        raise _timeout()
    if not response.is_success:
        raise ModelUnavailableError(f"Das Sprachmodell meldet HTTP {status}")
    try:
        return response.json()
    except ValueError:
        raise unexpected_format() from None


def unexpected_format() -> ModelUnavailableError:
    return ModelUnavailableError("Das Sprachmodell antwortet in einem unbekannten Format")


def token_count(value: object) -> int | None:
    return value if isinstance(value, int) else None


def _timeout() -> ModelTimeoutError:
    return ModelTimeoutError("Das Sprachmodell hat nicht rechtzeitig geantwortet")
