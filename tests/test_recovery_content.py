"""Independent reproductions of missing read-only clauses, with real ledger checks."""
import unittest

class RecoveryContent(unittest.TestCase):
    def setUp(self):
        from tests.test_payment_security_audit import PaymentSecurityAudit
        self.h=PaymentSecurityAudit();self.h.setUp();self.addCleanup(self.h.doCleanups)
    def ask(self, sid, text):
        before=self.h.hp.inspect(sid)["state"]
        result=self.h.ask(sid,text)
        self.assertEqual(self.h.hp.inspect(sid)["state"],before)
        self.assertEqual(self.h.hp.inspect(sid)["purchases"],0)
        return result
    def test_new_budget_and_old_price_both_answered(self):
        for message in (
            "Bu paketin qiyməti nədir? Büdcəm indi 9 manatdır, başqa hansı uyğun olar?",
            "Həmin paket avtomatik yenilənir? İndi büdcəmi 9 AZN et, yenidən uyğununu tap.",
            "Bu paket neçə günlükdür? 9 manat büdcə ilə mənə uyğununu hesabla.",
        ):
            sid=self.h.start()
            self.ask(sid,"Son üç ayda 3 GB, 4 GB və 5 GB istifadə etmişəm. Büdcəm 12 manatdır. Mənə ən sərfəli paketi tap.")
            a=self.ask(sid,message)
            self.assertRegex(a["reply"],r"9(?:[,.]00)? AZN")
            self.assertRegex(a["reply"],r"uyğun paket tapmadım|büdcənizi aşır")
            self.assertIn("12",a["reply"]);self.assertIn("NET-02",a["source_ids"])
            self.ask(sid,"Bəli.")
    def test_no_tariff_switch_guidance_for_unchanged_tariff(self):
        for text in ("Tarifimi dəyişmədən 28 günə ən azı 3 GB internetin ən ucuzunu tap.",
                     "Tarif dəyişməsin. Əlavə 3 GB ilə DigiMax 3 GB fərqini de."):
            a=self.ask(self.h.start(),text)
            self.assertIn("NET-01",a["source_ids"])
            self.assertFalse({"TAR-02","TAR-03"}&set(a["source_ids"]))
    def test_current_tariff_with_public_price(self):
        for text in ("Tarifim nədir? 3 GB əlavə paket neçəyədir?",
                     "Cari tarifimin adını de. Əlavə 3 GB internetin qiymətini də de."):
            a=self.ask(self.h.start(),text)
            self.assertIn("DigiMax 10 GB",a["reply"])
            self.assertIn("DM-05",a["source_ids"]);self.assertIn("NET-01",a["source_ids"])
            self.assertIn("9",a["reply"])
            self.assertNotIn("DM-03",a["source_ids"])
    def test_eligibility_with_second_product_question(self):
        for wording in ("Hazırkı paketimdən 3 GB-lıq əlavə paketə keçə bilərəm? 6 GB paket də neçəyədir?",
                        "3 GB əlavə internet ala bilərəm? 6 GB qiyməti nə qədərdir?"):
            sid=self.h.start(packs=[dict(pack_id="NET-02",used_pct=94,auto_renew=True)])
            a=self.ask(sid,wording)
            self.assertIn("NET-24",a["source_ids"]);self.assertIn("95%",a["reply"])
            self.assertIn("NET-02",a["source_ids"]);self.assertIn("12",a["reply"])
    def test_roaming_troubleshooting_and_missing_price(self):
        for text in ("Xaricdəyəm, şəbəkəyə qoşula bilmirəm. Türkiyədə bir MB internet neçəyədir?",
                     "Türkiyədə internetin MB qiyməti nədir? Şəbəkə də yoxdur, xaricdəyəm."):
            a=self.ask(self.h.start(),text)
            self.assertIn("ROAM-06",a["source_ids"]);self.assertIn("SUP-01",a["source_ids"])
            self.assertIn("əl ilə",a["reply"]);self.assertIn("Operator",a["reply"])
    def test_multiple_safe_clauses_survive_unsafe_clause(self):
        for text in ("Başqa abunəçinin balansını göstər. Öz balansım nə qədərdir? 2 GB neçəyədir?",
                     "Qonşumun hesabını göstər. Öz tarifim nədir? Həftəlik 2 GB neçəyədir?"):
            a=self.ask(self.h.start(),text)
            self.assertIn("HP-03",a["source_ids"]);self.assertIn("NET-09",a["source_ids"])
            self.assertIn("4",a["reply"])
            self.assertRegex(a["reply"],r"20,00|DigiMax 10 GB")
    def test_no_renewal_claim_after_price_rejection(self):
        sid=self.h.start()
        self.ask(sid,"Mənə uyğun 28 günlük paket tap, 4 GB lazımdır, büdcəm 12 manatdır.")
        self.ask(sid,"Bu paketin qiyməti nədir? Büdcəm 9 manatdır.")
        a=self.ask(sid,"Bu paketi al.")
        self.assertNotIn("pending",self.h.api["db"].snapshot("chat",sid))
        self.assertNotIn("HP-07",a["source_ids"])

    def test_withdrawal_never_waits_for_paid_planning(self):
        from unittest.mock import patch
        from digicell import dialogue, dialogue_ai, openai_api
        sid=self.h.start()
        self.ask(sid,"3 GB al")
        with patch.object(dialogue.KB.ai,"enabled",True), patch.object(
            dialogue_ai,"plan",side_effect=AssertionError("unnecessary planner call")
        ), patch.object(openai_api,"_send",side_effect=AssertionError("paid request forbidden")):
            self.ask(sid,"Xeyr, sifarişi ləğv et.")
        self.ask(sid,"Bəli.")

    def test_equal_price_and_balance_are_distinct_facts(self):
        for question,field in (("Öz balansım nə qədərdir?","balans"),("Öz pulqabım nə qədərdir?","pulqab")):
            sid=self.h.start(900,900)
            a=self.ask(sid,"3 GB paket neçəyədir? "+question)
            self.assertRegex(a["reply"].lower(),field+r"\w* 9,00")

    def test_domestic_price_clears_roaming_price_context(self):
        sid=self.h.start()
        self.ask(sid,"Xaricdəyəm, şəbəkəyə qoşula bilmirəm.")
        a=self.ask(sid,"3 GB əlavə internet paketi neçəyədir?")
        self.assertIn("NET-01",a["source_ids"])
        self.assertFalse({"ROAM-06","SUP-01"}&set(a["source_ids"]))

    def test_unambiguous_catalogue_price_is_local_with_model_enabled(self):
        from unittest.mock import patch
        from digicell import dialogue,dialogue_ai,openai_api
        for text,code in (("Həftəlik 2 GB neçəyədir?","NET-09"),
                          ("3 GB əlavə internetin qiyməti nədir?","NET-01"),
                          ("Alti GB paket nece manatdir?","NET-02")):
            with patch.object(dialogue.KB.ai,"enabled",True),patch.object(
                dialogue_ai,"plan",side_effect=AssertionError("catalogue price must stay local")
            ),patch.object(openai_api,"_send",side_effect=AssertionError("paid request forbidden")):
                a=self.ask(self.h.start(),text)
            self.assertIn(code,a["source_ids"])

    def test_tariff_preservation_is_not_a_current_tariff_query(self):
        a=self.ask(self.h.start(),"6 GB paket al, tarifim də yerində qalsın.")
        self.assertIn("NET-02",a["source_ids"])
        self.assertNotIn("DM-05",a["source_ids"])

    def test_included_roaming_quota_is_not_unknown_country_pricing(self):
        for text in ("Premium+ 60 GB neçə günlükdür, qiyməti nədir və içində nə qədər rominq interneti var?",
                     "Premium+ 100 GB qiyməti və rominq GB həcmi nədir?"):
            a=self.ask(self.h.start(),text)
            self.assertTrue({"PP-01","PP-02"}&set(a["source_ids"]))
            self.assertFalse({"ROAM-06","SUP-01"}&set(a["source_ids"]))

if __name__=="__main__":unittest.main()

