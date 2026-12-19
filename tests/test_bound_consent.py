"""A spoken approval may accept only the current quote, in full and once."""

import unittest
from unittest.mock import patch

from digicell.constraints import consent, qualified_consent
from digicell.dialogue import KB, respond
from digicell.knowledge import normalize
from digicell.payments import PACKS


def quote(gb, mobile):
    pack = next(p for p in PACKS if p["gb"] == gb)
    return dict(pack, mobile=mobile, wallet=pack["price"] - mobile)


class BoundConsent(unittest.TestCase):
    def test_every_spoken_detail_must_match(self):
        for text, valid, changed in (
            ("Dörd manatı pulqabımdan çıx, əlavə paketi aktiv et.", quote(2, 0), quote(2, 1)),
            ("Elə konturdan ödə.", quote(2, 400), quote(2, 399)),
            ("Hə, aylığın pulunu balansımdan tut, aktiv elə.", quote(6, 1200), quote(2, 400)),
            ("Razıyam, on iki manatı çıxıb qoş.", quote(6, 500), quote(3, 500)),
            ("Təsdiq edirəm, dörd manata qoş.", quote(2, 400), quote(3, 500)),
            ("Hə, həmin doqquz manatlığı götürürəm, qoş.", quote(3, 0), quote(6, 0)),
            ("Üç giqalıq təklifini təsdiq edirəm, al.", quote(3, 0), quote(6, 0)),
            ("Oldu, hamısını pulqabımdan çıxmağa razıyam, qoş.", quote(3, 0), quote(3, 1)),
            ("Hə, altısı nömrədən, üçü pulqabından, qoş.", quote(3, 600), quote(3, 300)),
            ("Hə, bir dənə 3 GB üçün doqquz manatı tut, qoş.", quote(3, 900), quote(2, 400)),
            ("Bəli, 7 günlük olanı 4 manata alıram, qoş.", quote(2, 0), quote(3, 0)),
            ("900 qəpiyi pulqabımdan tutmağa razıyam, sonuncunu aktiv edin.", quote(3, 0), quote(3, 1)),
            ("Hə, üç manat pulqabından, altı balansdan tutub al.", quote(3, 600), quote(3, 300)),
            (
                "Bəli, pulqabımdan üç, nömrədən altı manat tutulmasına razıyam, al.",
                quote(3, 600),
                quote(3, 300),
            ),
            ("Hə, doqquz manat konturdan getsin, qoş getsin.", quote(3, 900), quote(3, 600)),
            ("Bəli, 6 + 3 bölgüsü ilə alışı təsdiq edirəm.", quote(3, 600), quote(3, 300)),
            ("Hə, biri balansdan, üçü də pulqabımdan. Razıyam, al.", quote(2, 100), quote(2, 300)),
            ("Bəli, doqquzunu da pulqabımdan tutun, qoşun.", quote(3, 0), quote(3, 300)),
            ("Razıyam, dördü də nömrədən çıxsın, paketi qoş.", quote(2, 400), quote(2, 300)),
            ("Bəli, həmin 9 manatı pulqabımdan sil və paketi aç.", quote(3, 0), quote(3, 900)),
            ("Aylığı dediyiniz kimi qoşun, təsdiq edirəm.", quote(3, 900), quote(2, 400)),
            (
                "Bölgü mənə uyğundur, ikisindən də göstərdiyin qədər tutub qoş.",
                quote(3, 300),
                quote(3, 0),
            ),
            ("Bəli, balansdan bir manat və pulqabımdan üç manat tutub al.", quote(2, 100), quote(2, 99)),
            (
                "Bəli, 6,50 AZN mobil balansdan, 250 qəpik pulqabımdan tutub al.",
                quote(3, 650),
                quote(3, 600),
            ),
            (
                "Hə, altı manat 50 qəpik balansdan və iki manat 50 qəpik pulqabımdan tutub qoş.",
                quote(3, 650),
                quote(3, 649),
            ),
        ):
            with self.subTest(text=text):
                s = normalize(text)
                self.assertFalse(consent(s, text))
                self.assertTrue(qualified_consent(s, text, valid))
                self.assertFalse(qualified_consent(s, text, changed))
                self.assertFalse(qualified_consent(s, text, None))
                self.assertFalse(qualified_consent(s, text, {**valid, "wallet": -1}))

    def test_repeated_volume_and_whole_balance_depend_on_snapshot(self):
        prior = quote(3, 0)
        prior["snapshot"] = {"packs": [{"pack_id": prior["id"]}], "wallet_q": 900}
        for text, changed in (
            ("Bəli, ikinci üçlüyü doqquz manata qoş.", {"packs": [{"pack_id": "NET-02"}]}),
            ("Hə, ikinci 3 GB üçün 9 manatı çıxın, təsdiq edirəm.", {"packs": []}),
            ("Hə, pulqabımdakı doqquz manatın hamısı getsin, qoş.", {"wallet_q": 901}),
        ):
            with self.subTest(text=text):
                s = normalize(text)
                self.assertTrue(qualified_consent(s, text, prior))
                modified = {**prior, "snapshot": {**prior["snapshot"], **changed}}
                self.assertFalse(qualified_consent(s, text, modified))

    def test_clear_assent_is_required_even_with_references_to_the_terms(self):
        for text in (
            "Belə olsun, alışı təsdiq edirəm.",
            "Hə, bu şərtlə razıyam, aktiv edin.",
            "Olar, dediyiniz qaydada qoşun, təsdiqləyirəm.",
        ):
            with self.subTest(text=text):
                self.assertTrue(qualified_consent(normalize(text), text, quote(2, 400)))
        for text in (
            "Elə belə olsun.",
            "Olar, dediyiniz qaydada qoşun?",
            "Aylığı dediyin kimi qoş, razı olsaydım.",
            "Hə, bu şərtlə razıdır, paketi qoşun.",
            "Hə, dördü də onun nömrəsindən çıxsın, qoş.",
            "Bəli, «dördü də balansdan çıxsın, qoş».",
            "Hə, dördü də nömrədən çıxsın, qoş, yenə al.",
            "Hə, dördü də nömrədən çıxmasın, qoş.",
        ):
            with self.subTest(text=text):
                self.assertFalse(qualified_consent(normalize(text), text, quote(2, 400)))

    def test_unsafe_or_incomplete_restatements(self):
        for text in (
            "Hə, pulqabımdan üç manat tutub qoş.",
            "Bəli, balansımdan 6 manat çıx, aktiv et.",
            "Hə, üçü pulqabından, al.",
            "Hə, altısı nömrədən, üçü onun pulqabından, qoş.",
            "Təsdiqləyirəm, amma yenilənmə olmasa qoş.",
            "Bəli, on iki manatı çıxıb qoş.",
            "Bəli, doqquz manatı çıx, qoş?",
            "“Hə, doqquz manatı çıx, qoş.”",
            "Hə, doqquz manatı çıx, qoşma.",
            "Bəli, doqquz manatı çıx, aktiv et və ödə.",
            "Bəli, doqquz manatı ödə, al.",
            "Bəli, doqquz manatı çıx, başqa nömrəyə qoş.",
            "Hə, köhnə sifarişi təsdiqləyirəm, qoş.",
            "Bu bölgü mənə uyğundur, pulu çıx, qoş, al.",
            "6+3",
            "Hə, 6+3, qoş.",
            "Bəli, 6 3 bölgüsü ilə alışı təsdiqləyirəm.",
            "Bəli, 3+6 bölgüsü ilə alışı təsdiqləyirəm.",
            "Bəli, 6+3 bölgüsü ilə alışı təsdiqləyirəm?",
            "“Bəli, 6+3 bölgüsü ilə alışı təsdiqləyirəm.”",
            "Bəli, -6+3 bölgüsü ilə alışı təsdiqləyirəm.",
            "Bəli, 6+3+3 bölgüsü ilə alışı təsdiqləyirəm.",
            "Bəli, 6+3 bölgüsü ilə alışı təsdiqləyirəm, yenə al.",
            "Hə, iki dənə 3 GB üçün 9 manat tut, aktiv et.",
            "Hə, 7 günlük olanı 9 manata alıram, qoş.",
            "Hə, 3 GB üçün 899 qəpiyi tut, aktiv et.",
            "Bəli, nömrədən altı, pulqabımdan iki manat çıxılmasına razıyam, al.",
            "Bəli, nömrədən altı manat çıxılmasına razıyam, al.",
            "Hə, nömrədən altı, pulqabımdan üç manat getsin, al və ödə.",
        ):
            with self.subTest(text=text):
                self.assertFalse(qualified_consent(normalize(text), text, quote(3, 600)))

    @patch.object(KB.ai, "enabled", False)
    @patch("digicell.payments.transport.call", return_value=(409, {"error": "activation_rejected"}))
    def test_fresh_snapshot_and_distinct_turn_required(self, submit):
        account = {
            "account_id": "a",
            "version": 1,
            "tariff": "DM-01",
            "mobile_q": 0,
            "wallet_q": 500,
            "line_status": "active",
            "roaming_active": False,
            "packs": [],
        }
        state = {}

        def ask(request, message, **changes):
            turn = {
                "session_id": "s",
                "request_id": request,
                "message": message,
                "account_token": "unit",
            }
            return respond(turn, {**account, **changes}, state)

        text = "4 manatı pulqabımdan çıx, əlavə paketi aktiv et."
        for wrong in ("Elə konturdan ödə.", "Hə, üç giqalıq təklifini təsdiqləyirəm, al."):
            self.assertEqual(ask("start", "2 GB al.")["kind"], "quote")
            ask("wrong", wrong)
            self.assertNotIn("pending", state)
            ask("later", "Bəli.")
        for changed in ({"account_id": "b"}, {"version": 2}, {"wallet_q": 499}):
            self.assertEqual(ask("offer", "2 GB al.")["kind"], "quote")
            ask("confirm", text, **changed)
            self.assertNotIn("pending", state)
        submit.assert_not_called()
        self.assertEqual(ask("fresh", "2 GB al.")["kind"], "quote")
        ask("yes", text)
        ask("again", text)
        submit.assert_called_once()
        self.assertEqual(submit.call_args.kwargs["body"]["wallet_q"], 400)
        self.assertEqual(submit.call_args.kwargs["body"]["quote_request_id"], "fresh")
