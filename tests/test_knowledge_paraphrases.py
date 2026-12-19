"""Synthetic FAQ regression suite independent of the organizer's examples.

Each line pairs a reference with one free-form customer question. COVERAGE
spans every non-policy entry in this release. PARAPHRASES was authored
separately without consulting retrieval code. Both sets are now regression
fixtures, not an estimate of judge performance.
"""

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from ayla.knowledge import Knowledge

COVERAGE = """
GEN-01 Cari tarifi saxlayıb üstünə ayrıca net götürmək olur?
GEN-02 Əsas tarifim avtomatik təzələnməsin istəyirəm.
GEN-03 Tarif daxili dəqiqəmlə bütün Azercell nömrələrinə zəng edə bilərəm?
GEN-04 051-lə başlayırsa mütləq Azercell-dir?
TAR-01 Danışıq dəqiqələrini GB ilə əvəz eləmək olar?
TAR-02 Tarifimi dəyişsəm işlətmədiyim dəqiqələr itəcək?
TAR-03 DigiMax-a keçəndə ayrıca aldığım internet yanır?
TAR-04 Kampaniya ilə ucuzlaşdırılmış tarifə keçmişəm, yenə güzəşt olacaq?
DM-01 DigiMax gündəlik gecə saat neçədə sıfırlanır?
DM-02 Bir həftəlik Digimaxda danışığa nə qədər vaxt verilir?
DM-03 Digimax 3GB paketinə aid açar söz hansıdır?
DM-04 5 GB DigiMax WhatsApp zənglərinə də çatır?
DM-05 Digimax 10 giga sosial şəbəkələrə nə verir?
DM-06 Digi Max 25 GB-da YouTube varmı?
DM-07 DigiMax üçün açar sözü hansı nömrəyə yollamalıyam?
PP-01 Premium+ 60 GB-da xaricdə işlətməyə neçə GB var?
PP-02 Premium Plus 100GB neçə dəqiqə verir?
PP-03 Premium+ ilə loyallıq proqramına avtomatik daxil oluram?
TAR-05 Balansım yetməyəndə tarif avtomatik uzadılır?
TAR-06 DigiMax-ı təzədən qoşsam bugünkü bonuslar qalacaq?
TAR-07 DigiMax Günlük özüm yeniləyə bilirəm?
TAR-08 Ölkə daxili dəqiqələrdən şəhər nömrəsinə istifadə edə bilərəm?
OLD-01 Tarif dəyişsəm köhnə SuperSənə geri dönmək olur?
OLD-02 SuperSən dörd giqa aylıq neçəyədir?
OLD-03 22GB SuperSən nə qədər danışıq verir?
OLD-04 Köhnə Premium 75 GB neçəyə başa gəlir?
OLD-05 Sadə 8-də hansı bonuslar var?
OLD-06 Gənc Ol həftəliyin aylıqdan fərqi nədi?
OLD-07 Bölgə tarifinin qiyməti hələ də 2 manatdır?
NET-01 3 giqa əlavə internet neçə günə bitir?
NET-02 6GB üçün 2525-ə nə yazım?
NET-03 12 GB neçəyə başa gəlir?
NET-04 30 GB əlavə paket hansı kodla aktiv olur?
NET-05 56 qb netin qiyməti?
NET-06 Ayda altı manata olan 1,5 GB-ı yenidən qoşa bilərəm?
NET-07 28 günlük paketin yenilənməsini necə söndürüm ki trafik yanmasın?
NET-08 Paket vaxtı dolmamış qurtarsa, 1 MB neçəyə gedir?
NET-09 Şirkət nömrəmə 2 GB həftəlik düşür?
NET-10 7 günlük paketin yenilənməsini ləğv edib qalanı saxlamaq istəyirəm.
NET-11 Stop həftə yazsam internetim silinir?
NET-12 350 MB günlük hansı kodla açılır?
NET-13 Günə bir yarım GB nə qədərdir?
NET-14 Günlük internet qalsın amma daha təzələnməsin necə edim?
NET-15 Günlük interneti elə indi bağlamaq üçün nə yazım?
NET-16 Saatlıq limitsizdə sürətə məhdudiyyət qoyulur?
NET-17 3 saat ərzində limitsiz istifadə neçə manatdır?
NET-18 Limitsiz paketi alsam aylığın başına nə gələcək?
NET-19 Təhsil paketi Zoom-da işləyir?
NET-20 Bir günlük Teams paketi neçə qəpikdir?
NET-21 100 GB təhsil internetinin müddəti nə qədərdi?
NET-22 Təhsil internetindən imtina əmri nədir?
NET-23 Şənbə və bazar üçün limitsiz paketə qoşulmaq olar?
NET-24 6 GB-dan 3 GB-a düşmək üçün neçəsini işlətməliyəm?
NET-25 İki internet paketi aktivdirsə hər ikisi təzələnir?
NET-26 Paketin istifadə etmədiyim hissəsi gələn aya qalır?
NET-27 Paket sifariş etmişəm, SMS gəlmədən istifadə edə bilərəm?
NET-28 Qalan meqabaytımı hansı əmrlə öyrənim?
NET-29 Bütün internet paketlərini bir dəfəyə necə ləğv edim?
NET-30 Telefonum interneti çox yeyir, necə azaldım?
NET-31 Nömrəmə internetlə bağlı güzəştli təklif gəlib, şərtlər haradadır?
BAL-01 Balansımı pul çıxmadan yoxlaya bilərəm?
BAL-02 *111*1*7# yığanda neçəyə düşür?
BAL-03 1005-ə boş mesaj atanda nə gəlir?
BAL-04 Rominqdə 2112-yə yazsam əlavə pul tutulur?
BAL-05 Aldığım danışıq kartının işlənib-işlənmədiyini hardan bilim?
BAL-06 Balans haqda mesajlar rus dilində gəlsin, necə edim?
BAL-07 Balans haqqında gələn SMS telefonda qalır?
TAR-09 Hansı tarifdə olduğumu tətbiqdə necə görə bilərəm?
PAY-01 Xəttimə 8 manat vursam neçə gün işləyəcək?
PAY-02 50 AZN balans artıranda nömrə nə qədər müddət açıqdır?
PAY-03 Terminaldan pul ödəmişəm, hələ hesabımda görünmür.
PAY-04 13 rəqəmli kart kodunu necə yığmaq lazımdır?
PAY-05 Rominqdə danışıq kartından istifadə etmək olur?
PAY-06 Konturu üç dəfə yanlış vurdum, nə edim?
PAY-07 Asan İmza ödənişi xətti açıq saxlayır?
LINE-01 Tarifin pulunu ödəməsəm nömrəmin aktivliyi necə hesablanır?
GEN-05 Əvvəlki balansın üstünə az məbləğ yükləyəndə köhnə məbləğ də sayılır?
LINE-02 Tarifi yeniləsəm xətt nə vaxtadək açıq qalır?
LINE-03 Mənə zəng gəlir amma özüm yığa bilmirəm, birtərəfli xətt belə olur?
LINE-04 Birtərəfli bağlanmış nömrəni açmaq üçün minimum neçə manatdır?
LINE-05 Xəttim bağlanandan neçə gün sonra nömrəni itirə bilərəm?
LINE-06 Nömrənin vəziyyətini tətbiqdən yoxlamaq mümkündür?
SUP-01 Çatda necə canlı adamla danışım?
SUP-02 *1111-ə uzun zəng bahadırmı?
SUP-03 Premium müştəriyəm, *1111 məndən pul tutur?
SUP-04 Ev telefonundan sizə necə zəng edim?
SUP-05 Şikayət üçün hansı e-mailə yazmalıyam?
SUP-06 Azercell-in mərkəzi ofisi hardadır?
TAR-10 Pulum çatır, amma tarifə keçə bilmirəm. Nə edim?
ROAM-01 Səfərə çıxmazdan qabaq rominqi hardan açmalıyam?
ROAM-02 Xaricdəyəm, telefon heç bir şəbəkə tapmır.
ROAM-03 Xaricdə operatoru əl ilə seçdim, alınmadı.
ROAM-04 Gürcüstanda nömrəmə mesajlar çatmır.
ROAM-05 Səfərdə netə girmədən balansdan pul gedir.
ROAM-06 Türkiyədə hansı operatorla razılaşmanız var?
ESIM-01 Cihazımın eSIM-i dəstəklədiyini hardan biləcəm?
ESIM-02 eSIM-ə keçəndə dəqiqələrim və meqabaytlarım qalacaq?
ESIM-03 iPhone-da eSIM QR-ını haradan oxudum?
ESIM-04 eSIM QR kodunun etibarlılıq müddəti neçə aydır?
ESIM-05 eSIM üçün QR kağızını itirmişəm.
ESIM-06 eSIM dublikatı ilk dəfə pulludur?
ESIM-07 Telefonumu oğurlayıblar, eSIM-i necə bərpa edim?
SIM-01 SİM kartım sınıb, yenisini almaq neçəyədi?
SIM-02 Əcnəbiyəm, SIM dublikatı üçün hansı sənədlər lazımdır?
SIM-03 Başqa biri etibarnamə ilə SIM-i dəyişə bilər?
ESIM-08 eSIM-dən adi karta dönmək istəyirəm.
MIG-01 Fakturalı nömrəmi fakturasıza çevirəndə kontaktlar silinir?
MIG-02 Fakturalıdan fakturasıza keçməyə hansı kağızlar lazımdır?
MIG-03 Xətt növünü mənim yerimə başqası dəyişə bilər?
ID-01 Asan İmzanı ilk dəfə hardan əldə edim?
ID-02 Sahibkar üçün ASAN imza nə qədər tutur?
ID-03 Nömrə şirkətindir, ASAN imza üçün nə təqdim etməliyəm?
ID-04 Asan İmza sertifikatının vaxtını SMS ilə uzatmaq olur?
ESIM-09 Fiziki kartdakı Asan İmzamı eSIM-ə köçürsəm neçəyə olar?
ESIM-10 eSIM-də ASAN İmzanın PIN-i tutulub, PUK varmı?
OFF-01 Asan İmzanı bağlatdırmaq üçün hara gedim?
OFF-02 Asan İmzanı ləğv edəndə sertifikat da silinir?
KIN-01 Kinon Plus ayda neçə manatdır?
KIN-02 Kinonun verdiyi 5GB ilə başqa saytlara girim?
KIN-03 Aylıq Kinon Plus-ı hansı kodla qoşum?
KIN-04 Kinon tətbiqini sildim yenə də pul çıxır.
KIN-05 Viju üçün gündəlik yox aylıq ödəniş nədir?
KIN-06 Setanta Sports abunəliyini necə dayandırım?
KIN-07 Kinona televizordan baxmaq mümkündür?
YAN-01 Yandex Plus-a kitablar da daxildir?
YAN-02 Yandex Plus pulsuz ayı bir də götürmək olar?
YAN-03 Yandex Plus-a iOS tətbiqindən yazıla bilərəm?
YAN-04 Yandex Plus aylığa SMS ilə necə qoşulurlar?
YAN-05 Yandex ID olmadan abunə aktivləşər?
YAN-06 Yandex musiqi abunəsini bağlamaq istəyirəm.
YAN-07 Yandex mahnılarını internet olmadan dinləyə bilərəm?
VAS-01 Üçüncü tərəf abunəliklərini tətbiqdə silmək olur?
VAS-02 BG Mobile-dan bütün abunələri birdəfəlik dayandırım.
VAS-03 Krossvorddan hər gün nə qədər pul çıxır?
VAS-04 Balans oyununun abunəliyini necə kəsim?
VAS-05 Intellic-də bütün pullu xidmətləri bağlamaq istəyirəm.
VAS-06 Tapmacanı dayandırmaq üçün hara yazım?
VAS-07 Foto Prizi necə ləğv edim?
VAS-08 SMS Balans oyununda cavab neçəyədir?
VAS-09 Beat Media-nın əlaqə nömrəsi lazımdır.
VAS-10 LikemeChat abunəliyini nə ilə dayandırım?
VAS-11 IVR Radio üçün stop sözünü hara göndərim?
VAS-12 Rusça Danış xidmətindən çıxmaq üçün kod var?
VAS-13 MobiClub-dan necə çıxım?
VAS-14 Söz Oyunu hər gün məndən nə qədər tutur?
VAS-15 Brandsbox-a aylıq ödənişi ləğv etmək istəyirəm.
FIB-01 Bir illik müqavilə bağlasam Aztelekom modemi pulsuz verir?
FIB-02 ADSL-dən optikaya keçid hansı qiymətədir?
FIB-03 Aztelekom-a qoşulmaq üçün evdə qeydiyyatım olmalıdır?
FIB-04 Optik internetin çəkilməsi neçə iş günü aparır?
FIB-05 Aztelekom 250 Mbit internet və telefon ayda neçəyədir?
FIB-06 Ev interneti ilə TV birgə 500 Mbit neçə manatdır?
FIB-07 Aztelekom üç xidmət birlikdə neçə manatdır?
"""

