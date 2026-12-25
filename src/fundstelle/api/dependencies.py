"""What routes share."""

from typing import Annotated, cast

from fastapi import Depends, Request

from fundstelle.api.problems import UNSUPPORTED_MEDIA_TYPE, ProblemError
from fundstelle.services.container import Services


async def _services(request: Request) -> Services:
    return cast(Services, request.app.state.services)


async def require_json(request: Request) -> None:
    media_type = request.headers.get("content-type", "").partition(";")[0]
    if media_type.strip().lower() != "application/json":
        raise ProblemError(UNSUPPORTED_MEDIA_TYPE)


ServicesDep = Annotated[Services, Depends(_services)]
