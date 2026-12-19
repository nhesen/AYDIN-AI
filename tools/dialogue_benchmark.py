"""Run the two HackProp rehearsal suites against the live dialogue planner."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from statistics import mean

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import run
from digicell import openai_api

OUTPUT = run.ROOT / ".runtime"
SUITES = {"challenge": ("H", 99), "fresh": ("B", 96)}
PROFILE = (openai_api.MODEL, openai_api.DEFAULT_TIER, openai_api.DEFAULT_EFFORTS[openai_api.DEFAULT_TIER])
ENV_NAMES = {
    "PATH",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "SYSTEMDRIVE",
    "TEMP",
    "TMP",
    "TMPDIR",
    "USERPROFILE",
    "LOCALAPPDATA",
    "APPDATA",
    "HOME",
    "LANG",
    "LD_LIBRARY_PATH",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
}


def evaluate(suite, key):
    """A fresh process prevents profile, cache, cooldown and service state carrying over."""
    model, tier, effort = PROFILE
    env = {k: v for k, v in os.environ.items() if k.upper() in ENV_NAMES}
    env.update(
        PYTHONUTF8="1",
        DIGICELL_PROVIDER="openai",
        DIGICELL_OPENAI_MODE=tier,
        DIGICELL_OPENAI_PROFILE=f"{model}:{effort}",
        OPENAI_API_KEY=key,
    )
    with tempfile.TemporaryDirectory(dir=OUTPUT) as temp:
        path = Path(temp) / "result.json"
        # Suppress the generic score printed by hard_eval until live coverage is verified.
        subprocess.run(
            [
                sys.executable,
                "-m",
                "tests.hard_eval",
                "--mode",
                "openai",
                "--suite",
                suite,
                "--out",
                str(path),
            ],
            env=env,
            cwd=run.ROOT,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return json.loads(path.read_text("utf-8"))


def summarize(suite, result):
    label, count = SUITES[suite]
    turns = [t for case in result["cases"] for t in case["turns"]]
    if result["suite"] != suite or len(turns) != count or len(result["cases"]) != 40:
        raise ValueError("incomplete suite")
    routed = [t for t in turns if t["routed"]]
    sent = [t for t in routed if t["model_called"]]
    plans = [t for t in sent if t.get("ai_status") in ("planned", "applied")]
    tiers = Counter(t.get("ai_tier") or "bildirilmədi" for t in plans)
    applied = sum(t["ai_status"] == "applied" for t in plans)
    failures = Counter(
        t.get("ai_status") or "naməlum"
        for t in routed
        if t.get("ai_status") not in ("planned", "applied")
    )
    print(
        f"{label} · {count} mesaj · AI-yə yönələn {len(routed)} · sorğu cəhdi {result['calls']} · "
        f"alınmış plan {len(plans)} · cavabı dəyişən plan {applied}"
    )
    print("API rejimləri ·", ", ".join(f"{k} {v}" for k, v in tiers.items()) or "cavab yoxdur")
    print(f"Tam cavab müddəti · p95 {result['p95_ms']:.0f} ms · maksimum {result['max_ms']:.0f} ms")
    if failures:
        print("Plan alınmadı ·", ", ".join(f"{k} {v}" for k, v in failures.items()))
    pending = result["pending_review"]
    if pending:
        print("Yenidən qiymətləndirilməli dialoqlar ·", ", ".join(pending))
    confirmed_plans = (
        result["mode"] == "openai"
        and (result["model"], result["tier"], result["effort"]) == PROFILE
        and len(sent) == result["calls"]
        and len(plans) == tiers[PROFILE[1]] > 0
    )
    verified = confirmed_plans and len(plans) == len(routed)
    # A fallback can produce a correct reply. Keep its system score separate
    # from the strict live result and never infer one without reviewed turns.
    result.pop("hybrid_total", None)
    result.pop("hybrid_points", None)
    if not verified:
        print("Bütün sorğular üçün seçilmiş API rejimində uğurlu cavab təsdiqlənmədi.")
        if confirmed_plans and not pending and "total" in result and "points" in result:
            result["hybrid_total"] = result["total"]
            result["hybrid_points"] = result["points"]
            print(f"AI və yerli qaydalar birlikdə · {result['hybrid_total']:.2f}/50")
    if not verified or pending or "total" not in result:
        result.pop("total", None)
        result.pop("points", None)
    else:
        print(f"Qeyri-rəsmi sınaq balı · {result['total']:.2f}/50")
    output = OUTPUT / f"{label}_openai.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)
    return turns, verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Canlı, ödənişli API sınağını işə sal")
    args = parser.parse_args()
    print(f"{PROFILE[0]} · {PROFILE[1]} · {PROFILE[2]} · 80 dialoq · ən çox 195 ödənişli API sorğusu", flush=True)
    if not args.live:
        print("Canlı sınaq üçün --live əlavə edin.")
        return 0
    try:
        key = run.openai_key()
    except RuntimeError:
        print("OPENAI_API_KEY təyin edin və ya tools/windows/DIALOQ_TEST.cmd ilə gizli daxil edin.")
        return 1
    try:
        OUTPUT.mkdir(exist_ok=True)
        turns, scores = [], []
        success = True
        for suite, (label, _) in SUITES.items():
            print(f"\n{label} dəsti yoxlanır…", flush=True)
            report = evaluate(suite, key)
            batch, verified = summarize(suite, report)
            turns.extend(batch)
            success &= verified
            score = report.get("total", report.get("hybrid_total"))
            if score is not None:
                scores.append(score)
        times = sorted(t["ms"] for t in turns)
        calls = sum(t["model_called"] for t in turns)
        valid = sum(t.get("ai_status") in ("planned", "applied") for t in turns)
        print(
            f"\n{len(turns)} mesaj · {calls} sorğu cəhdi · {valid} AI planı · "
            f"p95 {times[math.ceil(len(times) * 0.95) - 1]:.0f} ms"
        )
        if len(scores) == len(SUITES) and success:
            print(f"İki dəstin qeyri-rəsmi orta balı · {mean(scores):.2f}/50")
        elif len(scores) == len(SUITES):
            print(f"İki dəst üzrə AI və yerli qaydaların qeyri-rəsmi orta balı · {mean(scores):.2f}/50")
        else:
            print("İki dəst üçün tam təsdiqlənmiş orta bal yoxdur.")
        return 0 if success else 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        print("Sınaq tamamlanmadı. Python paketlərini və yerli hesab xidmətini yoxlayın.")
        return 1
    except KeyboardInterrupt:
        print("Sınaq dayandırıldı.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
