"""Measure memory and time of the embedding model with 20 questions (OP-3)."""

import re
from pathlib import Path
from time import perf_counter

from fundstelle.bootstrap import build_embedder
from fundstelle.config import load_settings
from fundstelle.eval.gold import Split, load_gold


def peak_mb() -> int:
    status = Path("/proc/self/status").read_text()
    return int(re.findall(r"VmHWM:\s+(\d+)", status)[0]) // 1024


items = load_gold(Path("data/gold/gold.yaml")).items
questions = [item.question for item in items if item.split is Split.DEV][:20]
print(f"PROBE before loading: {peak_mb()} MB", flush=True)
embedder = build_embedder(load_settings())
started = perf_counter()
embedder.embed_query(questions[0])
print(f"PROBE loading and first question: {perf_counter() - started:.1f} s", flush=True)
times = []
for question in questions:
    started = perf_counter()
    embedder.embed_query(question)
    times.append(perf_counter() - started)
times.sort()
print(f"PROBE per question: median {times[10]:.2f} s, slowest {times[-1]:.2f} s")
print(f"PROBE peak: {peak_mb()} MB")
