"""Command line interface for the operator."""

from typing import Annotated

import typer
from alembic import command
from alembic.config import Config

from fundstelle import __version__
from fundstelle.config import ConfigurationError, load_settings

app = typer.Typer(help="Fundstelle: Antworten mit Beleg oder gar nicht.", no_args_is_help=True)
db = typer.Typer(help="Datenbank verwalten.", no_args_is_help=True)
app.add_typer(db, name="db")


def _show_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_show_version, is_eager=True, help="Version.")
    ] = False,
) -> None:
    """Shared options."""


@db.command()
def upgrade() -> None:
    """Migrationen ausführen (im Hauptordner des Projekts)."""
    try:
        load_settings()
    except ConfigurationError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from None
    command.upgrade(Config("alembic.ini"), "head")
