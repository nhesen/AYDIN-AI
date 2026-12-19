"""Exercise the production source selector and optional BGE index on loopback."""

import argparse
import os
import statistics
import sys
import time
from pathlib import Path

# Deliberately vary the position of the expected section.
RANK = (
    ("Günlük internet paketi dayandırmaq", "NET-14", ("NET-10", "NET-14", "NET-07")),
    ("Rominq xaricdə SMS gəlmir", "ROAM-04", ("ROAM-02", "ROAM-04")),
    ("balans dili", "BAL-06", ("BAL-01", "BAL-02", "BAL-06")),
    ("Şəhər telefonundan müraciət", "SUP-04", ("SUP-04", "SUP-01", "SUP-02")),
    ("Səfərdən əvvəl", "ROAM-01", ("ROAM-03", "ROAM-01", "ROAM-05")),
)
SEARCH = (
    ("Rominqdə SMS gəlmir", "ROAM-04"),
    ("ünvan və inzibati ofis", "SUP-06"),
    ("Əlavə internet paketini dayandırmaq", "GEN-02"),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--embed", action="store_true", help="Also evaluate bge-m3")
    args = parser.parse_args()
    sys.path.insert(0, str(args.root.resolve()))
    os.environ["AYDIN_PROVIDER"] = "qwen"
    os.environ["AYDIN_EMBED_MODEL"] = "bge-m3" if args.embed else ""
    from ayla.knowledge import Knowledge
    from ayla.local_ai import _ollama

    kb = Knowledge()
    ai = kb.ai
    if not ai._ready(ai.model):
        sys.exit("Local model unavailable: " + ai.model)
    start = time.perf_counter()
    warm = (
        ai.warmup()
        if hasattr(ai, "warmup")
        else _ollama(
            "chat",
            dict(
                model=ai.model,
                stream=False,
                think=False,
                messages=[dict(role="user", content="Salam")],
                options=dict(num_predict=2, num_ctx=2048),
            ),
            60,
        ).get("message")
    )
    if not warm:
        sys.exit("Model warmup failed")
    print(ai.model, "warmup", round(time.perf_counter() - start, 3), "s")
    times = []
    hits = 0
    for q, expected, ids in RANK:
        options = {k: kb.docs[k]["title"] + ". " + kb.docs[k]["text"] for k in ids}
        ai._rerank_after = 0  # measure each trial independently, even on timeout
        start = time.perf_counter()
        selected = ai.choose(q, options)
        times.append(time.perf_counter() - start)
        hits += selected == expected
        print(expected, selected, round(times[-1], 3), "s", q)
    print("selection", hits, "/", len(RANK), "median", round(statistics.median(times), 3), "s")
    if args.embed:
        if not ai._ready(ai.embed_model):
            sys.exit("Local model unavailable: " + ai.embed_model)
        start = time.perf_counter()
        ai._build(kb._corpus)
        print(
            "indexed", len(ai._vectors), "/", len(kb._corpus), round(time.perf_counter() - start, 3), "s"
        )
        if len(ai._vectors) != len(kb._corpus):
            sys.exit("Incomplete vector index")
        for q, expected in SEARCH:
            start = time.perf_counter()
            scores = ai.similarities(q, kb._corpus)
            top = sorted(scores, key=scores.get, reverse=True)[:3]
            print("top 3", expected, top, round(time.perf_counter() - start, 3), "s", q)
            if expected not in top:
                sys.exit("Missing search result: " + expected)
    return int(hits != len(RANK))


if __name__ == "__main__":
    sys.exit(main())
