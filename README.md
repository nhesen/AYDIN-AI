# DigiCell · DigiMinds

DigiCell layihənin adıdır; DigiMinds komandanın, T01 isə rəsmi təhvil kodunun adıdır.
Kod paketi digicell/, interfeys DigiCell_App/, yeni sazlamalar DIGICELL_* adlanır.
Əvvəlki sazlama açarları keçid uyğunluğu üçün qəbul edilir; yeni açar ayrıca
verilibsə ona üstünlük verilir. Saxlanmış sessiya/ödəniş açarları və disk qovluğu
dəyişdirilmir. Köhnə brauzer sessiyası və tema seçimi yeni açarlara keçirilir,
köhnə interfeys keşi təmizlənir.

Yalnız OpenAI API istifadə edən Azərbaycan dilində mobil xidmət köməkçisi. DigiCell tarif və internet paketlərini müqayisə edir, sınaq hesabının qalığını yoxlayır və ödəniş bölgüsünü göstərir. Aktivləşdirmə üçün ayrıca razılıq tələb olunur.

## Başlamaq üçün

| Məqsəd | Windows | Terminal |
| --- | --- | --- |
| Lokal nümayiş | [BASLA.cmd](BASLA.cmd) | `python run.py --openai` |
| Yarış API-si | [EVENT.cmd](EVENT.cmd) | `python run.py --event --openai` |

Python 3.12 tövsiyə olunur. Windows skriptləri virtual mühiti hazırlayır. Terminalda əvvəlcə `python -m venv .venv` icra et, mühiti aktivləşdir və `python -m pip install -r requirements.txt` işlət.

