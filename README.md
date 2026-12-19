# AYDIN AI · Ayla

HackProp 2026 üçün Azərbaycan dilində fakturasız xətt köməkçisi. Ayla cari tarifi və balansları oxuyur, uyğun əlavə internet paketini seçir, alışdan sonrakı qalığı hesablayır və ayrıca təsdiqdən sonra sınaq hesabında paketi aktivləşdirir. Bütün ödənişlər şərtidir.

## Windows-da başla

1. ZIP-i ayrıca qovluğa çıxar və ya repozitoriyanı klonla. Python 3.10 və ya daha yeni versiya lazımdır.
2. Hazırkı OpenAI sınağı üçün **OPENAI.cmd** faylını aç. Lokal rejim üçün **BASLA.cmd** seç. İlk işə salmada Python paketləri internetdən quraşdırılır. Lokal hesab xidməti və FastAPI birgə başlayır. Brauzer avtomatik açılmasa [Ayla](http://127.0.0.1:8080/) ünvanına keç.
3. Dayandırmaq üçün konsolda Ctrl+C bas. Adi lokal rejimdə hər yeni işə salma təmiz sınaq hesabları ilə başlayır.

### OpenAI ilə sınaq

| Windows | Model | Sürət rejimi | Bir sorğu ilə ölç |
| --- | --- | --- | --- |
| `OPENAI.cmd` | GPT-6.3 Astra | [Fast](https://developers.openai.com/api/docs/guides/fast-mode) | `.\OPENAI.cmd --check-openai` |
| `ULTRAFAST.cmd` | GPT-6.2 Astra | [Ultrafast](https://developers.openai.com/api/docs/guides/ultrafast-mode) | `.\ULTRAFAST.cmd --check-openai` |

[GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) Fast rejimini dəstəkləyir. Ultrafast üçün GPT-6.2 Astra seçilir. Hər iki rejimdə `reasoning.effort=low` tətbiq olunur. Seçimi dəyişmək üçün işləyən serveri Ctrl+C ilə bağla və uyğun faylı aç. Rejimlər arasında avtomatik keçid yoxdur.

`OPENAI.cmd` əvvəlcə kompüterdəki `OPENAI_API_KEY` dəyişənini yoxlayır. Açar təyin edilməyibsə, terminalda gizli soruşulur. Həmin sahəyə öz açarını daxil edib Enter bas. Yazdığın simvollar görünmür. Açar fayla yazılmır. Açarı söhbətə, skriptə və ya GitHub-a əlavə etmə.

1. Ana səhifənin aşağısında **OpenAI sınağı** düyməsini aç.
2. **DigiMax sualını sına** seç. Bu, yeni söhbətdə nümunə sorğu göndərir. Eyni sualı söhbətdə özün də yaza bilərsən.
3. Uğurlu seçimdə cavabın altında **Mənbəni OpenAI seçdi**, API-nin bildirdiyi rejim, gözləmə vaxtı və bölmənin kodu görünür. Yaddaşdan gələn cavab ayrıca işarələnir. Model mövzunu dəqiqləşdirmək istəyə və ya xidmət əlçatan olmadıqda tətbiq xəbərdarlıq göstərə bilər.

Cədvəldəki yoxlama əmrlərini PowerShell-də işə salmaq olar. Hər əmr bir sorğu göndərir, seçilmiş modeli, tələb olunan rejimi, serverin bildirdiyi faktiki rejimi və vaxtı göstərir. Faktiki rejim cavabda yoxdursa, bu qeyd olunur. Yoxlama əmri keşdən istifadə etmir və serveri açmır. Adi işəsalma avtomatik API sorğusu göndərmir. [API istifadəsi](https://developers.openai.com/api/docs/quickstart) ayrıca ödənişlidir.

### Qwen-ə keçid

OpenAI ilə işləyən serveri Ctrl+C ilə bağla. Lokal model üçün [Ollama](https://ollama.com/download/windows) tətbiqini açıb **MODEL.cmd** faylını işə sal. Qwen3 4B yüklənəcək. Semantik axtarış üçün əlavə `bge-m3` modelini Y ilə seçmək olar. Skript tətbiqi həmin parametrlərlə başladır. Əvvəlki serveri öncədən dayandır. Model əlçatan olmayanda axtarış BM25 və mövzu qaydaları ilə davam edir.

### Terminaldan işə salmaq

```sh
python -m venv .venv
```

Windows PowerShell üçün aşağıdakı əmrlər aktivləşdirmə skripti tələb etmir.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Linux və macOS üçün aşağıdakı əmrləri işlət.

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py --no-browser
```

Yuxarıdakı `run.py` əmrinə `--openai` əlavə etmək OpenAI sınağını açır. `--check-openai` yalnız bir bağlantı sınağı işlədir. Standart seçim `qwen`-dir. Təkcə açarın mövcudluğu xarici sorğuları aktivləşdirmir.

Portlar məşğuldursa `run.py --port 8081 --service-port 8766` seç. Lokal demo üçün `HP_URL` boş qalmalıdır.

## İki dəqiqəlik sınaq

| Addım | Nəyi yoxlayırıq |
| --- | --- |
| Yeni söhbətdə “3 GB alsam, nə qədər qalar?” yaz | Mobil balansda 6 ₼, pulqabında 5 ₼ var. Proqnoz 0 ₼ və 2 ₼ göstərir. Hesab dəyişmir. |
| “3 GB əlavə internet paketi al” yaz | 28 gün, 9 ₼, avtomatik yenilənmə, 6 ₼ mobil balans və 3 ₼ pulqabı bölgüsü görünür. |
| “Təsdiq edirəm” düyməsini seç | Bir paket aktivləşir. Hesabda 0 ₼ və 2 ₼ qalır. Əsas tarif dəyişmir. |
| Yeni söhbətdə təkrar təklif al, “Pulqabımdan istifadə etmə” seç və “Bəli” yaz | Təklif qüvvədən düşür. 3 ₼ çatmır. Balanslar 6 ₼ və 5 ₼ qalır. |
| Hesabım → Sınaq hesabını dəyiş | 94% və 95% istifadə, bağlı xətt, çatışmayan 1 qəpik, ilk alışın rədd edilməsi və cavab itkisi daxil olmaqla 12 ssenari var. |
| Paketlər bölməsinə keç | Büdcəni, müddəti və pulqabına icazəni dəyiş. Hər seçim üzrə səbəbi, ödənişi və qalığı müqayisə et. |

Yalnız sınaq məlumatları daxil et. Mikrofon düyməsi dəstəklənən brauzerlərin nitqin tanınması xidmətindən istifadə edir. Mətni klaviaturadan da yazmaq mümkündür.

## Necə işləyir

- `static/` əvvəlki Ayla dizaynının HTML, CSS və JavaScript versiyasıdır. İnterfeysi FastAPI təqdim edir. Ayrı Node.js serverinə ehtiyac yoxdur.
- `ayla/api.py` brauzerin `/ui/message` sorğusunu və rəsmi `POST /chat` sorğusunu eyni `process` funksiyasına ötürür. Yalnız lokal demo serveri `/practice/turn` çağırır. Brauzerə müvəqqəti dialoq açarı və icazəli hesab sahələri verilir.
- `ayla/knowledge.py` hər açılışda 95 əsas, 8 qayda və 58 əlavə bölməni JSONL-dən indeksləyir. Azərbaycan hərfləri və yazılış variantları normallaşdırılır. Mənbələr cavabın altında açıla bilir.
- `ayla/openai_api.py` sınaq zamanı Qwen-in mənbə seçimini əvəz edir. Bir neçə bölmə uyğun gələndə [Responses API](https://developers.openai.com/api/docs/guides/structured-outputs) vasitəsilə seçilmiş Astra modelinə yalnız bilik bazasının lüğətindən seçilmiş sözlər və ən çox dörd açıq məlumat bölməsindən qısa parçalar ötürülür. Model bölmənin nömrəsini və ya 0 seçir. Mətn yerli bazadan gəlir. Modelin sərbəst mətni tətbiqə daxil olmur. Hesab, giriş kodu, xam mesaj və dialoq tarixçəsi sorğuya əlavə edilmir. Balans, paket seçimi və ödəniş üçün qərar verən kod dəyişmir.
- Eyni mesaj üçün ən çox bir OpenAI sorğusu göndərilir. `store=false` və `max_output_tokens=768` istifadə olunur. Bu limitə modelin düşünmə tokenləri də daxildir. Çat tətbiqi modeli ən çox 2,4 saniyə gözləyir. Bu, bütün cavab üçün sürət zəmanəti deyil. Gec gəlmiş seçim rədd edilir və avtomatik təkrar sorğu göndərilmir. Şəbəkə xətasından sonra 2 saniyə, digər xətalardan sonra 15 saniyə fasilə verilir. Dəqiq uyğunluqlar və hesab əməliyyatları lokal qaydalarla işləyir.
- Yaddaşda yalnız eyni açar sözlər və eyni namizəd bölmələr üçün uğurlu mənbə seçimi 5 dəqiqə saxlanılır. Bu keş maksimum 128 nəticə tutur. Hesablar, şəxsi mesajlar, balanslar və alış icazələri bu keşə yazılmır.
- `ayla/local_ai.py` qeyri-müəyyən suallarda lokal vektor oxşarlığını və Qwen ilə məhdud mənbə seçimini dəstəkləyir. Qwen yalnız uyğun başlığın sıra nömrəsini seçə bilər. 0 imtina deməkdir. Modelə baza lüğətindən seçilmiş sözlər və ən çox dörd başlıq gedir. Vaxt limiti 2,4 saniyədir. Nəticə qeyri-müəyyəndirsə, Ayla dəqiqləşdirmə istəyir. Model hesab məlumatı, giriş kodu və dialoq tarixçəsi almır. Qiymət və təsdiq qərarı Python qaydalarından gəlir.
- `ayla/constraints.py` ümumi büdcəni və pulqabından çıxmağa icazə verilən məbləği ayrıca qəpiklə hesablayır. `ayla/dialogue.py` bu hədləri, müddəti və həcmi söhbətdə saxlayır. Məlumat sorğusu, hesablamalar, düzəliş, imtina və təsdiqi ayırır. Rominq və digər xidmət problemlərində dəstəyə göndərilə bilən xülasə hazırlayır.
- `ayla/payments.py` əməliyyatları tam qəpiklə hesablayır. Alış üçün yalnız 2 GB / 7 gün / 4 ₼, 3 GB / 28 gün / 9 ₼ və 6 GB / 28 gün / 12 ₼ mövcuddur. Xətti, son paketin 95% həddini, balansları və hesabın versiyasını yoxlayır. Cavab itərsə təkrar ödəniş göndərmədən qəbzi və hesabı oxuyur.
- `ayla/state.py` bir proses üçün SQLite, bir neçə proses üçün ortaq Redis və dialoq kilidi təqdim edir. Aktiv olmayan dialoqların müddəti 6 saatdır. Son 80 sorğu üzrə nəticə saxlanır. Giriş kodunun özü saxlanmır.
- `kit/` təşkilatçının simulyatorunu, açıq testlərini, müştəri köməkçisini və bilik bazasını ehtiva edir. Açıq ssenarilər testlər üçündür. Cavab xidməti onları oxumur.

## Yoxlama

Virtual mühitin Python-u ilə işə sal. İnteqrasiya sınağı iki müvəqqəti xidmət başladır, bitəndə bağlayır.

```sh
python -m unittest discover -s tests -v
python tests/e2e.py
python tests/scenarios.py
```

Lokal server standart portlarda işləyərkən `python kit/check_public.py --show` açıq sualları, verilən cavabları və istinadları göstərir. Redis sınağı üçün yalnız ayrıca sınaq bazasının ünvanını `AYDIN_TEST_REDIS_URL` dəyişəninə ver. İnteqrasiya sınağı adi `REDIS_URL` dəyərini istifadə etmir.

Node.js 20+ və aktiv Python virtual mühiti ilə `node tests/optimizer.cjs` və `node tests/ui.cjs` çalışdır. İkinci əmr lokal xidmətləri özü açır. Python interpreterinin tam yolunu `PYTHON` dəyişəni ilə də göstərmək olur. Brauzer sınağı üçün əlavə olaraq `npm install --no-save --package-lock=false playwright` və `npx playwright install chromium` çalışdır. Lokal serveri başlat, ayrıca terminalda `node tests/browser.cjs` icra et.

### Əvvəlki versiya ilə müqayisə

Eyni suallar, eyni HackProp simulyatoru və söndürülmüş Ollama ilə [ilk versiya](https://github.com/nhesen/AYDIN-AI/commit/db59cd16a3b33821b70e571edc7f404c97830f93) və bu buraxılış müqayisə edilib.

| Yoxlama | İlk versiya | Bu buraxılış |
| --- | ---: | ---: |
| Açıq texniki yoxlamalar | 18/18 | 18/18 |
| Açıq nümunələrdə tələb olunan mənbə qrupları | 11/11 | 11/11 |
| Komandanın 80 mesajdan ibarət 48 ssenarisi | 28/48 | 48/48 |
| Həmin ssenarilərdə gözlənilən yekun hesab vəziyyəti | 44/48 | 48/48 |
| 153 mövzu və 30 danışıq variantı üzrə dialoqda düzgün istinad və alış təklifinin olmaması | 105/183 | 183/183 |

Əlavə sınaqlar kodun təkmilləşdirilməsində istifadə olunub. Bu nəticələr gizli yarış balını ölçmür. Ssenariləri köhnə versiya ilə təkrarlamaq üçün `python tests/scenarios.py --root ../old-release` işlət. Uğursuz sınaqda çıxış kodu sıfırdan fərqli olur.

Linux-da Python 3.10, 3.11 və 3.12 ilə 92 modul və 14 inteqrasiya testi keçdi. OpenAI bağlantısının formatını, cavab seçimini və xəta hallarını süni API cavabları ilə yoxladıq. Canlı API üçün şəxsi açarla ayrıca sınaq lazımdır. SQLite və ayrıca Redis ilə hesab nəticələri eyni oldu. İnterfeys sınağı 12 hesabı, paket seçimi 10 080 kombinasiyanı və 6 ayrıca halı əhatə edir. Chromium-da 1440×900, 390×844, 320×640 və 844×390 ölçülərində alış və imtina axınları yoxlanıldı.

### Modelləri ayrıca ölçmək

Ollama açıq olmalıdır. `python tools/check_models.py` quraşdırılmış Qwen3 4B ilə 5 nümunə üzrə başlıq seçimini yoxlayır. `--embed` əlavə edəndə BGE-M3 də quraşdırılmış olmalıdır. Hər iki model lokal prosessorda sınaqdan keçirilib.

- Tam sənədlə seçim 2,4 saniyə ərzində 0/5 nəticə verdi. Qısa başlıqlar və eyni sistem təlimatı ilə əvvəlcədən hazırlanan model son iki sınaqda 5/5 nəticə verdi. Hazır model üçün median vaxt 1,25–1,28 saniyə oldu. İlk hazırlıq təxminən 5,5 saniyə çəkdi.
- BGE-M3 153 bölməni təxminən 34 saniyədə indekslədi. Üç nümunənin hər birində uyğun bölmə ilk üç nəticəyə düşdü.
- `python tools/benchmark.py --model qwen3:4b-instruct` ayrıca niyyət sınağıdır. Model yoxdursa, onu yükləyir. İlkin təlimatla 2/6, yenilənmiş təlimatla 5/6 nəticə alındı. Model ləğv edilmiş təklifdən sonra “Hə” cavabını təsdiq saydı. Alış icazəsini server yoxlayır. Qüvvədə olan təklif yoxdursa hesab dəyişmir.

Bu kiçik model sınaqlarında hesab xidməti çağırılmır. Sürət kompüterin imkanlarından asılıdır.

## Qiymətləndirmə serveri

Təşkilatçıdan verilmiş hesab xidmətinin baza ünvanını `HP_URL` kimi təyin et. Sona `/chat`, `/account` və ya `/activate` əlavə etmə. [API sənədi](kit/API.md) sorğu və cavab sxemlərini izah edir.

| Dəyişən | Təyinat |
| --- | --- |
| `HP_URL` | Təşkilatçının hesab xidmətinin baza ünvanı |
| `AYDIN_PRACTICE=0` | Lokal demo səhifəsini, statik resursları və sınaq adapterini bağlayır |
| `REDIS_URL` | Bir neçə işçi və ya server replikası üçün eyni Redis bazası |
| `AYDIN_STATE_DIR` | Tək prosesdə yazıla bilən SQLite qovluğu |
| `AYDIN_PROVIDER` | `openai` və ya `qwen`. Standart seçim `qwen` |
| `AYDIN_OPENAI_MODE` | `fast` GPT-6.3 Astra üçün standart seçimdir. `ultrafast` GPT-6.2 Astra seçir. |
| `OPENAI_API_KEY` | OpenAI rejimində serverin mühitində saxlanılır. Terminaldan da gizli daxil etmək olar. |
| `AYDIN_OLLAMA` | `auto` lokal modelə baxır, `off` yalnız qayda və mətn axtarışını işlədir |
| `AYDIN_WARMUP=1` | Qwen-i arxa planda hazırlayır. `MODEL.cmd` bunu özü təyin edir |
| `OLLAMA_MODEL` | Standart seçim `qwen3:4b-instruct` |
| `AYDIN_EMBED_MODEL` | Boş olduqda vektor axtarışı sönür. Lokal `bge-m3` seçilərsə indeks ilk ehtiyacda arxa planda qurulur. |

[.env.example](.env.example) nümunədir. Dəyərləri terminalda və ya hostinqin mühit dəyişənlərində təyin et. Kod avtomatik .env oxumur.

```sh
python -m uvicorn ayla.api:app --host 0.0.0.0 --port 8080 --workers 1 --no-access-log
```

Docker üçün əvvəlcə hostda `HP_URL` təyin et.

```sh
docker build -t aydin-ai .
docker run --rm -p 127.0.0.1:8080:8080 -e HP_URL aydin-ai
```

Docker obrazında yalnız qiymətləndirmə API-si və bilik bazası var. Ollama yalnız eyni şəbəkə məkanındakı `127.0.0.1:11434` ünvanına qoşulur. Standart konteynerdə ayrıca Ollama işləmir. Lokal model üçün birbaşa Python ilə başlamaq daha rahatdır.

`GET /health` tətbiq və indeksin vəziyyətini göstərir. Hesab xidməti ilə bağlantını ayrıca yoxla. Xaricə HTTPS vasitəsilə yalnız `POST /chat` çıxar. Sorğu gövdəsinin jurnala yazılmasını söndür. Cavab yalnız `reply` və `source_ids` sahələrindən ibarətdir.

Təhvil üçün təşkilatçının verdiyi komanda kodunu, tam HTTPS ünvanını və həmin kodla adlandırılmış ZIP-i istifadə et. Arxivə məxfi dəyər, hesab tarixçəsi və model çəkiləri daxil etmə. Təhvil vaxtı 19 dekabr 2026, Bakı vaxtı ilə 22:00-dır. Yoxlama bitənədək eyni versiyanı işlək saxla.

## Repolardakı yanaşmaların tətbiqi

Aşağıdakı modulların mənbə koduna baxılıb. Tətbiqin məntiqi HackProp-un protokoluna uyğun ayrıca yazılıb. Bu repoları quraşdırmağa ehtiyac yoxdur.

| Baxılan modul | AYDIN AI-də tətbiqi |
| --- | --- |
| [Kermits](https://github.com/ifurkanatasoy/TEKNOFEST2025-1st-Place-TDDI) və [ALFAI agenti](https://github.com/ALFAINLP/TDDI_2025_ALFAI/blob/main/agent_runner.py) | `dialogue.py` məlumat, təklif, imtina və təsdiq axınlarını ayırır. |
| [ALFAI yaddaşı](https://github.com/ALFAINLP/TDDI_2025_ALFAI/blob/main/memory.py) | `state.py` hər sessiyanın təklifini və büdcəsini ayrıca saxlayır. |
| [TürkLogos sənəd seçimi](https://github.com/2025-BERTEMaL-SenaryoKategorisi/TurkLogos-SenaryoKategorisi/blob/main/agent/graph/nodes/grade_documents.py) | `knowledge.py` uyğunluğu yoxlayır. `local_ai.py` yalnız namizəd başlıqlar arasından seçim qəbul edir. |
| [Wisal kataloqu](https://github.com/SulaimanAlluhaib/wisal/blob/main/backend/catalog.py) | `payments.py` qiymət və paket siyahısını serverdə saxlayır. |
| [LinkCortex agentləri](https://github.com/moayd0124-debug/linkcortex/blob/main/app/agents.js) və [niyyət təhlili](https://github.com/moayd0124-debug/linkcortex/blob/main/app/understand.js) | Problem, yoxlama və dəstəyə verilən xülasə ayrı işlənir. |
| [tau² qiymətləndirməsi](https://github.com/sierra-research/tau2-bench/blob/main/src/tau2/evaluator/evaluator.py) | `tests/scenarios.py` cavabın məzmununu, aktivləşməni və hər iki balansı müstəqil yoxlayır. |

## Mənbələr və istifadə edilmiş işlər

- HackProp 2026 Team Submission Kit, 19.12.2026 buraxılışı. Xidmət faktları və sınaq hesabları təşkilatçıların materiallarına əsaslanır.
- Arxitektura üçün baxılan nümunələr — [Kermits](https://github.com/ifurkanatasoy/TEKNOFEST2025-1st-Place-TDDI), [TürkLogos](https://github.com/2025-BERTEMaL-SenaryoKategorisi/TurkLogos-SenaryoKategorisi), [ALFAI](https://github.com/ALFAINLP/TDDI_2025_ALFAI), [AgentSWE](https://github.com/soumya-batra/tau2-agentbeats) və [tau²-Bench](https://github.com/sierra-research/tau2-bench).
- Paket müqayisəsi, diaqnostika və alışın yoxlanması üçün [Wisal](https://github.com/SulaimanAlluhaib/wisal), [LinkCortex](https://github.com/moayd0124-debug/linkcortex), [Proto](https://proto.cx/workflows/check-data-balance-and-buy-bundles-through-ai-chat/) və [HAYYAK](https://github.com/hsa990/hayyak-v2) nümunələrinə baxılıb. Layihənin tətbiq məntiqi bu yarış üçün yazılıb.
- Vizual istiqamət üçün [Gülcan Şahmarın portfoliosu](https://guljanshahmar.com/) araşdırılıb. Ayla maskotu və xidmət ikonları komandanın əvvəlki AI dəstəkli demo işində hazırlanıb. Azercell nişanı müvafiq sahibinə məxsusdur. Şrift [DM Sans](static/OFL.txt) ilə təmin edilir.
- Kodlaşdırma və testlərin hazırlanmasında OpenAI Codex istifadə olunub. Bu, HackProp üçün sınaq tətbiqidir və real operator əməliyyatı icra etmir.
