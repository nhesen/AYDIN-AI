"""DigiCell üçün açıq FAQ bölmələrinin seçimini müqayisə et. Standart əməliyyat ödənişsiz plandır."""

from __future__ import annotations

import argparse
import http.client
import json
import math
import os
import statistics
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run
from digicell.openai_api import CHAT_LIMIT, _body, _parse, _used_tier
from digicell.openai_api import MEASURED_PROFILES as PROFILES

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ".runtime"
QUICK = (2, 13, 19, 27)
TIMEOUT = 12
LABELS = {
    "ok": "ölçüldü",
    "tier_missing": "rejim məlum deyil",
    "tier_mismatch": "başqa rejim",
    "timeout": "vaxt bitdi",
    "network": "bağlantı xətası",
    "invalid": "cavab oxunmadı",
    "auth": "açar qəbul edilmədi",
    "limit": "API limiti",
    "access": "icazə yoxdur",
    "unsupported": "sorğu qəbul edilmədi",
    "http": "HTTP xətası",
    "skipped": "buraxıldı",
}


def questions(full):
    """Read only the fixed test file and public excerpts. Validate everything before billing."""
    docs = {}
    for name in ("core", "optional"):
        path = ROOT / "kit" / "kb" / "jsonl" / (name + ".jsonl")
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                row = json.loads(line)
                docs[row["source_id"]] = row["title"] + ". " + row["text"]
    cases = json.loads((ROOT / "tests/model_faq.json").read_text(encoding="utf-8"))
    if not isinstance(cases, list) or len(cases) != 32:
        raise ValueError
    result = []
    for expected, case in enumerate(cases, 1):
        ids, answer, keywords = case["choices"], case["answer"], case["keywords"]
        if not (
            type(case["id"]) is int
            and case["id"] == expected
            and isinstance(keywords, str)
            and keywords.strip()
            and isinstance(ids, list)
            and 1 <= len(ids) <= 4
            and len(set(ids)) == len(ids)
            and all(code in docs and not code.startswith("HP-") for code in ids)
            and type(answer) is int
            and 0 <= answer <= len(ids)
        ):
            raise ValueError
        if full or expected in QUICK:
            result.append({**case, "excerpts": [docs[code] for code in ids]})
    return result


