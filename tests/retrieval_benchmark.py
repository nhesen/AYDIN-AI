"""Compare evidence coverage and optional live API dialogue quality on public FAQs."""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from ayla import vector_store as vs
from ayla.dialogue_ai import project, respond
from ayla.knowledge import Knowledge
from ayla.openai_api import observe_selection
from tests.load_chat import timings
from tests.test_payments import account

QUESTIONS = Path(__file__).with_name("retrieval_holdout.json")


def retrieval(rows, kb, matrix):
    if len(rows) != len(matrix):
        raise ValueError("Missing query vectors")
    results = {}
    hits = {"bm25_rules": Counter(), "dense": Counter(), "hybrid": Counter()}
    for case, row in zip(rows, matrix):
        clean = project(case["q"], kb)
        assert clean
        targets = set(case["sources"])
        with patch.object(vs, "embed", return_value=[row]):
            choices = {
                "bm25_rules": kb.public_lexical(clean),
                "dense": [k for k, _ in kb.vectors.nearest(row)],
                "hybrid": kb.evidence(clean),
            }
        for mode, ids in choices.items():
            for limit in (1, 3):
                hits[mode][f"top{limit}"] += int(bool(targets.intersection(ids[:limit])))
    results.update(n=len(rows), coverage=hits)
    return results


def dialogue(rows, mode):
    from ayla import dialogue as d

    # A fresh index and a fresh query cache for every variant.
    with patch.dict(os.environ, AYDIN_PROVIDER="openai", AYDIN_VECTOR_BACKEND="file", AYDIN_VECTOR_MODE=mode):
        kb = Knowledge()

    def run(item):
        i, case = item
        turn = dict(session_id=f"synthetic-{i}", request_id="one", message=case["q"])
        started = time.monotonic()
        with observe_selection() as trace:
            result = respond(turn, account(), {}, trace)
        ok = bool(set(case["sources"]).intersection(result["source_ids"]))
        return time.monotonic() - started, trace.get("status"), ok

    with patch.object(d, "KB", kb), ThreadPoolExecutor(4) as pool:
        samples = list(pool.map(run, enumerate(rows)))
    return dict(
        mode=mode,
        n=len(rows),
        source_hits=sum(ok for _, _, ok in samples),
        outcomes=Counter(status for _, status, _ in samples),
        ms=timings([s for s, _, _ in samples]),
    )


def main():
    import numpy as np

    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true", help="Paid OpenAI comparison on 36 public FAQs")
    parser.add_argument("--queries", type=Path, help="Preview retrieval offline with matching query vectors")
    args = parser.parse_args()
    if not args.live and not args.queries:
        parser.error("Choose --queries or --live")
    rows = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    with patch.dict(os.environ, AYDIN_PROVIDER="openai", AYDIN_VECTOR_BACKEND="file", AYDIN_VECTOR_MODE="hybrid"):
        kb = Knowledge()
    if args.queries:
        matrix = np.load(args.queries, allow_pickle=False)
    else:
        matrix = vs.embed([project(r["q"], kb) for r in rows], timeout=30)
    print("EVAL retrieval", json.dumps(retrieval(rows, kb, matrix)), flush=True)
    if args.live:
        for mode in ("off", "hybrid"):
            result = dialogue(rows, mode)
            print("EVAL dialogue", json.dumps(result), flush=True)
            if any(code in result["outcomes"] for code in ("key", "access", "limit")):
                raise SystemExit("Provider unavailable")


if __name__ == "__main__":
    main()
