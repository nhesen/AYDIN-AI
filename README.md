# Ayla · DigiMinds

Azərbaycan dilində mobil xidmət köməkçisi. Ayla tarif və internet paketlərini müqayisə edir, sınaq hesabının qalığını yoxlayır və ödəniş bölgüsünü göstərir. Aktivləşdirmə üçün ayrıca razılıq tələb olunur.

## Başlamaq üçün

| Məqsəd | Windows | Terminal |
| --- | --- | --- |
| Lokal nümayiş | [BASLA.cmd](BASLA.cmd) | `python run.py --openai` |
| Yarış API-si | [EVENT.cmd](EVENT.cmd) | `python run.py --event --openai` |

Python 3.12 tövsiyə olunur. Windows skriptləri virtual mühiti hazırlayır. Terminalda əvvəlcə `python -m venv .venv` icra et, mühiti aktivləşdir və `python -m pip install -r requirements.txt` işlət.

- **Lokal nümayiş.** `HP_URL` təyin edilmədikdə simulyator avtomatik başlayır. [NƏBZ](http://127.0.0.1:8080/) interfeysi brauzerdə açılır. Portlar məşğuldursa `--port 8081 --service-port 8766` əlavə et.
- **Model.** Standart OpenAI profili GPT-6 Luna, Fast, Low-dur. `OPENAI_API_KEY` dəyərini terminalın gizli sorğusuna və ya serverin məxfi dəyişəninə daxil et. API və embedding sorğuları xərc yarada bilər.
- **Açarsız sınaq.** [LOCAL.cmd](tools/windows/LOCAL.cmd) model yükləmir. Yalnız yerli qaydalarla işləmək üçün `AYDIN_PROVIDER=qwen` və `AYDIN_OLLAMA=off` təyin et, sonra `python run.py` işlət.

## Layihənin quruluşu

| Yol | Təyinat |
| --- | --- |
| [ayla/](ayla/) | FastAPI, dialoq, hesab, ödəniş və axtarış |
| [static/](static/) | `BASLA.cmd` ilə açılan, lokal `/ui` API-si ilə işləyən interfeys |
| [kit/API.md](kit/API.md) | HackProp protokolu və sınaq xidməti |
| [data/](data/) | Əvvəlcədən hesablanmış açıq bilik indeksi |

Lokal rejimdə `/` yolu `/static/index.html` səhifəsini açır. Təhvil arxivinə bu interfeys daxildir. GitHub-dakı `NEBZ_App/` ayrıca nümunə məlumatlı demodur və yalnız `node NEBZ_App/server.cjs` ilə başladılır. Yarış serverində hər iki interfeys bağlıdır.

Tam GitHub nüsxəsində `tests/` sınaqları, `tools/` isə yoxlama və paketləmə vasitələrini saxlayır. Əlavə Windows seçimləri `tools/windows/` qovluğundadır. Fast rejimi üçün əvvəlki `FAST.cmd` əvəzinə [OPENAI.cmd](tools/windows/OPENAI.cmd) istifadə et.

## Qiymətləndirmə serveri

Docker ilə və ya `python -m ayla.event` əmri ilə başladılır. [railway.json](railway.json) serverin hazırlığını `GET /ready` ilə yoxlayır. `GET /health` tətbiqin vəziyyətini göstərir. Canlı hesab xidməti ilə əlaqəni ayrıca yoxlamaq lazımdır.

Təşkilatçıya tətbiqin **HTTPS POST /chat** ünvanı verilir. Sorğuda `session_id`, `request_id`, `message` və həmin mesaja aid `account_token` gəlir. Cavab `reply` və `source_ids` sahələrindən ibarətdir. Token və sorğu gövdəsini jurnala yazma.

| Parametr | İstifadə |
| --- | --- |
| `HP_URL` | Yarışda standart baza ünvanı `https://related-chair-salvaging.ngrok-free.dev` olur. Sonuna yol əlavə etmə. |
| `AYDIN_PRACTICE=0` | Yarış rejimində lokal demo və sınaq marşrutlarını bağlayır. |
| `REDIS_URL` | Bir neçə proses və ya replika üçün ortaq sessiya yaddaşıdır. |
| `AYDIN_STATE_DIR` | Redis istifadə olunmadıqda bir hostda sessiyalar üçün yazıla bilən qovluqdur. |
| `AYDIN_OPENAI_PROFILE` | Modeli və düşünmə səviyyəsini seçir. Standart seçim `gpt-6-luna:low` olur. |
| `AYDIN_VECTOR_MODE` | OpenAI ilə `run.py` və `ayla.event` standart olaraq `hybrid` seçir. Vektorları söndürmək üçün `off` seç. |
| `AYDIN_VECTOR_BACKEND` | Standart `file` rejimində vektorlar tətbiq paketindən oxunur. `redis` üçün `REDIS_URL` tələb olunur. `auto` seçilərsə, `REDIS_URL` olduqda Redis, digər halda fayl işləyir. |
| `AYDIN_VECTOR_PATH` | Standart yol `data/knowledge.npz`. Eyniadlı `.sha256` faylı da tələb olunur. |

[.env.example](.env.example) nümunədir. Proqram bu faylı avtomatik oxumur. Lokal sınaq üçün `/practice/*` marşrutları yalnız iştirakçı paketindəki hesab xidmətində mövcuddur.

## Bilik bazası

Hibrid rejimdə 153 açıq bölmənin 512 ölçülü `text-embedding-3-large` vektoru istifadə olunur. Səkkiz daxili qayda, istifadəçi mesajları, sessiyalar və ödənişlər bu indeksə daxil edilmir. Vektorlar təxminən 306 KiB tutur. Hər proses öz yaddaşında FAISS ilə dəqiq axtarış aparır. Sorğu zamanı sənədlərin vektorları yenidən hesablanmır.

1. Standart rejimdə hər proses `data/knowledge.npz` faylını bir dəfə oxuyur. Arxivi açmazdan əvvəl onun SHA-256 dəyərini `data/knowledge.sha256` ilə tutuşdurur. Sonra mətnləri, modeli, ölçünü, mənbə sırasını və vektorların normallaşdırılmasını yoxlayır. Uyğunsuzluq varsa, proses işə düşmür.
2. Sessiyalar üçün `REDIS_URL` təyin edilməsi standart indeksə təsir etmir. Redis əlçatmaz olduqda indeks ayrıca yüklənə bilir, amma sessiya xidməti yeni lokal yaddaşa keçmir və tətbiq hazır hesab edilmir.
3. Vektorlar üçün ayrıca Redis rejimi seçilərsə, proses əvvəlcə `aydin:rag:v1:<sha256>` açarını yoxlayır. Açar yoxdursa, təsdiqlənmiş faylı atomik `SET NX EX` əmri ilə 7 gün saxlayır. Açarın vaxtı bitdikdə işləyən indeks qalır. Növbəti başlanğıcda nüsxə bərpa edilir. Redis əlçatmazdırsa və ya məlumat zədələnibsə, yeni proses başlamır.
4. Geri qayıtmaq üçün tətbiqin əvvəlki versiyasını öz indeks faylları ilə birlikdə yerləşdir. Redis-i təmizləməyə ehtiyac yoxdur.

Mətn axtarışı və FAISS nəticələri birləşdirilir. Vektor sorğusu alınmadıqda mətn axtarışı işləyir. Paketdəki indeksi `python -m ayla.vector_store verify` əmri ilə ödənişsiz yoxlamaq olar.

## Yoxlama və təhvil

Aşağıdakı əmrlər tam GitHub nüsxəsində işləyir. Onlar üçün canlı API açarı lazım deyil.

```sh
python -m unittest discover -s tests -q
python -m tests.e2e
python -m tests.scenarios
python tools/check_acceptance.py
node tests/ui.cjs
node tests/optimizer.cjs
```

Brauzer sınağı üçün Playwright və Chromium quraşdırılmış mühitdə açarsız lokal serveri işə salıb `node tests/ui_recovery.cjs --served` əmrini işlət. `tests/browser.cjs` yalnız ayrıca demo serveri üçündür.

Yük sınaqları üçün `python -m tests.load_chat --backend sqlite` və ya lokal `redis-server` quraşdırıldıqda `python -m tests.load_chat --backend redis` işlət. Nəticələr sınaq mühitinə aiddir.

Təmiz nüsxə yaratmaq üçün `python tools/package_event.py dist` işlət. `dist` əvvəlcədən mövcud olmamalıdır. `dist/T01.zip` yalnız icazəli faylları ehtiva edir. Təhvildən əvvəl serverdə və arxivdə eyni koddan, indeksdən və model parametrlərindən istifadə edildiyini yoxla. Komanda kodu T01, adı DigiMinds-dir.

## Mənbələr və istifadə edilmiş işlər

- HackProp 2026 Team Submission Kit, 19.12.2026 buraxılışı. Xidmət faktları və sınaq hesabları təşkilatçıların materiallarına əsaslanır.
- Arxitektura üçün baxılan nümunələr — [Kermits](https://github.com/ifurkanatasoy/TEKNOFEST2025-1st-Place-TDDI), [TürkLogos](https://github.com/2025-BERTEMaL-SenaryoKategorisi/TurkLogos-SenaryoKategorisi), [ALFAI](https://github.com/ALFAINLP/TDDI_2025_ALFAI), [AgentSWE](https://github.com/soumya-batra/tau2-agentbeats) və [tau²-Bench](https://github.com/sierra-research/tau2-bench).
- Paket müqayisəsi, diaqnostika və alışın yoxlanması üçün [Wisal](https://github.com/SulaimanAlluhaib/wisal), [LinkCortex](https://github.com/moayd0124-debug/linkcortex), [Proto](https://proto.cx/workflows/check-data-balance-and-buy-bundles-through-ai-chat/) və [HAYYAK](https://github.com/hsa990/hayyak-v2) nümunələrinə baxılıb. Layihənin tətbiq məntiqi bu yarış üçün yazılıb.
- NƏBZ App [Inter](static/assets/Inter-OFL.txt) şriftindən istifadə edir.
- Kodlaşdırma və testlərin hazırlanmasında OpenAI Codex istifadə olunub. Bu, HackProp üçün sınaq tətbiqidir və real operator əməliyyatı icra etmir.