def request(key, profile, case):
    """One attempt without a cache, redirects, provider fallback or raw API output."""
    model, tier, effort = profile
    body = _body(case["keywords"], case["excerpts"], tier, model, effort)
    conn = None
    try:
        conn = http.client.HTTPSConnection("api.openai.com", timeout=TIMEOUT)
        conn.request(
            "POST",
            "/v1/responses",
            json.dumps(body, ensure_ascii=False).encode(),
            {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            status = {
                400: "unsupported",
                401: "auth",
                403: "access",
                404: "access",
                408: "timeout",
                429: "limit",
                504: "timeout",
            }.get(response.status, "http")
            return status, None, None
        raw = response.read(65537)
        if len(raw) > 65536:
            return "invalid", None, None
        data = json.loads(raw)
        used = _used_tier(data)
        choice = _parse(data, len(case["choices"]))
        if choice is None:
            return "invalid", None, used
        if not used:
            return "tier_missing", choice, None
        return ("ok" if used == tier else "tier_mismatch"), choice, used
    except TimeoutError:
        return "timeout", None, None
    except (ValueError, RecursionError):
        return "invalid", None, None
    except (OSError, http.client.HTTPException):
        return "network", None, None
    finally:
        if conn is not None:
            conn.close()


def summarize(samples, count):
    rows = []
    for i, (model, tier, effort) in enumerate(PROFILES):
        group = [v for v in samples if v["profile"] == i]
        eligible = [v for v in group if v["status"] == "ok"]
        timings = sorted(v["ms"] for v in eligible)
        correct = sum(v["correct"] for v in eligible)
        timely = sum(v["correct"] and v["ms"] <= CHAT_LIMIT * 1000 for v in eligible)
        errors = Counter(v["status"] for v in group if v["status"] != "ok")
        if len(group) < count:
            errors["skipped"] = count - len(group)
        rows.append(
            dict(
                profile=i,
                model=model,
                tier=tier,
                effort=effort,
                rank=None,
                attempts=len(group),
                valid=len(eligible),
                correct=correct,
                correct_pct=round(100 * correct / count, 2),
                on_time_correct=timely,
                on_time_pct=round(100 * timely / count, 2),
                late=sum(ms > CHAT_LIMIT * 1000 for ms in timings),
                timeouts=errors["timeout"],
                p50_ms=statistics.median(timings) if timings else None,
                p95_ms=timings[math.ceil(len(timings) * 0.95) - 1] if timings else None,
                actual_tiers=dict(Counter(v["actual_tier"] for v in group if v["actual_tier"])),
                errors=dict(errors),
            )
        )

    # Only complete runs with a confirmed target tier are comparable.
    def order(r):
        return (-r["on_time_correct"], -r["correct"], r["p95_ms"], r["p50_ms"])

    ranked = sorted((r for r in rows if r["valid"] == count), key=order)
    for pos, row in enumerate(ranked, 1):
        row["rank"] = (
            ranked[pos - 2]["rank"] if pos > 1 and order(ranked[pos - 2]) == order(row) else pos
        )
    return ranked + [r for r in rows if r["rank"] is None]


def compare(cases, key):
    samples, blocked = [], set()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    stop = None
    try:
        for j, case in enumerate(cases):
            # Every case is held constant for a round. Rotate the first profile across rounds.
            for k in range(len(PROFILES)):
                i = (k + 5 * j) % len(PROFILES)
                if i in blocked:
                    continue
                profile = PROFILES[i]
                start = time.perf_counter_ns()
                status, choice, used = request(key, profile, case)
                ms = (time.perf_counter_ns() - start) / 1_000_000
                samples.append(
                    dict(
                        profile=i,
                        case=case["id"],
                        expected=case["answer"],
                        choice=choice,
                        ms=ms,
                        actual_tier=used,
                        status=status,
                        correct=status == "ok" and choice == case["answer"],
                    )
                )
                print(
                    f"{len(samples):3} · #{case['id']} · {' / '.join(profile)} · {ms:.0f} ms · {LABELS[status]}",
                    flush=True,
                )
                if status in {"auth", "limit"}:
                    stop = status
                    break
                if status in {"unsupported", "access", "tier_missing", "tier_mismatch"}:
                    blocked.add(i)
            if stop:
                break
    except KeyboardInterrupt:
        stop = "interrupted"
    return dict(
        started_utc=started,
        questions=[v["id"] for v in cases],
        chat_limit_s=CHAT_LIMIT,
        socket_timeout_s=TIMEOUT,
        planned=len(cases) * len(PROFILES),
        attempted=len(samples),
        stop=stop,
        profiles=summarize(samples, len(cases)),
        samples=samples,
    )


def html_report(report):
    n = len(report["questions"])
    limit = str(report["chat_limit_s"]).replace(".", ",")
    rows = []

    def ms(value):
        return "—" if value is None else f"{value:.0f}"

    for r in report["profiles"]:
        actual = ", ".join(f"{k} × {v}" for k, v in r["actual_tiers"].items()) or "—"
        note = ", ".join(f"{LABELS[k]} × {v}" for k, v in r["errors"].items())
        rows.append(f"""<tr><td>{r["rank"] or "—"}</td>
<td><b>{escape(r["model"])}</b><small>{r["effort"]} · {r["tier"]}</small></td>
<td>{escape(actual)}<small class="err">{escape(note)}</small></td>
<td>{r["valid"]}/{n}</td><td>{r["correct"]}/{n} · {r["correct_pct"]:g}%</td>
<td><strong>{r["on_time_pct"]:g}%</strong><meter min="0" max="{n}" value="{r["on_time_correct"]}"></meter></td>
<td>{ms(r["p50_ms"])}</td><td>{ms(r["p95_ms"])}</td><td>{r["late"]}</td><td>{r["timeouts"]}</td></tr>""")
    winners = [r for r in report["profiles"] if r["rank"] == 1]
    top = " · ".join(f"{r['model']} ({r['effort']})" for r in winners)
    heading = f"İlk yer — {top}" if top else "Sıralama üçün tam nəticə yoxdur"
    return f"""<!doctype html><html lang="az"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>DigiCell · Mənbə seçimi</title>
<style>
*{{box-sizing:border-box}}body{{background:#100b1d;color:#f7f4ff;font:15px/1.5 system-ui;margin:auto;padding:4vw;max-width:1550px}}
h1{{font-size:clamp(22px,3vw,38px);line-height:1.2}}header,strong{{color:#71efd4}}p,small{{color:#c3b8d8}}
section{{overflow:auto;background:#211736;border:1px solid #44345f;border-radius:14px}}
table{{width:100%;border-collapse:collapse;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
td,th{{padding:12px;border-bottom:1px solid #44345f}}th{{background:#39255b;text-align:inherit}}
td:nth-child(2),td:nth-child(3),th:nth-child(2),th:nth-child(3){{text-align:left}}
small,meter{{display:block}}meter{{width:100%;accent-color:#71efd4}}.err{{color:#ffc285}}
</style><header>DigiCell · Mənbə seçimi · {escape(report["started_utc"])}</header>
<h1>{escape(heading)}</h1>
<p>{n} sual · {len(report["profiles"])} seçim · {report["attempted"]}/{report["planned"]} sorğu</p>
<section><table><thead><tr><th>Yer</th><th>Model, səviyyə və rejim</th><th>API-nin bildirdiyi rejim</th>
<th>Etibarlı</th><th>Düzgün</th><th>≤ {limit} s düzgün</th><th>P50, ms</th><th>P95, ms</th>
<th>Gecikmə</th><th>Vaxt bitdi</th></tr></thead><tbody>{"".join(rows)}</tbody></table></section>
<p>Yalnız bütün suallara istənilən rejimdə etibarlı cavab verən seçimlər sıralanır.
Əvvəl {limit} saniyədə düzgün cavabların sayı, sonra ümumi düzgün cavabların sayı müqayisə edilir.
Bərabərlikdə daha aşağı P95 və sonra P50 üstünlük qazanır.</p>
<p>Faizlər hər model üçün {n} planlaşdırılmış suala görə hesablanır. Uyğun mənbə olmayanda 0 düzgün seçimdir.
P50 medianı, P95 isə vaxtların artan sırasındakı 95-ci persentili göstərir.
Gecikmə {limit} saniyəni aşan etibarlı cavabdır. Bağlantı üçün vaxt həddi {TIMEOUT} saniyədir.
Bu sınaq yalnız mənbə seçimini ölçür. Kiçik nümunədə nəticələr dəyişə bilər.</p></html>"""


def save(report, full):
    OUTPUT.mkdir(parents=True, exist_ok=True)
    name = "compare_openai_full" if full else "compare_openai"
    page = OUTPUT / (name + ".html")
    page.with_suffix(".json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    page.write_text(html_report(report), encoding="utf-8")
    return page


def measured_winner():
    """Recalculate from confirmed, measured FAQ trials. Do not trust a saved ranking."""
    for full in (True, False):
        path = OUTPUT / ("compare_openai_full.json" if full else "compare_openai.json")
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text("utf-8"))
            cases = {q["id"]: q for q in questions(full)}
            if (
                data["stop"] is not None
                or data["questions"] != list(cases)
                or data["chat_limit_s"] != CHAT_LIMIT
            ):
                continue
            samples = data["samples"]
            if not isinstance(samples, list) or len(samples) > len(PROFILES) * len(cases):
                continue
            pairs = set()
            checked = []
            for entry in samples:
                i, n, elapsed = entry["profile"], entry["case"], entry["ms"]
                if not (
                    type(i) is int
                    and 0 <= i < len(PROFILES)
                    and type(n) is int
                    and n in cases
                    and (i, n) not in pairs
                    and type(elapsed) in (float, int)
                    and math.isfinite(elapsed)
                    and elapsed >= 0
                ):
                    raise ValueError
                pairs.add((i, n))
                if entry["status"] == "ok":
                    if (
                        entry["actual_tier"] != PROFILES[i][1]
                        or type(entry["choice"]) is not int
                        or not 0 <= entry["choice"] <= len(cases[n]["choices"])
                    ):
                        raise ValueError
                    checked.append(dict(entry, correct=entry["choice"] == cases[n]["answer"]))
            rows = summarize(checked, len(cases))
            if rows[0]["rank"] == 1 and rows[0]["on_time_correct"] > 0:
                return PROFILES[rows[0]["profile"]]
        except (OSError, KeyError, IndexError, ValueError, TypeError, OverflowError):
            continue
    raise RuntimeError("Uyğun canlı ölçmə yoxdur. Əvvəl tools/windows/MODEL_TEST.cmd ilə müqayisə aparın.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--live", action="store_true", help="Ödənişli API sorğularını göndər")
    parser.add_argument("--full", action="store_true", help="32 sualın hamısını seç")
    parser.add_argument("--no-browser", action="store_true", help="Hesabatı avtomatik açma")
    args = parser.parse_args(argv)
    try:
        cases = questions(args.full)
    except (OSError, ValueError, KeyError, TypeError):
        print("FAQ sınaq dəstini və açıq mənbə fayllarını yoxlayın.", file=sys.stderr)
        return 1
    print(
        f"{len(cases)} sual × {len(PROFILES)} seçim · ən çox {len(cases) * len(PROFILES)} ödənişli sorğu"
    )
    for profile in PROFILES:
        print(" · ".join(profile))
    if not args.live:
        print("Sorğu göndərilmədi. Ödənişli sınaq üçün --live əlavə edin.")
        return 0
    try:
        key = run.openai_key()
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError
    except (RuntimeError, ValueError, OSError, KeyboardInterrupt):
        print("OPENAI_API_KEY dəyərini yoxlayın.", file=sys.stderr)
        return 1
    with run.temporary_environment(OPENAI_API_KEY=None):
        report = compare(cases, key)
        try:
            page = save(report, args.full)
        except OSError:
            print("Nəticələri .runtime qovluğunda saxlamaq alınmadı.", file=sys.stderr)
            return 1
        print("Hesabat · .runtime/" + page.name + " · .runtime/" + page.with_suffix(".json").name)
        if os.name == "nt" and not args.no_browser:
            try:
                os.startfile(str(page))
            except OSError:
                print("HTML hesabatını .runtime qovluğundan açın.")
    if report["stop"] == "interrupted":
        return 130
    return 0 if any(row["rank"] for row in report["profiles"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
