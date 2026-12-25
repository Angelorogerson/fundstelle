"""Show what the search finds for every example question of the start page.

No model is asked. Needs a filled database: `uv run python tools/check_examples.py`.
"""

from fundstelle.bootstrap import build_catalog, build_repository, build_search_service
from fundstelle.config import load_settings
from fundstelle.domain.abstention import Thresholds, should_abstain, signals_of
from fundstelle.domain.context import select_context
from fundstelle.domain.hints import covers
from fundstelle.domain.models import Retriever

SHOWN_HITS = 10


def main() -> None:
    settings = load_settings()
    search, documents = build_search_service(settings), build_repository(settings)
    thresholds = Thresholds(settings.abstain_min_cos, settings.abstain_min_lex)
    missed = abstained = total = 0
    print("| Thema | Frage | Rang | Kontext | Enthaltung | Signale | Kontextabschnitte |")
    print("|---|---|---|---|---|---|---|")
    for topic in build_catalog(settings).topics():
        wanted = topic.section_paths
        for question in topic.examples:
            hits = search.search(question, Retriever.HYBRID)
            found = {s.section_id: s for s in documents.get_sections([h.section_id for h in hits])}
            sections = [found[hit.section_id] for hit in hits if hit.section_id in found]
            context = select_context(
                sections[:SHOWN_HITS], settings.context_n, settings.context_max_chars
            )
            paths = [item.section.section_id for item in context]
            ranks = [
                rank
                for rank, section in enumerate(sections, 1)
                if _matches(section.section_id, wanted)
            ]
            signals = signals_of(hits)
            silent = should_abstain(signals, thresholds)
            reached = any(_matches(path, wanted) for path in paths)
            total, missed, abstained = total + 1, missed + (not reached), abstained + silent
            print(
                f"| {topic.key} | {question} | {ranks[0] if ranks else '-'} |"
                f" {'ja' if reached else 'NEIN'} | {'JA' if silent else 'nein'} | {signals} |"
                f" {', '.join(paths)} |"
            )
    print(f"\n{total} Fragen, {missed} ohne Abschnitt des Themas, {abstained} mit Enthaltung")


def _matches(section_id: str, wanted: tuple[str, ...]) -> bool:
    return any(covers(path, section_id) for path in wanted)


if __name__ == "__main__":
    main()
