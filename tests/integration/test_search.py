"""T-I-04 and T-S-08: German full-text search on a real database."""

from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from typer.testing import CliRunner

from fundstelle.adapters.db.lexical import SqlLexicalSearch, temporary_search
from fundstelle.adapters.db.repository import SqlDocumentRepository
from fundstelle.cli import app
from fundstelle.domain.chunking import chunk_naively, plain_text
from fundstelle.eval.runner import load_run
from tests.corpus import ROOT, rpo_sections
from tests.integration.test_ingest import REQUEST, service

type Search = Callable[..., SqlLexicalSearch]


@pytest.fixture
def lexical(engine: Engine) -> Search:
    service(SqlDocumentRepository(engine)).ingest(REQUEST)
    return lambda match_any=True: SqlLexicalSearch(engine, match_any=match_any)


def ids(search: SqlLexicalSearch, query: str) -> list[str]:
    return [hit.section_id for hit in search.search(query, 20)]


def named(search: SqlLexicalSearch, path: str) -> list[str]:
    return [hit.section_id for hit in search.sections_for_reference(path)]


def test_other_word_forms_are_found(lexical: Search) -> None:  # T-I-04
    [first, *_] = lexical().search("Studiengang", 20)
    assert first.rank == 1
    assert 0 < first.score < 1
    assert "spo-2024:§3a" in ids(lexical(), "mögliche Freiversuche")


def test_all_words_or_any_word(lexical: Search) -> None:
    question = "Freiversuch Bibliothek"
    assert ids(lexical(match_any=False), question) == []
    assert ids(lexical(), question) == ["spo-2024:§3a"]


@pytest.mark.parametrize("query", ["", "und der die", "???", "Zebrastreifen"])
def test_nothing_found_is_an_empty_list(lexical: Search, query: str) -> None:  # T-I-04
    assert lexical().search(query, 20) == []
    assert lexical(match_any=False).search(query, 20) == []


@pytest.mark.parametrize(
    "query", ["'; DROP TABLE sections; --", "a & | ! <-> (", "\\' OR 1=1", '"offen', "%_"]
)
def test_input_is_never_part_of_the_statement(
    engine: Engine, lexical: Search, query: str
) -> None:  # T-S-08
    lexical().search(query, 20)
    lexical(match_any=False).search(query, 20)
    assert lexical().sections_for_reference(query) == []
    with engine.connect() as connection:
        assert connection.scalar(text("select count(*) from sections")) == 9


def test_references(lexical: Search) -> None:
    search = lexical()
    assert named(search, "§3") == [
        "spo-2024:§3.1",
        "spo-2024:§3.2~1",
        "spo-2024:§3.2~2",
    ]
    assert named(search, "§3.2") == ["spo-2024:§3.2~1", "spo-2024:§3.2~2"]
    assert search.sections_for_reference("§99") == []


def test_inactive_documents_are_not_searched(engine: Engine, lexical: Search) -> None:
    with engine.begin() as connection:
        connection.execute(text("update documents set is_active = false"))
    assert ids(lexical(), "Freiversuch") == []
    assert lexical().sections_for_reference("§3") == []


def test_comparison_does_not_touch_stored_sections(engine: Engine, lexical: Search) -> None:
    chunks = chunk_naively(plain_text(rpo_sections()), "rpo-2026")
    with temporary_search(engine, chunks, match_any=True) as naive:
        assert naive.search("Nachteilsausgleich", 5)[0].section_id.startswith("rpo-2026:naive~")
    assert ids(lexical(), "Härtefall") == ["spo-2024:§3.2~2"]


def test_commands(engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("FUNDSTELLE_EMBEDDING_BACKEND", "fake")
    runner = CliRunner()
    options = ["--doc-key", "rpo-2026", "--title", "RPO", "--short-title", "RPO"]
    options += ["--version-label", "V", "--valid-from", "2026-10-01"]
    assert runner.invoke(app, ["ingest", "data/corpus/rpo-2026.pdf", *options]).exit_code == 0
    checked = runner.invoke(app, ["gold", "check"])
    assert checked.exit_code == 0, checked.output
    unindexed = runner.invoke(app, ["search", "Was steht in § 15?"])
    assert unindexed.exit_code == 1
    assert "fundstelle index" in unindexed.output
    assert runner.invoke(app, ["index"]).output.startswith("138 Abschnitte")
    assert runner.invoke(app, ["index"]).output.startswith("0 Abschnitte")
    found = runner.invoke(app, ["search", "Was steht in § 15?", "--limit", "3"]).output
    assert sorted(line.split(" | ")[1] for line in found.splitlines()) == [
        "rpo-2026:§15.1",
        "rpo-2026:§15.2",
        "rpo-2026:§15.3",
    ]
    for chunker in ("structure", "naive"):
        out = tmp_path / chunker
        result = runner.invoke(app, ["eval", "run", "--chunker", chunker, "--out", str(out)])
        assert result.exit_code == 0, result.output
        [path] = out.iterdir()
        run = load_run(path)
        assert len(run.items) == 66
        assert (run.retriever, run.embedding_model) == ("hybrid", "fake")
