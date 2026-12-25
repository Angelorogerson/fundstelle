"""The HTTP application without pages.

Contract with `web.routes.install`, which adds the pages afterwards:

- `app.state.services` holds the `Services`.
- Middleware of this package sets `request.state.request_id`, adds the security headers
  and limits the rate of all routes that search or call the model. These include the
  pages `POST /ask` and `GET /search`.
- Error handlers of this package answer with problem details. For a path outside `/api/`
  they call `app.state.html_error(request, status, title, detail)` instead, if the pages
  have set it, so that a person never sees JSON or a raw error.
"""

from fastapi import FastAPI

from fundstelle.services.container import Services


def create_app(services: Services) -> FastAPI:
    """Build the API (08). Routes reach their services through `app.state.services`."""
    app = FastAPI(title="Fundstelle")
    app.state.services = services
    return app