- **Lokal nümayiş.** `HP_URL` təyin edilmədikdə simulyator avtomatik başlayır. [DigiCell](http://127.0.0.1:8080/) interfeysi brauzerdə açılır. Portlar məşğuldursa `--port 8081 --service-port 8766` əlavə et.
- **Model.** Standart OpenAI profili GPT-6 Luna, Fast, Low-dur. `OPENAI_API_KEY` dəyərini terminalın gizli sorğusuna və ya serverin məxfi dəyişəninə daxil et. API və embedding sorğuları xərc yarada bilər.

## Layihənin quruluşu

| Yol | Təyinat |
| --- | --- |
| [digicell/](digicell/) | FastAPI, dialoq, hesab, ödəniş və axtarış |
| [DigiCell_App/](DigiCell_App/) | `BASLA.cmd` ilə açılan, lokal `/ui` API-si ilə işləyən interfeys |
| [kit/API.md](kit/API.md) | HackProp protokolu və sınaq xidməti |
| [data/](data/) | Əvvəlcədən hesablanmış açıq bilik indeksi |

Lokal rejimdə `/` yolu `/static/index.html` səhifəsini açır. Bu ünvanda Fəridin [DigiCell dizaynı](https://github.com/nhesen/DigiCell/commit/357b88e7271a4af43f0ced0a697c7e349cebff3c) işləyir. Təhvil arxivinə də həmin interfeys daxildir. Balans, paketlər, təsdiq və qəbzlər üçün lokal server işləməlidir. Səsli mesaj mikrofonla yazılır və ya audio faylından seçilir (uzun yazılar hissələrə bölünür). Söhbət və dəqiqə üzrə səsli sorğu sayı məhdudlaşdırılmır. Hər hissə ayrıca emal olunur. İstifadəçi “Mətnə çevir” seçdikdə serverdəki OpenAI `gpt-transcribe` modeli Azərbaycan dili (`az`) və telekom terminləri ilə transkripsiya edir. Səs yazısı bazada saxlanmır. Tanınan mətn redaktə edilir, sonra çata əlavə olunur; avtomatik göndərilmir və alış təsdiqləmir. Mikrofon HTTPS və ya localhost tələb edir; serverdə `OPENAI_API_KEY` olmalıdır. Səs keyfiyyəti, aksent və fon səsi nəticəyə təsir edə bilər. Şəkillər yalnız cihazda göstərilir. Yarış serverində lokal interfeys bağlıdır.

Tam GitHub nüsxəsində `tests/` sınaqları, `tools/` isə yoxlama və paketləmə vasitələrini saxlayır. Əlavə Windows seçimləri `tools/windows/` qovluğundadır. Fast rejimi üçün [OPENAI.cmd](tools/windows/OPENAI.cmd) istifadə et.

## Qiymətləndirmə serveri

Docker ilə və ya `python -m digicell.event` əmri ilə başladılır. [railway.json](railway.json) serverin hazırlığını `GET /ready` ilə yoxlayır. `GET /health` tətbiqin vəziyyətini göstərir. Canlı hesab xidməti ilə əlaqəni ayrıca yoxlamaq lazımdır.

Təşkilatçıya tətbiqin **HTTPS POST /chat** ünvanı verilir. Sorğuda `session_id`, `request_id`, `message` və həmin mesaja aid `account_token` gəlir. Cavab `reply` və `source_ids` sahələrindən ibarətdir. Token və sorğu gövdəsini jurnala yazma.

| Parametr | İstifadə |
| --- | --- |
| `HP_URL` | Yarışda standart baza ünvanı `https://related-chair-salvaging.ngrok-free.dev` olur. Sonuna yol əlavə etmə. |
| `DIGICELL_PRACTICE=0` | Yarış rejimində lokal demo və sınaq marşrutlarını bağlayır. |
| `REDIS_URL` | Bir neçə proses və ya replika üçün ortaq sessiya yaddaşıdır. |
| `DIGICELL_STATE_DIR` | Redis istifadə olunmadıqda bir hostda sessiyalar üçün yazıla bilən qovluqdur. |
| `DIGICELL_OPENAI_PROFILE` | Modeli və düşünmə səviyyəsini seçir. Standart seçim `gpt-6-luna:low` olur. |
| `DIGICELL_VECTOR_MODE` | OpenAI ilə `run.py` və `digicell.event` standart olaraq `hybrid` seçir. Vektorları söndürmək üçün `off` seç. |

[.env.example](.env.example) nümunədir. Proqram bu faylı avtomatik oxumur. Lokal sınaq üçün `/practice/*` marşrutları yalnız iştirakçı paketindəki hesab xidmətində mövcuddur.

## Bilik bazası

Hibrid rejimdə 153 açıq bölmənin 512 ölçülü `text-embedding-3-large` vektoru istifadə olunur. Səkkiz daxili qayda, istifadəçi mesajları, sessiyalar və ödənişlər bu indeksə daxil edilmir. Vektorlar təxminən 306 KiB tutur. Hər proses öz yaddaşında FAISS ilə dəqiq axtarış aparır. Sorğu zamanı sənədlərin vektorları yenidən hesablanmır.

1. Hər proses `data/knowledge.npz` faylını bir dəfə oxuyur. Arxivi açmazdan əvvəl onun SHA-256 dəyərini `data/knowledge.sha256` ilə tutuşdurur. Sonra mətnləri, modeli, ölçünü, mənbə sırasını və vektorların normallaşdırılmasını yoxlayır. Uyğunsuzluq varsa, proses işə düşmür.
2. Sessiyalar üçün `REDIS_URL` təyin edilməsi vektor indeksinə təsir etmir. Redis əlçatmaz olduqda indeks ayrıca yüklənə bilir, amma sessiya xidməti yeni lokal yaddaşa keçmir və tətbiq hazır hesab edilmir.
3. Geri qayıtmaq üçün tətbiqin əvvəlki versiyasını öz indeks faylları ilə birlikdə yerləşdir. Redis-i təmizləməyə ehtiyac yoxdur.

Mətn axtarışı və FAISS nəticələri birləşdirilir. Vektor sorğusu alınmadıqda mətn axtarışı işləyir. Paketdəki indeksi `python -m digicell.vector_store verify` əmri ilə ödənişsiz yoxlamaq olar.

## Yoxlama və təhvil

Dələduzluq yoxlaması DigiCell-in mövcud söhbətindədir. “Bu mesajı dələduzluq baxımından yoxla: ...” yazın və ya mövcud şəkil düyməsindən istifadə edin. Söhbətdəki təzyiq, kod istəyi, saxta domen və pul tələbi birlikdə qiymətləndirilir. OpenAI-yə yalnız qapalı lüğətdəki ümumi sözlər və risk siqnalları ötürülür; xam mesaj, keçid, şəkil və hesab məlumatı ötürülmür. Nəticə şəxsiyyət və ya təhlükəsizlik zəmanəti deyil. AI cavab vermədikdə lokal yoxlama və onun məhdudiyyəti göstərilir.

Yüksək risk zamanı bu söhbətdə alış dayandırılır və əvvəlki təsdiq ləğv olunur. Balans və aktiv paketlər oxuna bilər. “Şübhəli söhbəti dayandırdım, alışa qayıdaq” yazıldıqdan sonra yeni paket seçimi və ayrıca təsdiq tələb olunur. Bu mexanizm kənar bank hesabını bloklamır.

Şəkil oxuma yalnız lokal sınaq interfeysindədir, `/ui/ocr` real event rejimində bağlıdır. Pillow və sistemdə Tesseract OCR (`eng` dili) tələb olunur: Ubuntu üçün `sudo apt-get install tesseract-ocr`; Windows-da Tesseract `PATH`-da və ya `C:\Program Files\Tesseract-OCR\tesseract.exe` ünvanında olmalıdır. Oxuyucu yoxdursa, mətnin əl ilə köçürülməsi təklif edilir. Maksimum 1 MB / 8 milyon piksel qəbul edilir, şəkil fayla və modelə yazılmır. Azərbaycan hərfləri səhv oxuna bildiyindən istifadəçi mətni yoxlayıb özü göndərir.

Brauzer telefon zəngini və qarşı tərəfin kimliyini avtomatik təsdiqləmir. “Demo zəng yoxlaması” yalnız lokal sınaqda aydın **DEMO** etiketi ilə zəng zamanı alışın dayandırılmasını göstərir. Real zəng identifikasiyası üçün operatorun etibarlı server inteqrasiyası və mobil tətbiq bağlantısı ayrıca tələb olunur.

Aşağıdakı əmrlər tam GitHub nüsxəsində işləyir. Onlar üçün canlı API açarı lazım deyil.

Ödənişdən dərhal əvvəl sessiya kilidinin hələ həmin işçiyə aid olduğu həm SQLite,
həm də Redis-də yoxlanılır. Vaxtı bitmiş işçi kilidi bərpa edib ödəniş göndərə bilməz.
Büdcə limiti uğurlu alışdan və itən cavabın qəbzlə bərpasından sonra da saxlanır;
istifadəçi onu ayrıca dəyişə və ya ləğv edə bilər. Shield əvvəlki alışın qeyri-müəyyən
nəticəsini “ödəniş edilmədi” kimi göstərmir. Qəbz yoxlaması yeni alışa qoyulan
məhdudiyyəti götürmədən işləyir.

Shield scam məlumatı ilə birlikdə verilən ayrıca balans, aktiv paket və tarif suallarını
autentifikasiya olunmuş hesabdan və rəsmi mənbələrdən cavablandırır. Alış bloklaması qalır.
Aktivləşmədən sonra işçi dayansa, növbəti sorğuda saxlanmış təklif və qəbz dəqiq
tutuşdurulur; yeni aktivləşmə göndərilmir. Açıq yeni tövsiyə və mövzu dəyişikliyi
köhnə istifadə seçimlərini sıfırlayır, büdcə və balansda saxlama şərtlərini saxlayır.

```sh
python -m unittest discover -s tests -q
python -m tests.e2e
python -m tests.scenarios
python tools/check_acceptance.py
node tests/ui.cjs
node tests/optimizer.cjs
```

Brauzer sınağı üçün Playwright və Chromium quraşdırılmış mühitdə `DIGICELL_PROVIDER=openai OPENAI_API_KEY=` ilə açarsız lokal serveri işə salıb `node tests/ui_recovery.cjs` əmrini işlət.
Sınaq yalnız practice serverinin `/health` cavabında `paid_api_enabled: false` olduqda davam edir.
`tools/check_acceptance.py` standart offline rejimdə açarı silir; ayrıca `--live` verildikdə mövcud açarı saxlayır və API xərci yarada bilər.

Yük sınaqları üçün `python -m tests.load_chat --backend sqlite` və ya lokal `redis-server` quraşdırıldıqda `python -m tests.load_chat --backend redis` işlət. Nəticələr sınaq mühitinə aiddir.

Təmiz nüsxə yaratmaq üçün `python tools/package_event.py dist` işlət. `dist` əvvəlcədən mövcud olmamalıdır. `dist/T01.zip` yalnız icazəli faylları ehtiva edir. Təhvildən əvvəl serverdə və arxivdə eyni koddan, indeksdən və model parametrlərindən istifadə edildiyini yoxla. Komanda kodu T01, adı DigiMinds-dir.

## Mənbələr və istifadə edilmiş işlər

- HackProp 2026 Team Submission Kit, 19.12.2026 buraxılışı. Xidmət faktları və sınaq hesabları təşkilatçıların materiallarına əsaslanır.
- Arxitektura üçün baxılan nümunələr — [Kermits](https://github.com/ifurkanatasoy/TEKNOFEST2025-1st-Place-TDDI), [TürkLogos](https://github.com/2025-BERTEMaL-SenaryoKategorisi/TurkLogos-SenaryoKategorisi), [ALFAI](https://github.com/ALFAINLP/TDDI_2025_ALFAI), [AgentSWE](https://github.com/soumya-batra/tau2-agentbeats) və [tau²-Bench](https://github.com/sierra-research/tau2-bench).
- Paket müqayisəsi, diaqnostika və alışın yoxlanması üçün [Wisal](https://github.com/SulaimanAlluhaib/wisal), [LinkCortex](https://github.com/moayd0124-debug/linkcortex), [Proto](https://proto.cx/workflows/check-data-balance-and-buy-bundles-through-ai-chat/) və [HAYYAK](https://github.com/hsa990/hayyak-v2) nümunələrinə baxılıb. Layihənin tətbiq məntiqi bu yarış üçün yazılıb.
- DigiCell App [Inter](DigiCell_App/assets/Inter-OFL.txt) şriftindən istifadə edir.
- Kodlaşdırma və testlərin hazırlanmasında OpenAI Codex istifadə olunub. Bu, HackProp üçün sınaq tətbiqidir və real operator əməliyyatı icra etmir.

## DigiCell operator paneli

Lokal sınağı `python run.py` ilə başlatdıqda terminalda `/admin` ünvanı və müvəqqəti giriş açarı görünür. Uzunmüddətli giriş üçün serverdə `DIGICELL_ADMIN_TOKEN` dəyişəninə ən azı 32 təsadüfi ASCII hərf və rəqəm verin. Açarı repoya, URL-ə və ya mesajlara yazmayın. Token təyin olunmayıbsa, panel standart olaraq sönülüdür.

Railway-də `digicell-api` xidmətinin Variables bölməsindəki `DIGICELL_ADMIN_TOKEN` ilə `/admin` səhifəsinə daxil olun. Panel açarı yalnız səhifənin yaddaşında saxlayır.

- Müştəri iki uğursuz dəqiqləşdirmədən sonra və ya “Operator üçün xülasə hazırla” sorğusu ilə qısa xülasə ala bilər. “Xülasəni operatora göndər” seçimi son xülasəni daxili növbəyə ötürür. Tam dialoq göndərilmir. Növbədə ən çox 200 müraciət 6 saat görünür. Bu, canlı operatora qoşulma yaratmır.
- İnternet diaqnostikası xəttin statusunu və paket faizini yoxlayır. Tətbiq üzrə MB, son istifadə tarixi və aylıq tarixçə hesab API-sində yoxdur. Fərdi tövsiyələr müştərinin bildirdiyi həcmə, vərdişlərə, müddətə, büdcəyə və balans şərtlərinə əsaslanır. Alış üçün ayrıca təklif və təsdiq lazımdır.
- Panel 15 dəqiqədə hər mövzu və kateqoriya üzrə fərqli söhbətləri sayır. 3 müraciətdə artım, 10 müraciətdə yüksək sıxlıq göstərilir. Kartdan balans artırma və köçürmə ayrıca təsdiqlənir. Təsdiq və bərpa bildirişləri həmin mövzuya aid söhbətlərə çatır.
- Tarif elanı qiyməti, ümumi trafiki və qüvvəyə minmə tarixini Bakı vaxtı ilə müqayisə edir. Gələcək elanı ləğv etmək olur. Hər tarif üçün son 32 qeyd saxlanılır. Reyestr son yazılışdan bir il sonra silinir. Elanlar məlumat məqsədi daşıyır və təşkilatçının ödəniş sisteminə dəyişiklik etmir.
- Lokal DigiCell söhbəti açıq olanda bildirişləri 15 saniyədən bir yoxlayır. Railway-də tədbirin `/chat` müqaviləsi saxlanır. Bildiriş növbəti uyğun cavabda gəlir. SMS və telefon bildirişi göndərilmir.

Qiymət və müddət suallarında rəsmi buraxılışdakı bilik bazası əsas götürülür. DigiCell operatorunun elanları ayrıca göstərilir və rəsmi mənbədə təsdiqlənməyibsə bu qeyd olunur. Elan qiyməti əsas tarifin mənbə qiymətini dəyişdirmir. Fərdi tövsiyələrdə gündəlik və həftəlik sərfiyyat tələb edilən müddətə hesablanır. Büdcə dəyişəndə əvvəl bildirilmiş həcm və müddət şərtləri saxlanılır.

