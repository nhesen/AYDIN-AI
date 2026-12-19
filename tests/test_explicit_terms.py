"""Scope explicit confirmations to a single, matching offer."""

import unittest
from unittest.mock import patch

from digicell import dialogue
from digicell.constraints import consent, qualified_consent
from digicell.knowledge import normalize
from tests.test_payment_language import offer
from tests.test_payments import account, turn


class ExplicitTerms(unittest.TestCase):
    def test_debit_terms_require_the_entire_quoted_split(self):
        for raw, quote in [
            ("Bəli, həftəlik 2 GB üçün mobil balansdan 4 manat tutulmasını təsdiqləyirəm.", offer(2, 400)),
            ("2 GB üçün pulqabımdan 400 qəpik çıxılmasını təsdiq edirəm.", offer(2, 0)),
            ("3 GB üçün balansdan 6 manat və pulqabımdan 3 manat tutulmasını təsdiq edirəm.", offer(3, 600)),
            ("Təsdiqləyirəm, 6 GB paketi indi aktiv et.", offer(6, 1200)),
            ("Təsdiq edirəm, 28 günlük 3 GB paketini qoşun.", offer(3, 650)),
        ]:
            with self.subTest(raw=raw):
                self.assertFalse(consent(normalize(raw), raw))
                self.assertTrue(qualified_consent(normalize(raw), raw, quote))
                self.assertFalse(qualified_consent(normalize(raw), raw, offer(2, 390)))

    def test_changes_or_uncertainty_never_confirm(self):
        for raw in (
            "Bəli, həftəlik 3 GB üçün mobil balansdan 9 manat tutulmasını təsdiqləyirəm.",
            "3 GB üçün mobil balansdan 6 manat tutulmasını təsdiqləyirəm.",
            "3 GB üçün pulqabımdan 6 manat və balansdan 3 manat tutulmasını təsdiqləyirəm.",
            "Təsdiqləyirəm, 6 GB paketi indi aktiv et.",
            "Təsdiqləyirəm, 3 GB paketi sabah aktiv et.",
            "Təsdiqləyirəm, 3 GB paketi indi aktiv etmə.",
            "Təsdiqləyirəm, 3 GB paketi indi aktiv et, sonra yenə qoş.",
            "Hə, bu alışa razıyam. İndi qoş?",
            "Hə, bu alışa razıyam. İndi qoş, pulqabına toxunma.",
            "Bu alışa razıyam, əgər 3 manata olsa.",
            "“Bu alışa razıyam. İndi qoş.”",
            "İndi qoş.",
        ):
            with self.subTest(raw=raw):
                self.assertFalse(consent(normalize(raw), raw))
                self.assertFalse(qualified_consent(normalize(raw), raw, offer(3, 600)))

    @patch("digicell.dialogue.confirm", return_value={"kind": "success", "source_ids": []})
    def test_purchase_assent_consumes_one_live_offer(self, charge):
        state = {}
        subscriber = account()

        def ask(rid, text):
            return dialogue.respond(dict(turn(rid), message=text), subscriber, state)

        reply = "Hə, bu alışa razıyam. İndi qoş."
        ask("before", reply)
        charge.assert_not_called()
        ask("order", "3 GB əlavə internet paketi al.")
        pending = state["pending"]
        ask("accept", reply)
        self.assertNotIn("pending", state)
        ask("again", reply)
        charge.assert_called_once()
        self.assertIs(charge.call_args.args[1], pending)
