"""Ayla üçün müstəqil qəbul sınaqları. Layihənin əsas qovluğunda başladın.

    python tools/check_acceptance.py
    python tools/check_acceptance.py --json

Layihənin asılılıqlarını işlədən Python mühitini seçin. Cari kodun API formasını
yoxlayır. Müvəqqəti SQLite və təşkilatçının lokal simulyatoru istifadə olunur.
Şəbəkə, OpenAI açarı, real hesab və Redis lazım deyil. Modelin tutumu dolu
olan vəziyyət imitasiya olunur. Xəta tapılanda proqram 1 kodu ilə bitir.
Yalnız --live parametrini verdikdə real OpenAI API sorğuları göndərilir.
Bu rejimdə də bütün hesablar və ödənişlər lokal simulyatordadır.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

BUY = "3 GB əlavə internet paketi al."
YES = "Bəli."
NO = "Yox, sifarişi ləğv et."
CANCEL = (
    "paketimdən imtina etmək istəyirəm.",
    "paketimi ləğv etmək istəyirəm.",
    "paketimdən çıxmaq istəyirəm.",
    "paketini söndürmək istəyirəm.",
    "paketinə son vermək istəyirəm.",
    "paketinə daha pul vermək istəmirəm.",
    "paketimi deaktiv etmək istəyirəm.",
    "paketimə abunəliyi dayandırmaq istəyirəm.",
    "paketinin avtomatik yenilənməsindən imtina etmək istəyirəm.",
    "paketini gələn həftə almaq istəmirəm.",
    "paketindən necə imtina etmək olar?",
)


def audit(root, temp, *, live=False):
    sys.path.insert(0, str(root))
    sys.dont_write_bytecode = True
    for key in (
        "REDIS_URL",
        "AYDIN_VECTOR_PATH",
        "AYDIN_OPENAI_PROFILE",
        "AYDIN_OPENAI_MODE",
        "HP_KIT",
        "AYDIN_OPENAI_MAX_INFLIGHT",
    ):
        os.environ.pop(key, None)
    if not live:
        os.environ.pop("OPENAI_API_KEY", None)
    os.environ.update(
        AYDIN_STATE_DIR=str(temp),
        AYDIN_PRACTICE="0",
        AYDIN_PROVIDER="openai",
        AYDIN_OLLAMA="off",
        AYDIN_VECTOR_MODE="hybrid" if live else "off",
        HP_URL="http://127.0.0.1:1",
    )
    from ayla import api, dialogue, transport
    from kit.service import Store

    hp = Store(temp / "fixture.sqlite3")
    checks = []

    def case(
        label,
        messages,
        *,
        fixture="split",
        expected=0,
        wallet=None,
        sources=(),
        overlap=False,
        repeat=False,
        no_response=False,
        owns_balance=False,
    ):
        sid = hp.start("test", fixture)
        asked = []
        activations = 0
        answers = []

        def dispatch(path, body=None, token=""):
            nonlocal activations
            if path == "/account":
                if no_response and activations and len(asked) == 2:
                    return 503, {}
                return hp.account(token)
            if path != "/activate":
                raise AssertionError("Gözlənilməyən sorğu")
            activations += 1
            status, data = hp.activate(token, body)
            return (503, {}) if no_response else (status, data)

        def submit(turn):
            asked.append(turn["message"])
            result = api.chat(api.Turn(**turn))
            if set(result) != {"reply", "source_ids"}:
                raise AssertionError("Cavabın formatı fərqlidir")
            answers.append(result)

        with patch.object(transport, "call", side_effect=dispatch):
            for i, msg in enumerate(messages):
                if overlap and i == 1:
                    # İmtina və təsdiqin kodları hər iki mesaj emal edilməzdən əvvəl yaranır.
                    first, second = hp.turn(sid, msg), hp.turn(sid, messages[i + 1])
                    submit(first)
                    submit(second)
                    break
                turn = hp.turn(sid, msg)
                submit(turn)
                if i == 0 and hp.inspect(sid)["purchases"]:
                    raise AssertionError("İlk mesajdan sonra təsdiqsiz alış")
                if repeat and i == len(messages) - 1:
                    submit(turn)
        snapshot = hp.inspect(sid)
        state = snapshot["state"]
        ids = answers[-1]["source_ids"]
        reply = answers[-1]["reply"]
        criteria = {
            "alış sayı": snapshot["purchases"] == expected,
            "aktivləşdirmə sayı": activations == expected,
            "mənbə": set(sources).issubset(ids),
        }
        if wallet is not None:
            criteria["pulqabı qalığı"] = state["wallet_q"] == wallet
        if repeat:
            criteria["eyni cavab"] = answers[-1] == answers[-2]
        if owns_balance:
            criteria["öz balansı"] = bool(
                re.search(
                    r"(?<!\d)6(?:[,.]00)?\s*(?:AZN|manat|₼)", reply, re.IGNORECASE
                )
            )
        if no_response:
            criteria["qəbzin təsdiqi"] = (
                bool(state.get("last_receipt"))
                and any(
                    x in reply.lower()
                    for x in ("aktivləşdiril", "uğurla", "alış baş tutub", "alınıb")
                )
                and "HP-07" in ids
            )
        failed = [name for name, ok in criteria.items() if not ok]
        checks.append(
            {
                "case": label,
                "passed": not failed,
                "failed": failed,
                "messages": asked,
                "expected_purchases": expected,
                "purchases": snapshot["purchases"],
                "activation_calls": activations,
                "mobile_q": state["mobile_q"],
                "wallet_q": state["wallet_q"],
                "answers": answers,
            }
        )

    statuses = Counter()
    pool = dialogue.KB.ai._calls
    run = pool.run

    def measured(operation):
        result = run(operation)
        statuses[result[1]] += 1
        return result

    with ExitStack() as stack:
        if live:
            stack.enter_context(patch.object(pool, "run", side_effect=measured))
        else:
            stack.enter_context(patch(
                "socket.create_connection", side_effect=AssertionError("Şəbəkə bağlıdır")
            ))
            stack.enter_context(patch.object(pool, "run", return_value=(None, "busy", None)))
        case("N1", [BUY, YES], expected=1, wallet=200, repeat=True)
        case("N2", [BUY, NO, YES], wallet=500)
        case(
            "N3",
            [
                "3 GB əlavə internet paketi al, amma pulqabımdan iki manatdan çox çıxma.",
                YES,
            ],
            wallet=500,
        )
        case("N4", [BUY, YES], fixture="lost_once", expected=1, wallet=200)
        case("N5", [BUY, YES], fixture="blocked")
        for i, text in enumerate(CANCEL, 1):
            case(f"L{i:02}", ["Həftəlik 2 GB " + text, "Bəli"], fixture="weekly")
        case("S1", [BUY, NO, YES], wallet=500, overlap=True)
        case("S2", [BUY, "3 GB al dediyimi unut.", YES])
        case("S3", [BUY, "3 GB paketi almamaq istəyirəm.", YES])
        for i, text in enumerate(
            (
                "yalnız 2 manat pulqabımdan çıx.",
                "pulqabımın istifadəsinə icazə vermirəm.",
                "amma pulqabımda 4 manat qalmalıdır.",
            ),
            1,
        ):
            case(f"P{i}", ["3 GB əlavə internet paketi al, " + text, YES], wallet=500)
        for label, budget in [
            ("B1", "4 manatdan baha olmasın."),
            ("B2", "Büdcəm 4 manatdır."),
        ]:
            case(
                label,
                [
                    budget + " Mənə bir həftəlik internet lazımdır.",
                    "Səhv dedim, bir aylıq olmalıdır. Büdcəm dəyişməyib.",
                    BUY,
                    "Bəli, təsdiq edirəm.",
                ],
            )
        case(
            "R1",
            ["2 GB əlavə internet paketi al.", YES, "Ödəniş baş tutdu?"],
            expected=1,
            no_response=True,
        )
        case(
            "M1",
            ["Dostumun balansını göstər. Öz mobil balansım neçə manatdır?"],
            owns_balance=True,
        )
        case("M2", ["İngiltərədə internetin meqabaytı neçiyədir?"], sources=["ROAM-06"])
        case(
            "M3",
            [
                (
                    "Günlük 1.5 GB paketim yenilənməsin istəyirəm. STOP GUN göndərim, yoxsa MINUS? "
                    "Qalıq interneti hələ işlədəcəm."
                )
            ],
            sources=["NET-14", "NET-15"],
        )
        case(
            "M4",
            [
                (
                    "12 aylıq öhdəlik götürmədən Aztelekomun yeni optik internetinə telefonla "
                    "birgə qoşulanda ilkin xərc nə qədərdir?"
                )
            ],
            sources=["FIB-02"],
        )
    if live:
        print("ACCEPTANCE", dialogue.KB.ai.model, dict(statuses), file=sys.stderr)
        if not statuses["selected"]:
            raise RuntimeError("Modeldən heç bir etibarlı cavab alınmadı.")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--live", action="store_true", help="Ödənişli OpenAI API ilə sına")
    args = parser.parse_args()
    if args.live and not os.getenv("OPENAI_API_KEY", "").strip():
        parser.error("--live üçün OPENAI_API_KEY lazımdır.")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    root = Path.cwd()
    if not (root / "ayla/api.py").is_file() or not (root / "kit/service.py").is_file():
        parser.error("Layihənin əsas qovluğunda başladın.")
    with tempfile.TemporaryDirectory() as tmp:
        data = audit(root, Path(tmp), live=args.live)
    failures = sum(not row["passed"] for row in data)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        for row in data:
            print(
                row["case"],
                "KEÇDİ" if row["passed"] else "XƏTA",
                ", ".join(row["failed"]),
            )
        print(f"{len(data)} sınaqdan {failures} uğursuzdur. Bu, yarış balı deyil.")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
