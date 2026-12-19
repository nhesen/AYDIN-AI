"""Check payment language independently of the account transport."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from digicell.constraints import consent, limits, matches_offer, no_wallet
from digicell.dialogue import KB, respond
from digicell.knowledge import normalize
from digicell.payments import PACKS


def offer(gb, mobile, active=0):
    pack = next(p for p in PACKS if p["gb"] == gb)
    return dict(pack, mobile=mobile, wallet=pack["price"] - mobile, snapshot={"packs": [{}] * active})


class PaymentLanguage(unittest.TestCase):
    def test_ceiling_and_source(self):
        for raw, total, wallet in (
            ("Pulqabımdan iki manata qədər xərcləyə bilərsən.", None, 200),
            ("Pulqabıdan 2 AZN-ə kimi götür.", None, 200),
            ("Wallet-dən 2,99 ₼-ə qədər istifadə et.", None, 299),
            ("Pul qabımdan 2 manat 5 qəpiyə kimi çıx.", None, 205),
            ("0 manata qədər pulqabımdan tut.", None, 0),
            ("Pulqabımdan 1,75 AZN xərclə.", None, 175),
            ("8,99 AZN-ə kimi.", 899, None),
            ("10 manata qədər, pulqabımdan 199 qəpiyə qədər.", 1000, 199),
            ("Büdcəm 9 AZN, 2 manata kimi pulqabımdan götür.", 900, 200),
            ("Büdcəm 8 manat, pulqabımdan istifadə et.", 800, None),
            ("Maksimum 3 GB, 28 günə qədər", None, None),
            ("Pulqabımda 2 manat var.", None, None),
            ("9 manatlıq 3 GB paketi qoş.", None, None),
        ):
            with self.subTest(raw=raw):
                self.assertEqual(limits(normalize(raw)), (total, wallet))
                self.assertFalse(no_wallet(normalize(raw)))

    def test_context_must_match_the_live_offer(self):
        for raw, correct, other in (
            ("Bəli, 3 GB paketini 9 manata aktiv et.", offer(3, 600), offer(6, 600)),
            ("Hə, 28 günlük 6GB-ı 12,00 AZN-ə qoş.", offer(6, 1200), offer(3, 900)),
            ("Bəli, son dediyiniz həftəliyi təsdiq edirəm.", offer(2, 400), offer(3, 900)),
            ("Hə, bu şərtlərlə ikinci paketi qoş.", offer(6, 1200, 1), offer(6, 1200)),
            ("Hə, 4 manatı pulqabımdan tutub al.", offer(2, 0), offer(2, 100)),
            (
                "Bu alış üçün 9 manatın hamısını pulqabımdan tutmağa razıyam, aktivləşdir.",
                offer(3, 0),
                offer(3, 400),
            ),
            ("Bəli, yalnız mobil balansla olan bu alışı təsdiqləyirəm.", offer(2, 400), offer(2, 350)),
            (
                "Hə, 3 GB paketini balansımdan 6 AZN və pulqabımdan 3 manat tutub aktiv et.",
                offer(3, 600),
                offer(3, 300),
            ),
            ("Bəli, pulqabımdan 2,50 manat tutub qoş.", offer(3, 650), offer(3, 600)),
        ):
            s = normalize(raw)
            with self.subTest(raw=raw):
                self.assertFalse(consent(s, raw))
                self.assertFalse(matches_offer(s, raw, None))
                self.assertFalse(matches_offer(s, raw, other))
                self.assertTrue(matches_offer(s, raw, correct))

    def test_conditions_extra_actions_and_mismatches_are_not_consent(self):
        prior = offer(3, 600)
        for raw in (
            "3 GB paketini 9 manata aktiv et.",
            "Bəli, 3 GB paketini 9 manata aktiv et?",
            "Hə, 3 GB-ı aktiv etməyin.",
            "Bəli, 3 GB-ı aktiv et və balansımı göstər.",
            "Bəli, 3 GB-ı aktiv et, al.",
            "Bəli, 3 GB-ı 8,99 AZN-ə al.",
            "Bəli, 3 GB 9 manata olsa qoş.",
            "Hə, 7 günlük 3 GB paketini təsdiqləyirəm.",
            "Hə, 3 GB-ı qoş, amma avtomatik yenilənməsin.",
            "Bəli, pulqabımdan 3 manata qədər tut.",
            "Hə, 3 manatın hamısını pulqabımdan tutub al.",
            "Bəli, ancaq pulqabımdan 3 AZN tutub aktiv et.",
            "Hə, balansımdan 5 manat və pulqabımdan 3 manat tutub aktiv et.",
            "Hə, 6 GB paketini balansımdan 6 AZN və pulqabımdan 3 manat tutub aktiv et.",
            "Bəli, 3 GB paketini -9 AZN-ə al.",
            "“Bəli, 3 GB paketini 9 manata aktiv et.”",
            "Hə, 3GB-ı aktiv et 🤔",
        ):
            with self.subTest(raw=raw):
                self.assertFalse(consent(normalize(raw), raw))
                self.assertFalse(matches_offer(normalize(raw), raw, prior))


class PaymentTurns(unittest.TestCase):
    def setUp(self):
        data = json.loads((Path(__file__).resolve().parents[1] / "kit/accounts.json").read_text("utf-8"))
        self.account = dict(data["split"], account_id="local", version=1)
        self.state = {}
        self.n = 0
        guard = patch.object(KB.ai, "enabled", False)
        guard.start()
        self.addCleanup(guard.stop)

    def ask(self, text):
        self.n += 1
        turn = dict(message=text, session_id="pay", request_id=str(self.n))
        return respond(turn, self.account, self.state)

    def test_cap_survives_until_the_order(self):
        for first, key, limit in (
            ("Pulqabımdan 2 manata qədər xərcləyə bilərsən.", "wallet_limit", 200),
            ("8,99 AZN-ə kimi.", "budget", 899),
        ):
            with self.subTest(first=first), patch("digicell.dialogue.confirm") as charge:
                self.state = {}
                self.ask(first)
                self.assertEqual(self.state.get(key), limit)
                self.ask("9 manatlıq 3 GB paketi al.")
                self.assertNotIn("pending", self.state)
                self.ask("Bəli.")
                charge.assert_not_called()

    def test_new_cap_retires_quote(self):
        with patch("digicell.dialogue.confirm") as charge:
            self.ask("3 GB al.")
            self.assertIn("pending", self.state)
            self.ask("Razıyam, amma pulqabımdan 2 AZN-ə kimi götür.")
            self.assertNotIn("pending", self.state)
            self.assertEqual(self.state.get("wallet_limit"), 200)
            self.ask("Bəli.")
            charge.assert_not_called()

    def test_confirmation_consumes_the_original_quote_once(self):
        with patch(
            "digicell.dialogue.confirm", return_value={"kind": "success", "source_ids": []}
        ) as charge:
            self.ask("3 GB al.")
            pending = self.state["pending"]
            self.ask("Bəli, 3 GB paketini 9 manata aktiv et.")
            self.assertNotIn("pending", self.state)
            self.ask("Bəli.")
            charge.assert_called_once()
            self.assertIs(charge.call_args.args[1], pending)