PARAPHRASES = """
GEN-04 051-lə başlayan nömrə mütləq Azercell olur?
GEN-03 Tarifdaxili dəqiqələrimi başqa tarifdə olan Azercell nömrəsinə zəng edəndə də işlədə bilərəm?
TAR-02 digimaxa kecsem kohne tarifden qalan deqiqelerim yanacaq?
TAR-08 Evə 012 ilə zəng vursam, DigiMax dəqiqələrimdən gedər?
DM-05 10 gb-liq digimaxda instaya ayrica internet verirler?
OLD-01 Gənc Ola indi təzədən yazılmaq olur?
NET-06 6 manatlıq aylıq bir yarım gigalıq paket niyə siyahıda yoxdu?
NET-18 Bir saatlıq limitsiz götürsəm, aylıq internetim batacaq?
NET-19 tehsil paketiyle teamsda muellime fayl ata bilerem?
NET-25 İki internet paketim var, vaxtı çatanda ikisinin də pulu çıxacaq?
NET-30 Telefonumda meqabaytlar su kimi gedir, necə az işlədim?
BAL-06 balansa baxanda cavab rusca gelir onu nece azerbaycanca edim?
PAY-06 Kontur kartının kodunu 3 dəfə düz yığmamışam, indi pul vura bilmirəm, nə edim?
LINE-05 Nömrəm birtərəfli bağlanıb, nə qədər vaxtım var ki, tamam əldən çıxmasın?
SUP-04 simsim ucun ev telefonundan musteri xidmetlerine nece zeng vurum?
ROAM-04 Gürcüstandayam, rominqi açmışam amma mənə mesaj gəlib çatmır, nəyə baxım?
ROAM-05 Xaricə gedəndə telefon özü internetə girib pul çıxmasın deyə nəyi bağlayım?
ESIM-01 hardan bilim telefonum esim goturur ya yox?
ESIM-05 Yeni telefona keçirəm, eSIM-in QR-ını itirmişəm, köhnə telefondan indi silim?
ESIM-08 esimden adi plastik sim karta qayitmaq nece manata basa gelir?
SIM-03 Nömrə atamın adınadır, onun yerinə mən gedib dublikat çıxarda bilərəm?
MIG-01 Fakturalıdan SimSim-ə keçsəm, kartda saxladığım telefon nömrələri qalır?
ID-02 Fərdi sahibkaram, Asan İmzaya hər ay nə qədər verməliyəm?
ESIM-10 esimde asan imzanin pinini sehv yazdim bloklandi puk kodunu hardan tapim?
KIN-04 Kinonu telefondan silmişəm, niyə hələ də pul tutur?
KIN-02 Kinon Plus-la gələn 5 GB-ı YouTube-da işlədə bilərəm?
YAN-02 yandex plusun pulsuz ayindan ikinci defe yararlanmaq olur eyni nomreyle?
VAS-08 SMS Balans oyununda hər cavabıma görə də pul çıxır?
FIB-02 Evdə Aztelekom ADSL var, optikə keçəndə modemə və çəkilişə nə qədər ödəyəcəm?
FIB-06 aztelekomda 250 meqabit internet televiziyayla bir yerde neceyedi, telefon lazim deyil?
"""


class RetrievalRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, AYDIN_PROVIDER="qwen", AYDIN_OLLAMA="off", AYDIN_EMBED_MODEL=""):
            cls.kb = Knowledge()

    def check_questions(self, fixture):
        labels = []
        for case in fixture.strip().splitlines():
            sid, question = case.split(" ", 1)
            labels.append(sid)
            with self.subTest(question=question):
                ranked = self.kb.search(question, limit=1)
                self.assertTrue(ranked)
                self.assertEqual(ranked[0][0], sid)
                answer = self.kb.answer(question)
                self.assertIsNotNone(answer)
                self.assertEqual(answer["source_ids"][0], sid)
                self.assertTrue(answer["reply"].strip())
                self.assertFalse(any(x.startswith("HP-") for x in answer["source_ids"]))
        return labels

    def test_questions_in_full_dialogue(self):
        from ayla.dialogue import respond

        fixtures = json.loads(
            (Path(__file__).resolve().parents[1] / "kit/accounts.json").read_text("utf-8")
        )
        account = dict(fixtures["split"], version=1, account_id="fixture")
        with patch("ayla.dialogue.KB", self.kb):
            for fixture in (COVERAGE, PARAPHRASES):
                for line in fixture.strip().splitlines():
                    key, q = line.split(" ", 1)
                    state = {}
                    with self.subTest(question=q):
                        result = respond(
                            dict(message=q, request_id="faq", session_id="suite"), account, state
                        )
                        self.assertNotIn("pending", state)
                        self.assertIn(key, result["source_ids"])

    def test_public_catalogue(self):
        labels = self.check_questions(COVERAGE)
        self.assertCountEqual(labels, [k for k in self.kb.docs if not k.startswith("HP-")])

    def test_conversational_variants(self):
        self.assertEqual(len(self.check_questions(PARAPHRASES)), 30)

    def test_ambiguous_keywords(self):
        for question in (
            "Telefonun 12 GB RAM dəstəyi var?",
            "30 GB-lıq kompüter yaddaşı var?",
            "14 günlük 6 GB var?",
            "Səsli poçtumu necə dinləyim?",
            "Tbilisidə hava necədir?",
            "Gürcüstanda hava necədir?",
            "Ev telefonum xarabdır",
            "Python-da hesablamanı necə edirlər?",
            "İnternetdən mənə danış",
            "E-mail parolumu bərpa et",
        ):
            with self.subTest(question=question):
                self.assertIsNone(self.kb.answer(question))
        self.assertEqual(self.kb.answer("SMS balans sorğusu pulsuzdur?")["source_ids"][0], "BAL-01")
