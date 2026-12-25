"""Statements a human rates, as a table for a spreadsheet program (EV-06)."""

import csv
import random
from dataclasses import dataclass
from pathlib import Path

from fundstelle.domain.answer import AnswerStatus
from fundstelle.eval.gold import Split
from fundstelle.eval.judge import Claim, FindSections, evidence
from fundstelle.eval.runner import Run, RunError

SAMPLE_SIZE = 40
SEED = 42
LABELS = {"gedeckt": True, "teilweise": False, "nicht gedeckt": False}
"""Partly covered counts as not covered."""
COLUMNS = (
    "run_id",
    "question_id",
    "question",
    "statement",
    "section_ids",
    "evidence",
    "label",
    "reason",
)


@dataclass(frozen=True)
class HumanLabel:
    question_id: str
    claim: Claim
    supported: bool


def write_sample(run: Run, find_sections: FindSections, path: Path, size: int) -> int:
    """Write the statements of randomly chosen answers. Returns the number of statements."""
    if run.split != Split.DEV:
        raise RunError("Bewertet werden nur Antworten aus dem Entwicklungsteil")
    answered = [
        item
        for item in run.items
        if item.answers and item.answers[0].answer_status is AnswerStatus.ANSWERED
    ]
    if not answered:
        raise RunError("Der Lauf enthält keine beantwortete Frage")
    chosen = random.Random(SEED).sample(answered, min(size, len(answered)))
    rows = [
        {
            "run_id": run.run_id,
            "question_id": item.id,
            "question": item.question,
            "statement": statement.text,
            "section_ids": " ".join(statement.section_ids),
            "evidence": "\n\n".join(
                f"{section.heading_path}\n{section.text}"
                for section in evidence(statement.section_ids, find_sections)
            ),
        }
        for item in sorted(chosen, key=lambda item: item.id)
        for statement in item.answers[0].statements
    ]
    try:
        # "x" protects ratings that already exist. Excel needs the byte order mark for umlauts.
        with path.open("x", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, COLUMNS, delimiter=";", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    except FileExistsError as error:
        raise RunError(f"{path} gibt es schon und wird nicht überschrieben") from error
    except OSError as error:
        raise RunError(f"{path} lässt sich nicht schreiben") from error
    return len(rows)


def load_labels(path: Path) -> list[HumanLabel]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            header = file.readline()
            file.seek(0)
            rows = list(csv.DictReader(file, delimiter=";" if ";" in header else ","))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise RunError(f"{path} ist keine lesbare CSV-Datei in UTF-8") from error
    if not rows or not {"question_id", "statement", "section_ids", "label"} <= rows[0].keys():
        raise RunError(f"{path} enthält keine Bewertungen")
    labels, open_rows = [], []
    for number, row in enumerate(rows, 1):
        supported = LABELS.get(" ".join((row["label"] or "").lower().split()))
        if supported is None:
            open_rows.append(f"{number} ({row['question_id']})")
            continue
        claim = Claim(row["statement"], tuple((row["section_ids"] or "").split()))
        labels.append(HumanLabel(row["question_id"], claim, supported))
    if open_rows:
        raise RunError(
            f"Ohne gültige Bewertung ({', '.join(LABELS)}) sind die Aussagen "
            + ", ".join(open_rows)
        )
    return labels
