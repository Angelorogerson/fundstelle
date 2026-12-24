"""Shared behaviour of all commands."""

from collections.abc import Iterator
from contextlib import contextmanager

import typer
from sqlalchemy.exc import OperationalError, ProgrammingError

from fundstelle.config import ConfigurationError
from fundstelle.domain.errors import FundstelleError


@contextmanager
def expected_errors() -> Iterator[None]:
    """Turn expected errors into a German message and exit code 1."""
    try:
        yield
    except (FundstelleError, ConfigurationError) as error:
        message = str(error)
    except OperationalError:
        message = "Datenbank nicht erreichbar. Läuft sie, und stimmt FUNDSTELLE_DATABASE_URL?"
    except ProgrammingError:
        message = "Datenbankschema passt nicht. Bitte 'fundstelle db upgrade' ausführen"
    else:
        return
    typer.echo(f"Fehler: {message}", err=True)
    raise typer.Exit(1)
