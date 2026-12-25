"""Measure memory and time of the embedding model step by step (OP-3).

Run with the limits of the hosting, for example through systemd-run.
"""

import re
import sys
from pathlib import Path
from time import perf_counter

from fundstelle.bootstrap import build_embedder
from fundstelle.config import load_settings
from fundstelle.eval.gold import Split, load_gold


def show(step: str, started: float) -> None:
    status = dict(re.findall(r"(\w+):\s+(\d+) kB", Path("/proc/self/status").read_text()))
    peak, now, own = (int(status[key]) // 1024 for key in ("VmHWM", "VmRSS", "RssAnon"))
    print(
        f"PROBE {step}: peak {peak} MB, now {now} MB, of which not from files {own} MB,"
        f" {perf_counter() - started:.1f} s",
        flush=True,
    )


started = perf_counter()
items = load_gold(Path("data/gold/gold.yaml")).items
questions = [item.question for item in items if item.split is Split.DEV][:20]
embedder = build_embedder(load_settings())
show("start", started)
for part in sys.argv[1:] or ["_vocabulary", "_session"]:
    started = perf_counter()
    getattr(embedder, part)
    show(part, started)
if len(sys.argv) == 1:
    times = []
    for question in questions:
        started = perf_counter()
        embedder.embed_query(question)
        times.append(perf_counter() - started)
    show("20 questions", perf_counter() - sum(times))
    print(f"PROBE per question: median {sorted(times)[10]:.2f} s, slowest {max(times):.2f} s")
