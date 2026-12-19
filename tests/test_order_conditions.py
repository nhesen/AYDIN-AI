"""Unsupported activation terms must never turn into a payable offer."""

import unittest
from unittest.mock import patch

from digicell import dialogue
from digicell.cancellation import order_condition, withdraws_order
from digicell.knowledge import normalize_order
from tests.test_payments import account, turn


class OrderConditionTests(unittest.TestCase):
    def setUp(self):
        self.subscriber = account(mobile_q=1500)
        self.state = {}
        self.sequence = 0
        guard = patch.object(dialogue, "confirm")
        self.charge = guard.start()
        self.addCleanup(guard.stop)
        self.charge.return_value = {
            "reply": "OK",
            "source_ids": ["HP-07"],
            "kind": "success",
        }

    def ask(self, text):
        self.sequence += 1
        return dialogue.respond(
            dict(turn(str(self.sequence)), message=text),
            self.subscriber,
            self.state,
            decision={"intent": "offer", "refs": ["NET-01"]},
        )

    def decline(self, message, reason, source):
        self.assertEqual(
            order_condition(normalize_order(message), pending=bool(self.state)), reason
        )
        self.assertTrue(withdraws_order(message))
        result = self.ask(message)
        self.assertIn(source, result["source_ids"])
        self.assertNotIn("offer", result)
        self.assertNotIn("pending", self.state)
        self.assertNotIn("offer", self.ask("Bəli, təsdiqləyirəm."))
        self.assertNotIn("pending", self.state)
        self.charge.assert_not_called()
        return result

    def test_calendar_and_event_start_dates(self):
        for message in (
            "3 GB aktiv et, amma gələn ayın əvvəlində.",
            "3 GB paketi birigün səhər qoş.",
            "Bazar günü başlayacaq 3 GB paketi sifariş et.",
            "3 GB interneti gecə yarısından sonra qoş.",
            "Mən maaş alandan sonra 3 GB paketi sifariş et.",
            "İki saat sonra 6 GB internet qoşun.",
            "Tarifim bitəndə 2 GB aktivləşdir.",
            "Cümə axşamı üçün üç giqa al.",
            "3 GB növbəti həftədən başlasın, paketi qoş.",
            "3 GB al, sabah aktivləşdir, birigün istifadə edəcəyəm.",
        ):
            with self.subTest(message=message):
                self.state.clear()
                self.decline(message, "future", "HP-01")

    def test_one_time_terms_are_not_an_auto_renewing_purchase(self):
        for message in (
            "Yenilənmə olmayacaqsa 3 GB al.",
            "3 GB qoş, ancaq təkrarlanan ödəniş olmasın.",
            "3 GB al, ay bitəndə öz-özünə təzələnməsin.",
            "3 GB internet al, avtomatik uzadılmasın.",
            "3 GB paketi qoş, amma hər ay təkrar pul çıxmasını istəmirəm.",
            "Yalnız bir dəfəlik 3 GB istəyirəm.",
            "Avtomatik yenilənməyə razı deyiləm, 3 GB al.",
        ):
            with self.subTest(message=message):
                self.state.clear()
                result = self.decline(message, "renewal", "NET-01")
                self.assertIn("avtomatik yenilənir", result["reply"])

    def test_negative_renewal_condition_selects_no_package(self):
        for message, source in (
            ("Avtomatik yenilənməyəcəksə 3 GB paketi qoş.", "NET-01"),
            ("Öz-özünə təzələnməsə iki giqa al.", "NET-09"),
            ("Müddəti avtomatik uzadılmayacaqsa 6 GB aktiv et.", "NET-02"),
            ("Hər ay təkrarlanmazsa 3 GB al.", "NET-01"),
            ("Paket yenilənməzsə 2 GB qoş.", "NET-09"),
        ):
            with self.subTest(message=message):
                self.state.clear()
                result = self.decline(message, "renewal", source)
                self.assertIn("avtomatik yenilənir", result["reply"])

    def test_other_recipients(self):
        for message in (
            "Anamın telefonuna 3 GB internet qoş.",
            "3 GB əlavə internet paketi sifariş et, hədiyyə kimi dostuma getsin.",
            "3 GB aktiv et, amma bacımın nömrəsinə.",
            "Altı giqa sifariş et, həmin şəxsin xəttinə qoş.",
            "Qızıma 2 GB al.",
        ):
            with self.subTest(message=message):
                self.state.clear()
                self.decline(message, "recipient", "HP-03")

    def test_a_late_condition_invalidates_the_old_offer(self):
        for message, reason, source in (
            ("Bəli, amma birigün səhər.", "future", "HP-01"),
            ("Ancaq avtomatik təzələnməsin.", "renewal", "NET-01"),
            ("Hə, yalnız bir də yenilənməyəcəksə.", "renewal", "NET-01"),
            ("Ancaq oğlumun telefonuna.", "recipient", "HP-03"),
        ):
            with self.subTest(message=message):
                self.state.clear()
                self.assertIn("offer", self.ask("3 GB əlavə internet al."))
                self.decline(message, reason, source)

    def test_self_activation_preserves_two_step_consent(self):
        for message in (
            "3 GB al, mənim nömrəmdə aktivləşdir.",
            "3 GB indi qoş. Avtomatik yenilənməyə də razıyam.",
            "Avtomatik yenilənəcəksə 3 GB paketi qoş.",
            "Yenilənməsə də 3 GB qoş.",
            "3 GB əlavə internet paketini al, bu gün başlasın.",
            "Dörd həftəlik 3 GB internet sifariş et.",
            "3 GB indi al, istifadəni sabah edəcəyəm.",
            "Əlavə 2 GB al, sabah istifadə edəcəyəm.",
            "3 GB indi qoş, gələn ay da yenilənməsinə razıyam.",
        ):
            with self.subTest(message=message):
                self.state.clear()
                self.charge.reset_mock()
                self.assertIsNone(order_condition(normalize_order(message)))
                self.assertIn("offer", self.ask(message))
                self.charge.assert_not_called()
                self.ask("Bəli, təsdiqləyirəm.")
                self.charge.assert_called_once()

    def test_do_not_confuse_questions_or_duration_with_scheduling(self):
        for message in (
            "Gələn ay da yenilənəcək?",
            "Sabah 3 GB almaq üçün nə qədər pul lazımdır?",
            "Hədiyyə kimi internet göndərmək mümkündür?",
            "Həftəlik paketim təzələnməsin deyə nə etməliyəm?",
            "3 GB paketi 28 günlük aktiv et.",
            "3 GB qoş, alışdan sonra balansımı göstər.",
            "3 GB al, pulqabımda sabaha iki manat saxla.",
            "Bəli, yenilənməni sonra dayandıracağam.",
        ):
            with self.subTest(message=message):
                self.assertIsNone(
                    order_condition(normalize_order(message), pending=True)
                )

    def test_future_self_service_comment_is_not_clean_consent(self):
        self.assertIn("offer", self.ask("3 GB al."))
        answer = self.ask("Bəli, yenilənməni sonra dayandıracağam.")
        self.assertNotIn("offer", answer)
        self.assertNotIn("pending", self.state)
        self.charge.assert_not_called()
