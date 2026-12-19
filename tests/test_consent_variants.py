"""Only a whole, unqualified affirmation may confirm a live offer."""

import unittest
from unittest.mock import patch

from digicell.constraints import consent
from digicell.dialogue import respond
from digicell.knowledge import normalize


class ConsentVariants(unittest.TestCase):
    def test_clear_offer_references_and_terms(self):
        for reply in (
            "Bəli, sonuncu təklifi təsdiq edirəm!",
            "Oldu, təklifinizi qəbul edirəm.",
            "Hə, bu bölgüylə ödə.",
            "Razıyam, göstərilən şərtlərlə qoşun.",
            "Həmin şərtlər ilə paketi alın.",
            "Sonuncu təklifə razılıq verirəm, aktivləşdirin.",
            "Bu şərtlərə razıyam.",
            "Göstərilən bölgüyə razıyam, ödənişi icra et.",
            "Təklifinizlə razıyam, paketi qoş.",
            "BELI, SON TEKLIFI TESDIQLEYIREM.",
            "Oldu, təsdiq edirəm.",
            "Həmin təklifi qəbul edirəm, aktiv et.",
            "Bəli, elə indi aktivləşdir.",
        ):
            with self.subTest(reply=reply):
                self.assertTrue(consent(normalize(reply), reply))

    def test_changes_quotes_conditions_and_extra_actions_are_never_consent(self):
        for reply in (
            "Oldu.",
            "Son təklif?",
            "Bəli, bu şərtlərlə alsam?",
            "Bəli, elə indi aktivləşdir?",
            "Bəli, elə indi aktivləşdirmə.",
            "Bəli, amma əvvəlcə məbləği de.",
            "Bu şərtlərə razıyam, amma sabah ödə.",
            "Həmin təklifə razıyam, 4 manat çıx.",
            "Hə, təklifi 6 GB-a dəyiş, al.",
            "Əvvəlki təklifi təsdiq edirəm.",
            "Razıyam, yalnız telefon balansımdan ödə.",
            "Pulqabımdan tutmağa razıyam.",
            "Razıyam, başqa nömrəyə qoş.",
            "Təklifinizi təsdiq etmirəm.",
            "Bəli, həmin təklifi təsdiqləyərdim.",
            "Göstərilən şərtlərlə al, sonra yenə al.",
            "Bəli, aktiv et və ödə.",
            "Son təklifə razıyam, ödə, aktivləşdir.",
            "Son təklifi təsdiqləyirəm, paketi al, ödə.",
            "Hə, al. Al!",
            "Bəli, paketi al, balansımı göstər.",
            "Ödə, bir də pul göndər.",
            "“Bəli, həmin təklifi təsdiq edirəm.”",
            '"Razıyam"',
            "Oldu, təsdiq edirəm...",
            "Təklifə razıyam？",
            "Hə, bu şərtlərlə al 🤔",
        ):
            with self.subTest(reply=reply):
                self.assertFalse(consent(normalize(reply), reply))

    def test_explicit_acceptance_cannot_create_its_own_authorization(self):
        for reply in ("Son təklifinizə razıyam, ödə.", "Oldu, təsdiq edirəm.", "Həmin şərtlərlə al."):
            with self.subTest(reply=reply), patch("digicell.dialogue.confirm") as submit:
                self.assertTrue(consent(normalize(reply), reply))
                state = {}
                result = respond({"message": reply}, {}, state)
                submit.assert_not_called()
                self.assertNotIn("pending", state)
                self.assertIn("HP-06", result["source_ids"])
