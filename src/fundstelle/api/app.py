"""The HTTP application without pages."""

from fastapi import FastAPI

from fundstelle.services.container import Services


def create_app(services: Services) -> FastAPI:
    """Build the API (08). Routes reach their services through `app.state.services`."""
    app = FastAPI(title="Fundstelle")
    app.state.services = services
    return app
