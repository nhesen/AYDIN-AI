"""A withdrawal is never a request for a new purchase, even with an incorrect plan."""

import unittest
from unittest.mock import patch

from digicell import dialogue, dialogue_ai
from digicell.cancellation import withdraws_order
from digicell.openai_api import observe_selection
from tests.test_payments import account, pack, turn


class WithdrawalTests(unittest.TestCase):
    def setUp(self):
        self.account = account(mobile_q=1500, packs=[pack(42, key="NET-09")])
        self.state = {}
        self.counter = 0
        for guard in (
            patch.object(dialogue.KB.ai, "enabled", True),
            patch.object(dialogue.KB.ai, "provider", "openai"),
            patch("socket.create_connection", side_effect=AssertionError),
        ):
            guard.start()
            self.addCleanup(guard.stop)
        guard = patch.object(dialogue, "confirm")
        self.charge = guard.start()
        self.charge.return_value = {"reply": "OK", "source_ids": ["HP-07"], "kind": "success"}
        self.addCleanup(guard.stop)

    def ask(self, message, source="NET-09"):
        self.counter += 1
        sample = dict(turn(str(self.counter)), message=message)
        plan = {"intent": "offer", "refs": [source]}
        with patch.object(dialogue_ai, "plan", return_value=plan), observe_selection() as trace:
            return dialogue_ai.respond(sample, self.account, self.state, trace)

    def reject(self, message, source="NET-09"):
        self.assertTrue(withdraws_order(message))
        answer = self.ask(message, source)
        self.assertNotIn("offer", answer)
        self.assertNotIn("pending", self.state)
        self.assertNotIn("offer", self.ask("Bəli.", source))
        self.assertNotIn("pending", self.state)
        self.charge.assert_not_called()
        return answer

    def test_subscription_cancellation_does_not_generate_a_quote(self):
        for suffix in (
            "paketimdən imtina etmək istəyirəm.",
            "paketimi bağlamaq istəyirəm.",
            "paketimi silmək istəyirəm.",
            "paketini bağlayın.",
            "paketimi silin.",
            "paketimin bağlanmasını istəyirəm.",
            "paketimin silinməsini istəyirəm.",
            "paketimdən çıxmaq istəyirəm.",
            "paketinə son vermək istəyirəm.",
            "abunəliyimi bitirmək istəyirəm.",
            "paketimdən çıxmaq istəyirəm, tarifim qalsın.",
            "paketini söndürün, qalığım silinməsin.",
            "paketimi deaktiv etmək istəyirəm.",
            "paketimi yeniləmək üçün daha pul ödəmək istəmirəm.",
            "paketi özü təzələnməsin, 2525-ə nə yazım?",
            "paketimə abunəliyi necə dayandırım?",
        ):
            with self.subTest(suffix=suffix):
                self.state.clear()
                answer = self.reject("Həftəlik 2 GB " + suffix)
                self.assertIn("NET-10", answer["source_ids"])
                self.assertIn("2000-", answer["reply"])

    def test_closing_subscription_replaces_earlier_quote_even_if_model_suggests_offer(self):
        for message in (
            "2 GB həftəlik paketimi bağlamaq istəyirəm",
            "Həftəlik 2 GB paketimi silmək istəyirəm.",
        ):
            with self.subTest(message=message):
                self.state.clear()
                self.assertIn("offer", self.ask("3 GB əlavə internet paketi al.", "NET-01"))
                self.assertIn("NET-10", self.reject(message)["source_ids"])

    def test_retraction_closes_the_old_offer(self):
        for undo in (
            "3 GB al dediyimi unut.",
            "3 GB paketini al demirdim.",
            "3 GB-ı almamaq istəyirəm.",
            "3 giqa qoş dediyimi nəzərə alma.",
            "Əvvəlki sifarişimi geri götürürəm.",
            "3 GB sifariş vermək istəmirəm.",
            "3 GB aktivləşdirməmək istəyirəm.",
        ):
            with self.subTest(undo=undo):
                self.state.clear()
                self.assertIn("offer", self.ask("3 GB əlavə internet paketi al.", "NET-01"))
                reply = self.reject(undo, "NET-01")
                self.assertIn("HP-06", reply["source_ids"])

    def test_retraction_with_renewal_condition_keeps_the_explanation(self):
        self.ask("3 GB al.", "NET-01")
        result = self.reject(
            "Yalnız avtomatik yenilənməsi bağlı olsa razıyam. Yoxsa sifarişi dayandır.", "NET-01"
        )
        self.assertIn("avtomatik yenilənir", result["reply"])
        self.assertIn("NET-01", result["source_ids"])

    def test_reported_command_is_not_a_fresh_order(self):
        for message in (
            "3 GB al dedim, indi fikrimi dəyişdim.",
            "3 GB al demişdim, amma sonra peşman oldum.",
            "3 GB al dediyimi geri alıram.",
            "3 GB al demək istəmirdim.",
            "3 GB al yazmışam səhvən.",
            "3 GB al yazmışdım, səhv idi.",
            "3 GB al dediyimə fikir vermə.",
            "3 GB al deyəndə qiymətini nəzərdə tutmuşdum.",
            "3 GB sifariş et yazmışam, onu sil.",
            "3 GB al, zarafat edirdim.",
            "3 GB al. Sonra fikirləşdim, lazım deyil.",
            "3 GB al əmrini icra etmə.",
            "3 GB aktiv et demişdim, eləmə.",
            "Üç giqa qoş deyib səhv elədim.",
            "3 GB al, gözləyin.",
            "3 GB sifariş et, amma indi istəmirəm.",
            "3 GB qoşun, hələ yox.",
            "3 GB al, stop!",
            "3 GB al, bir az saxla.",
            "3 GB al, bir dəqiqə.",
            "3 GB al, yoxx.",
            "3 GB al, əməliyyatı eləmə.",
            "3 GB al, başlama.",
        ):
            with self.subTest(message=message):
                self.state.clear()
                self.assertIn("offer", self.ask("3 GB internet paketi al", "NET-01"))
                reply = self.reject(message, "NET-01")
                self.assertIn("HP-06", reply["source_ids"])

    def test_expired_refusal_must_hold_an_older_quote(self):
        for message in (
            "Sifarişi ləğv elə.", "Fikrimi dəyişdim.", "Əvvəlki təsdiqimi geri çəkirəm.",
            "Dayanın!", "Bir az gözlə", "Yooox!", "Stop", "Hələlik saxlayın.",
            "İndi yox", "Tələsmə", "Bir saniyə", "3 GB əvəzinə 2 GB qoş.",
            "Başqa paket seçək.", "Sifarişi dəyişdirin.", "Heç nə etməyin.",
            "Qərarımı dəyişdim.", "Təsdiqləmirəm.", "Gözləyin.",
        ):
            with self.subTest(message=message):
                self.assertTrue(withdraws_order(message))

    def test_qualified_positive_consent_does_not_hold_the_quote(self):
        for message in (
            "Bəli, sonuncu təklifi təsdiq edirəm!",
            "Hə, həftəlik 2 GB-ı 4 manata qoş.",
            "Bu şərtlərə razıyam.",
            "Bu bölgü ilə ödənişi icra et.",
            "Razıyam, göstərilən şərtlərlə qoşun.",
        ):
            with self.subTest(message=message):
                self.assertFalse(withdraws_order(message))

    def test_price_only_request_must_not_prepare_a_payment(self):
        result = self.reject("6 GB almaq yox, sadəcə qiymətini öyrənmək istəyirəm.", "NET-02")
        self.assertIn("NET-02", result["source_ids"])
        self.assertIn("12,00 AZN", result["reply"])

    def test_daily_sms_preserves_remaining_traffic(self):
        result = self.reject(
            "1,5 GB günlük internetim yenilənməsin istəyirəm. Trafiki saxlayım, MINUS yoxsa STOP GUN?"
        )
        self.assertIn("NET-14", result["source_ids"])
        self.assertIn("NET-15", result["source_ids"])
        self.assertIn("MINUS", result["reply"])
        self.assertNotIn("STOP GUN", result["reply"])
        self.assertIn("qalıq trafiki silər", result["reply"])
        self.assertIn("Qalıq trafik müddətin sonunadək saxlanılır", result["reply"])

    def test_fresh_order_after_withdrawal_still_requires_confirmation(self):
        self.reject("3 GB paketimin avtomatik yenilənməsindən imtina etmək istəyirəm.", "NET-01")
        request = "2 GB həftəlik əlavə internet almaq istəyirəm."
        self.assertFalse(withdraws_order(request))
        self.assertEqual(self.ask(request)["offer"]["price"], 400)
        self.charge.assert_not_called()
        self.ask("Bəli, təsdiq edirəm.")
        self.charge.assert_called_once()

    def test_revocation_signal_is_not_a_positive_consent(self):
        for text in ("Xeyr", "Yox, sifarişi ləğv et", "İmtina edirəm", "Təsdiq etmirəm"):
            self.assertTrue(withdraws_order(text))
        for text in ("Bəli", "Qiymət neçədir?", "2 GB al", "İki giqa qoşmaq istəyirəm"):
            self.assertFalse(withdraws_order(text))
