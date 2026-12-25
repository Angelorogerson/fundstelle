"""Commands `fundstelle eval` for answers, with stand-ins for database and model."""

import csv
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from click.testing import Result
from typer.testing import CliRunner

from fundstelle.cli import app
from fundstelle.domain.models import Retriever, SearchHit
from fundstelle.eval import commands
from fundstelle.eval.gold import GoldItem
from fundstelle.eval.runner import load_run
from tests.corpus import ROOT
from tests.unit.test_answer_runs import (
    ABSTAINED,
    GOOD,
    HITS,
    ITEMS,
    PERFECT,
    replies,
    unanswerable,
)
from tests.unit.test_judge import ScriptedModel, find_sections


class Search:
    """Unanswerable questions have weak signals, all others strong ones."""

    def search(self, question: str, retriever: Retriever = Retriever.HYBRID) -> list[SearchHit]:
        weak = "Semesterbeitrag" in question or "Fall 205" in question
        cosine, lexical = (0.78, 0.0) if weak else (0.9, 0.2)
        return [
            SearchHit(section_id, rank, 0.03, lexical_score=lexical, cosine=cosine)
            for rank, section_id in enumerate(HITS, 1)
        ]


@pytest.fixture
def gold_file(tmp_path: Path) -> Path:
    items: Sequence[GoldItem] = [*ITEMS, unanswerable(299, split="test")]
    path = tmp_path / "gold.yaml"
    content = {
        "version": 1,
        "corpus": ["rpo-2026"],
        "items": [item.model_dump(mode="json") for item in items],
    }
    path.write_text(yaml.safe_dump(content, allow_unicode=True), encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def stand_ins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("FUNDSTELLE_LLM_MODE", "fake")
    replacements: dict[str, Any] = {
        "require_index": None,
        "build_embedder": SimpleNamespace(model_name="e5"),
        "build_search_service": Search(),
        "build_repository": SimpleNamespace(get_sections=find_sections),
        "build_language_model": ScriptedModel("zweimal"),
    }
    for name, value in replacements.items():
        monkeypatch.setattr(commands, name, lambda settings, value=value: value)


def serve(monkeypatch: pytest.MonkeyPatch, *passes: list[Any]) -> None:
    service = SimpleNamespace(ask=replies(*passes))
    monkeypatch.setattr(commands, "build_ask_service", lambda settings: service)


def invoke(*arguments: object) -> Result:
    return CliRunner().invoke(app, ["eval", *map(str, arguments)])


def measured(monkeypatch: pytest.MonkeyPatch, gold_file: Path, *options: object) -> Path:
    serve(monkeypatch, PERFECT, [GOOD, GOOD, GOOD, ABSTAINED, GOOD, ABSTAINED])
    out = gold_file.parent / "runs"
    arguments = ["run", "--with-answers", "--repeats", 2, "--file", gold_file, "--out", out]
    result = invoke(*arguments, *options)
    assert result.exit_code == 0, result.output
    assert "false_answer_rate: 0.25 (0.0 bis 0.5)" in result.output
    [path] = out.iterdir()
    return path


def test_run_with_answers(monkeypatch: pytest.MonkeyPatch, gold_file: Path) -> None:
    path = measured(monkeypatch, gold_file, "--label", "x")
    assert path.stem.endswith("_hybrid_dev_answers_x")
    run = load_run(path)
    assert (run.with_answers, run.repeats, len(run.items)) == (True, 2, 6)
    assert run.llm == {"mode": "fake", "model": "m-1", "temperature": 0, "seed": 42}
    assert run.prompt_version == "answer_v1"
    assert {"context_n", "abstain_min_cos", "abstain_min_lex", "rrf_k"} <= run.config.keys()


def test_run_of_the_search_keeps_its_form(gold_file: Path) -> None:
    out = gold_file.parent / "runs"
    result = invoke("run", "--file", gold_file, "--out", out)
    assert result.exit_code == 0, result.output
    [path] = out.iterdir()
    assert path.stem.endswith("_hybrid_dev")
    text = path.read_text(encoding="utf-8")
    assert not any(name in text for name in ('"llm"', '"spread"', '"answers"', '"context_n"'))


@pytest.mark.parametrize(
    "options",
    [
        ["--with-answers", "--retriever", "lexical"],
        ["--with-answers", "--chunker", "naive"],
        ["--repeats", "3"],
    ],
)
def test_options_that_do_not_fit(gold_file: Path, options: list[str]) -> None:
    result = invoke("run", *options, "--file", gold_file, "--out", gold_file.parent / "runs")
    assert result.exit_code == 1
    assert "--with-answers" in result.output or "Antworten gibt es nur" in result.output


def test_reports(monkeypatch: pytest.MonkeyPatch, gold_file: Path) -> None:
    path = measured(monkeypatch, gold_file)
    page = gold_file.parent / "report.html"
    assert invoke("report", path, "--format", "html", "--out", page).exit_code == 0
    text = page.read_text(encoding="utf-8")
    assert text.startswith("<!doctype html>")
    assert "Prüfung nicht bestanden" in text
    assert "**Antworten**" in invoke("report", path).output


def test_calibration(gold_file: Path) -> None:
    result = invoke("calibrate", "--file", gold_file)
    assert result.exit_code == 0, result.output
    assert "q-299" not in result.output
    assert "FUNDSTELLE_ABSTAIN_MIN_COS=0.79 FUNDSTELLE_ABSTAIN_MIN_LEX=0.01" in result.output
    assert "Richtig enthalten: 2 von 2, falsch enthalten: 0 von 4" in result.output


def test_calibration_refuses_the_test_split(gold_file: Path) -> None:
    result = invoke("calibrate", "--split", "test", "--file", gold_file)
    assert result.exit_code == 1
    assert "nur auf dem Entwicklungsteil" in result.output


def test_sample_and_judge(monkeypatch: pytest.MonkeyPatch, gold_file: Path) -> None:
    path = measured(monkeypatch, gold_file)
    labels = gold_file.parent / "labels.csv"
    assert "8 Aussagen" in invoke("sample", path, "--out", labels).output
    with labels.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    for row in rows:
        row["label"] = "gedeckt" if "zweimal" in row["statement"] else "teilweise"
    rows[0]["label"] = "nicht gedeckt"
    with labels.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, rows[0].keys(), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    result = invoke("judge", path, "--human-labels", labels)
    assert result.exit_code == 0, result.output
    assert "Übereinstimmung: 0.88, Kappa: 0.750" in result.output
    assert "abweichend, q-201: Du darfst zweimal wiederholen. | Grund" in result.output
    assert "Anteil gedeckter Aussagen: 0.50 von 8" in result.output
    judgement = load_run(path).judge
    assert judgement is not None
    assert (judgement.supported_share, judgement.sample_size) == (0.5, 8)
    assert "Anteil gedeckter Aussagen: 0,50" in invoke("report", path).output


def test_judge_needs_answers(gold_file: Path) -> None:
    stored = next(iter(sorted((ROOT / "eval" / "runs").glob("*.json"))))
    result = invoke("judge", stored, "--human-labels", gold_file)
    assert result.exit_code == 1
    assert "enthält keine Antworten" in result.output
