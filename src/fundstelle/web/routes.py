"""Pages and fragments (09).

Paths: `GET /`, `POST /ask` (form fields `question` and optionally `topic`; a fragment
for HTMX, a whole page without JavaScript), `GET /search`, `GET /sections/{section_id}`
and static files below `/static`. The contract with the API is in `api.app`.
"""

from fastapi import FastAPI


def install(app: FastAPI) -> None:
    """Add pages and static files to the application built by `api.app.create_app`."""
