from typer.testing import CliRunner

from fundstelle import __version__
from fundstelle.cli import app


def test_help_runs() -> None:
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "Fundstelle" in result.output


def test_version() -> None:
    assert CliRunner().invoke(app, ["--version"]).output.strip() == __version__
