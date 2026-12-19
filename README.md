# AYDIN AI · Ayla

HackProp 2026 üçün Azərbaycan dilində fakturasız xətt köməkçisi. Ayla cari tarifi və balansları oxuyur, uyğun əlavə internet paketini seçir, alışdan sonrakı qalığı hesablayır və ayrıca təsdiqdən sonra sınaq hesabında paketi aktivləşdirir. Bütün ödənişlər şərtidir.

## Windows-da başla

1. ZIP-i ayrıca qovluğa çıxar və ya repozitoriyanı klonla. Python 3.10 və ya daha yeni versiya lazımdır.
2. **BASLA.cmd** faylını aç. İlk işə salmada Python paketləri internetdən quraşdırılır. Lokal hesab xidməti və FastAPI birgə başlayır. Brauzer avtomatik açılmasa [Ayla](http://127.0.0.1:8080/) ünvanına keç.
3. Dayandırmaq üçün konsolda Ctrl+C bas. Adi lokal rejimdə hər yeni işə salma təmiz sınaq hesabları ilə başlayır.

Lokal model üçün [Ollama](https://ollama.com/download/windows) tətbiqini açıb **MODEL.cmd** faylını işə sal. Qwen3 4B yüklənəcək. Semantik axtarış üçün əlavə `bge-m3` modelini Y ilə seçmək olar. Skript tətbiqi həmin parametrlərlə başladır. Əvvəlki serveri öncədən dayandır. Model əlçatan olmayanda axtarış BM25 və mövzu qaydaları ilə davam edir.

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
- `ayla/local_ai.py` qeyri-müəyyən suallarda lokal vektor oxşarlığını və Qwen ilə məhdud mənbə seçimini dəstəkləyir. Qwen yalnız namizəd mənbə kodu və ya `none` seçir. Modelə baza lüğətindən seçilmiş sözlər və sənəd hissələri gedir. Model hesab məlumatı, giriş kodu və dialoq tarixçəsi almır. Qiymət və təsdiq qərarı Python qaydalarından gəlir.
- `ayla/dialogue.py` müddət, həcm, büdcə və pulqabı şərtlərini saxlayır. Məlumat sorğusu, hesablamalar, düzəliş, imtina və təsdiqi ayırır. Rominq və digər xidmət problemlərində dəstəyə göndərilə bilən xülasə hazırlayır.
- `ayla/payments.py` əməliyyatları tam qəpiklə hesablayır. Alış üçün yalnız 2 GB / 7 gün / 4 ₼, 3 GB / 28 gün / 9 ₼ və 6 GB / 28 gün / 12 ₼ mövcuddur. Xətti, son paketin 95% həddini, balansları və hesabın versiyasını yoxlayır. Cavab itərsə təkrar ödəniş göndərmədən qəbzi və hesabı oxuyur.
- `ayla/state.py` bir proses üçün SQLite, bir neçə proses üçün ortaq Redis və dialoq kilidi təqdim edir. Aktiv olmayan dialoqların müddəti 6 saatdır. Son 80 sorğu üzrə nəticə saxlanır. Giriş kodunun özü saxlanmır.
- `kit/` təşkilatçının simulyatorunu, açıq testlərini, müştəri köməkçisini və bilik bazasını ehtiva edir. Açıq ssenarilər testlər üçündür. Cavab xidməti onları oxumur.

## Yoxlama

Virtual mühitin Python-u ilə işə sal. İnteqrasiya sınağı iki müvəqqəti xidmət başladır, bitəndə bağlayır.

```sh
python -m unittest discover -s tests -v
python tests/e2e.py
```

Açıq ssenarilərin mətnini və istinadlarını görmək üçün standart portlarda lokal server işləyərkən ayrıca terminalda `python kit/check_public.py --show` çalışdır. Paket seçiminin ayrıca testi üçün Node.js ilə `node tests/optimizer.cjs` işə sal.

`python tools/benchmark.py --model qwen3:4b-instruct` əvvəlki lokal model sınaq skriptidir. Ollama işləməlidir. Çatışmayan modeli endirə bilər. Niyyət təsnifatını ölçür, heç bir hesaba qoşulmur. Tam tətbiqin sürəti ayrıca ölçülməlidir.

Lokal yoxlamada 10 açıq ssenari üzrə 18/18 texniki yoxlama, mənbə tələb olunan cavablarda 11/11 uyğunluq alınıb. Bunlar yarış balını müəyyən etmir. İnteqrasiya sınaqlarında Ollama söndürülür, model interfeysi ayrıca süni cavablarla yoxlanır.

## Qiymətləndirmə serveri

Təşkilatçıdan verilmiş hesab xidmətinin baza ünvanını `HP_URL` kimi təyin et. Sona `/chat`, `/account` və ya `/activate` əlavə etmə. [API sənədi](kit/API.md) sorğu və cavab sxemlərini izah edir.

| Dəyişən | Təyinat |
| --- | --- |
| `HP_URL` | Təşkilatçının hesab xidmətinin baza ünvanı |
| `AYDIN_PRACTICE=0` | Lokal demo səhifəsini, statik resursları və sınaq adapterini bağlayır |
| `REDIS_URL` | Bir neçə işçi və ya server replikası üçün eyni Redis bazası |
| `AYDIN_STATE_DIR` | Tək prosesdə yazıla bilən SQLite qovluğu |
| `AYDIN_OLLAMA` | `auto` lokal modelə baxır, `off` yalnız qayda və mətn axtarışını işlədir |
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

## Mənbələr və istifadə edilmiş işlər

- HackProp 2026 Team Submission Kit, 19.12.2026 buraxılışı. Xidmət faktları və sınaq hesabları təşkilatçıların materiallarına əsaslanır.
- Arxitektura üçün baxılan nümunələr — [Kermits](https://github.com/ifurkanatasoy/TEKNOFEST2025-1st-Place-TDDI), [TürkLogos](https://github.com/2025-BERTEMaL-SenaryoKategorisi/TurkLogos-SenaryoKategorisi), [ALFAI](https://github.com/ALFAINLP/TDDI_2025_ALFAI), [AgentSWE](https://github.com/soumya-batra/tau2-agentbeats) və [tau²-Bench](https://github.com/sierra-research/tau2-bench).
- Paket müqayisəsi, diaqnostika və alışın yoxlanması üçün [Wisal](https://github.com/SulaimanAlluhaib/wisal), [LinkCortex](https://github.com/moayd0124-debug/linkcortex), [Proto](https://proto.cx/workflows/check-data-balance-and-buy-bundles-through-ai-chat/) və [HAYYAK](https://github.com/hsa990/hayyak-v2) nümunələrinə baxılıb. Layihənin tətbiq məntiqi bu yarış üçün yazılıb.
- Vizual istiqamət üçün [Gülcan Şahmarın portfoliosu](https://guljanshahmar.com/) araşdırılıb. Ayla maskotu və xidmət ikonları komandanın əvvəlki AI dəstəkli demo işində hazırlanıb. Azercell nişanı müvafiq sahibinə məxsusdur. Şrift [DM Sans](static/OFL.txt) ilə təmin edilir.
- Kodlaşdırma və testlərin hazırlanmasında OpenAI Codex istifadə olunub. Bu, HackProp üçün sınaq tətbiqidir və real operator əməliyyatı icra etmir.
