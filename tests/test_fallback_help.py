"""Contextual follow-ups remain usable without an available model slot."""

import unittest
from unittest.mock import patch

from digicell.dialogue import respond
from tests.test_payments import account, pack, turn


class FallbackHelpTests(unittest.TestCase):
    def setUp(self):
        self.state = {}
        self.account = account(packs=[pack(42, "NET-09")])

    def ask(self, question):
        with patch("digicell.dialogue.confirm") as confirm:
            result = respond(dict(turn("sample"), message=question), self.account, self.state)
            confirm.assert_not_called()
        self.assertNotIn("pending", self.state)
        return result

    def test_usage_is_not_available_per_application(self):
        self.ask("Paketimdə neçə faiz internet qalıb?")
        result = self.ask("Hansı tətbiq daha çox sərf edir?")
        self.assertIn("NET-30", result["source_ids"])
        self.assertIn("göstərilmir", result["reply"])
        self.assertIn("video", result["reply"].lower())
        self.assertNotIn("42%", result["reply"])

    def test_failed_link_handoff_does_not_echo_user_input(self):
        self.ask("SMS-lə mənə gələn fərdi internet endiriminin şərtləri hardadır?")
        result = self.ask("Link açılmır, operatora necə yazım? example.invalid/private")
        self.assertIn("24 saat", result["reply"])
        self.assertIn("Operator", result["reply"])
        self.assertIn("endirim", result["summary"])
        self.assertNotIn("private", str(result) + str(self.state))
        self.assertIn("SUP-01", result["source_ids"])

    def test_another_session_does_not_inherit_discount(self):
        self.ask("SMS-lə mənə gələn fərdi internet endiriminin şərtləri hardadır?")
        self.state = {}
        response = self.ask("Link açılmır, operatora necə yazım?")
        self.assertNotIn("NET-31", response["source_ids"])
        self.assertNotIn("endirim", response.get("summary", ""))
