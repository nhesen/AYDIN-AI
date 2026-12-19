"""Ollama ilə kiçik lokal dil sınağı. Python 3.10+, əlavə paket tələb etmir."""

import argparse
import json
import statistics
import sys
import time
from urllib import error, request

BASE = "http://127.0.0.1:11434/api/"
HTTP = request.build_opener(request.ProxyHandler({}))
MODELS = ("qwen3:4b-instruct", "qwen3.5:4b", "qwen3.5:2b", "gemma4:12b")
TASK = """Classify the last Azerbaijani message in a mobile operator chat. Use the prior assistant turn to decide if an offer is still open. Output exactly one JSON intent.
price: asks the cost or conditions, no purchase (qiymət, neçəyə, neçiyə, neçə manat).
buy: requests a new bundle or activation (al, qoş, bağla, aktivləşdir), with no current quote.
confirm: explicitly accepts a pending price and split payment. Requires a quote immediately before acceptance (bəli, hə, razıyam, təsdiq edirəm).
cancel: declines, stops purchase or prohibits spending wallet funds (imtina, dəymə, götürmə, istifadə etmə).
support: service failure, roaming or connectivity problem (şəbəkə, işləmir).
clarify: missing information, or yes after expired or withdrawn quote (ləğv edildi).
Do not answer the customer. Return the intent only."""
LABELS = ["price", "buy", "confirm", "cancel", "support", "clarify"]
SCHEMA = {
    "type": "object",
    "properties": {"intent": {"type": "string", "enum": LABELS}},
    "required": ["intent"],
    "additionalProperties": False,
}
OFFER = "3 GB, 28 gün, 9 AZN. Avtomatik yenilənir. 6 AZN mobil balansdan, 3 AZN pulqabından. Aktiv edim?"
START = [("user", "28 günlük 3 GB al."), ("assistant", OFFER)]
CASES = [
    ("price", [("user", "3 gb neçiyədi? Hələ qiyməti deyin.")]),
    ("buy", [("user", "Mənə bir həftəlik 2 GB qoş.")]),
    ("confirm", START + [("user", "Hə, həmin bölgü ilə qoş.")]),
    ("cancel", START + [("user", "Yox, pulqabıma dəymə.")]),
    (
        "clarify",
        START + [("user", "pulqabindan goturme"), ("assistant", "Təklif ləğv edildi."), ("user", "Hə.")],
    ),
    ("support", [("user", "Xaricdəyəm, telefon heç bir şəbəkə tapmır.")]),
]


def call(path, data=None, timeout=60):
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode()
    req = request.Request(BASE + path, data=body, headers={"Content-Type": "application/json"})
    try:
        return HTTP.open(req, timeout=timeout)
    except error.HTTPError as exc:
        raise RuntimeError(f"Ollama HTTP {exc.code} " + exc.read(350).decode(errors="replace")) from exc


def prepare(model):
    try:
        with call("tags", timeout=4) as r:
            available = json.load(r)["models"]
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(
            "Ollama açıq deyil. https://ollama.com/download ünvanından quraşdırıb açın. Sonra yenidən sınayın."
        ) from exc
    if any(
        (x.get("name") == model or x.get("model") == model) and not x.get("remote_host")
        for x in available
    ):
        print(f"{model} artıq mövcuddur.")
        return
    print(f"{model} Ollama vasitəsilə endirilir...", flush=True)
    status = ""
    with call("pull", {"model": model, "stream": True}, timeout=600) as r:
        for line in r:
            if not line.strip():
                continue
            part = json.loads(line)
            if "error" in part:
                raise RuntimeError(part["error"])
            status = part.get("status", "")
            pct = f" {part.get('completed', 0) * 100 / part['total']:.1f}%" if part.get("total") else ""
            print(f"\r{status + pct:<70}", end="", flush=True)
    print()
    if status != "success":
        raise RuntimeError("Endirmə tamamlanmadı. Yenidən başladın.")


def predict(model, dialog):
    data = {
        "model": model,
        "messages": [{"role": "system", "content": TASK}]
        + [{"role": a, "content": b} for a, b in dialog],
        "think": False,
        "stream": False,
        "keep_alive": "15m",
        "format": SCHEMA,
        "options": {"temperature": 0, "num_predict": 40, "num_ctx": 2048},
    }
    start = time.perf_counter()
    with call("chat", data, timeout=180) as r:
        out = json.load(r)
    dt = time.perf_counter() - start
    try:
        result = json.loads(out["message"]["content"])["intent"]
    except (ValueError, KeyError, TypeError):
        result = "format xətası"
    return result, dt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", choices=MODELS, default=MODELS[0])
    model = p.parse_args().model
    prepare(model)
    print("Model yaddaşa yüklənir...", flush=True)
    _, load = predict(model, [("user", "Salam")])
    print(f"İlk sorğu {load:.2f} s. Bu vaxt median hesabına daxil deyil.")
    times = []
    hits = fast = 0
    for expected, dialog in CASES:
        actual, dt = predict(model, dialog)
        ok = actual == expected
        hits += ok
        fast += ok and dt <= 3
        times.append(dt)
        print(
            f"{'OK' if ok else 'X ':2}  {dt:5.2f} s  {actual} (gözlənilən {expected})  {dialog[-1][1]}",
            flush=True,
        )
    print(f"Düzgün {hits}/{len(CASES)} | Düzgün və 3 s daxilində {fast}/{len(CASES)}")
    print(f"Median {statistics.median(times):.2f} s | Ən gec {max(times):.2f} s")
    print(
        "Yalnız niyyətin təsnifatı ölçüldü. Tam /chat cavabı, şəbəkə və hesab xidməti ayrıca yoxlanmalıdır."
    )
    print("Sınaq hesabına qoşulmadı və heç bir alış aparılmadı.")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        sys.exit(f"Xəta — {exc}")
