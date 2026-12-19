"""A corrected order requires its own quote and a later distinct confirmation."""

import unittest
from unittest.mock import patch

from digicell import dialogue, dialogue_ai
from tests.test_payments import account


class FallbackSwitchTests(unittest.TestCase):
    def setUp(self):
        inactive = patch.object(dialogue.KB.ai, "enabled", False)
        inactive.start()
        self.addCleanup(inactive.stop)
        activation = patch.object(dialogue, "confirm", return_value=dialogue.say("OK", kind="success"))
        self.confirm = activation.start()
        self.addCleanup(activation.stop)

    def ask(self, text):
        self.number += 1
        turn = dict(session_id="test", request_id=str(self.number), message=text)
        return dialogue_ai.respond(turn, account(), self.state, {})

    def original(self):
        self.number = 0
        self.state = {}
        self.assertEqual(self.ask("3 GB əlavə internet paketi al")["kind"], "quote")
        self.assertEqual(self.state["pending"]["id"], "NET-01")

    def test_change_after_yes_never_confirms_the_old_purchase(self):
        for message in (
            "Hə, bir dəqiqə, fikrimi dəyişdim. Onun əvəzinə 7 günlük 2 GB qoş.",
            "Bəli, amma fikrimi dəyişdim, 3 GB yerinə 2 GB al.",
            "Oldu, qərarımı dəyişdim. Bunun əvəzinə həftəlik iki giqa internet paketi alın.",
            "Hə, fikrimi dəyişdim, 2 GB aktiv et.",
        ):
            with self.subTest(message=message):
                self.confirm.reset_mock()
                self.original()
                result = self.ask(message)
                self.assertEqual(result["kind"], "quote")
                self.assertTrue({"NET-09", "HP-06"} <= set(result["source_ids"]))
                proposal = self.state["pending"]
                self.assertEqual((proposal["mobile"], proposal["wallet"]), (400, 0))
                self.assertEqual(proposal["quote_request_id"], "2")
                self.confirm.assert_not_called()
                self.ask("Bəli, həftəlik 2 GB üçün mobil balansdan 4 manat tutulmasını təsdiqləyirəm.")
                self.confirm.assert_called_once()
                self.assertIs(self.confirm.call_args.args[1], proposal)

    def test_mismatches_and_cancelled_switches_cannot_be_reactivated(self):
        for message in (
            "Hə, 2 GB qoş.",
            "Bəli, fikrimi dəyişmədim. Onun əvəzinə 2 GB al.",
            "Hə, fikrimi dəyişdim, onun əvəzinə 28 günlük 2 GB qoş.",
            "Hə, fikrimi dəyişdim, 3 GB əvəzinə 2 GB və ya 6 GB al.",
            "Hə, fikrimi dəyişdim, 3 GB 2 GB qoş.",
            "Hə, fikrimi dəyişdim, 2 GB qoş, amma hələ heç nə alma.",
            "Bəli, fikrimi dəyişdim, onun əvəzinə 2 GB qoş?",
            "Hə, fikrimi dəyişdim, 2 manat tut və 2 GB al.",
        ):
            with self.subTest(message=message):
                self.original()
                self.ask(message)
                self.assertNotIn("pending", self.state)
                self.ask("Bəli.")
                self.confirm.assert_not_called()
