"""Show which sections the model would get for every example question of the start page.

A stand-in replaces the model. Needs a filled database:
`uv run python tools/check_examples.py`. Fails if an example misses its life situation.
"""

import sys

from fundstelle.adapters.llm.fake import FakeLanguageModel
from fundstelle.bootstrap import build_ask_service, build_catalog
from fundstelle.config import load_settings
from fundstelle.domain.hints import covers
from fundstelle.services.recording import CapturingLanguageModel


def main() -> int:
    settings = load_settings()
    model = CapturingLanguageModel(FakeLanguageModel())
    service = build_ask_service(settings, language_model=model)
    total = missed = 0
    print("| Lebenslage | Frage | passt | Abschnitte für das Modell |")
    print("|---|---|---|---|")
    for topic in build_catalog(settings).topics():
        for question in topic.examples:
            model.last = None
            service.ask(question, topic=topic.key)
            sections: tuple[str, ...] = model.last[0].context_section_ids if model.last else ()
            fits = any(covers(path, name) for path in topic.section_paths for name in sections)
            total, missed = total + 1, missed + (not fits)
            shown = ", ".join(sections) or "Enthaltung ohne Modell"
            print(f"| {topic.key} | {question} | {'ja' if fits else 'NEIN'} | {shown} |")
    print(f"\n{total} Beispielfragen, {missed} ohne Abschnitt ihrer Lebenslage")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
