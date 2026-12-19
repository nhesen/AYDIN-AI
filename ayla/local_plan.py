"""A bounded local dialogue planner. The model has no tools or account data."""

from __future__ import annotations

import json
import time

from . import local_ai

# One constrained decoding step encodes a task or a public document. The
# constant prefix is also reusable by Ollama on CPU-only machines.
_TASKS = (
    "clarify",
    "my_tariff",
    "my_packs",
    "balance",
    "estimate",
    "offer",
    "compare",
    "support",
    "guard",
    "faq",
    "faq",
    "offer",
    "offer",
    "estimate",
)
_PROMPT = (
    "Classify the final Azerbaijani telecom request. Prior keywords resolve references only. "
    "Return one number:\n0 unclear\n1 my tariff\n2 my data left\n3 balance\n"
    "4 hypothetical cost\n5 buy or recommend data\n6 compare\n7 human operator\n"
    "8 refuse or conditional\n9 new FAQ\n10 continue previous FAQ\n"
    "11 cheapest data\n12 largest data within budget\n13 payment split"
)


def _resolve(n, kb, data):
    """Use a semantic choice to define the scope of public document retrieval."""
    from .payments import PACKS

    intent = _TASKS[n]
    current = data["now"]
    previous = data["previous"][-1:]
    ids = []
    if intent in ("estimate", "offer", "compare"):
        for query in [current, *previous]:
            ids = [p["id"] for p in PACKS if f" {p['gb']} gb " in f" {query} "]
            if ids or intent != "estimate":
                break
    elif intent in ("faq", "support"):
        query = " ".join([*previous, current]) if n == 10 else current
        ids = [code for code, score in kb.search(query, 3) if score > 2 and not code.startswith("HP-")][:1]
    result = {"intent": intent, "refs": ids}
    if n in (11, 12, 13):
        result["preference"] = {11: "min_price", 12: "max_data", 13: "split"}[n]
    return result


def local_plan(kb, data, trace):
    start = time.monotonic()
    ai = kb.ai
    trace["status"] = "unavailable"
    if (
        start < ai._rerank_after
        or ai._indexing
        or not ai._ready(ai.model)
        or not ai._gate.acquire(blocking=False)
    ):
        return None
    try:
        options = []
        if data["previous"]:
            options.append("Prior " + " / ".join(q[-45:] for q in data["previous"][-2:]))
        options.append("Now " + data["now"])
        choices = list(range(len(_TASKS)))
        body = {
            "model": ai.model,
            "stream": False,
            "think": False,
            "format": {"type": "integer", "enum": choices},
            "options": {"temperature": 0, "num_predict": 4, "num_ctx": 2048},
            "messages": [
                {"role": "system", "content": _PROMPT},
                {"role": "user", "content": "\n".join(options)},
            ],
        }
        remaining = 2.35 - (time.monotonic() - start)
        if remaining <= 0:
            return None
        response = local_ai._ollama("chat", body, remaining)
        msg = response.get("message")
        if not isinstance(msg, dict) or response.get("done") is not True:
            if time.monotonic() - start <= 2:
                ai._rerank_after = time.monotonic() + 2
            trace["status"] = "slow" if time.monotonic() - start > 2 else "unavailable"
            return None
        trace["status"] = "invalid"
        n = json.loads(msg.get("content", ""))
        if type(n) is not int or n not in choices:
            return None
        trace["status"] = "planned"
        return _resolve(n, kb, data)
    except (TypeError, ValueError, RecursionError):
        return None
    finally:
        ai._gate.release()
        trace["elapsed_ms"] = round((time.monotonic() - start) * 1000)
