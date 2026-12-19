# AYDIN AI · Ayla

HackProp 2026 üçün Azərbaycan dilində fakturasız xətt köməkçisi. Ayla cari tarifi və balansları oxuyur, uyğun əlavə internet paketini seçir, alışdan sonrakı qalığı hesablayır və ayrıca təsdiqdən sonra sınaq hesabında paketi aktivləşdirir. Paket alışları sınaq hesabında simulyasiya olunur.

## Windows-da başla

1. ZIP faylını ayrıca qovluğa çıxar və ya repozitoriyanı klonla. Python 3.10 və ya daha yeni versiya lazımdır.
2. **BASLA.cmd** faylını aç. Standart seçim **GPT-6 Luna · Fast · Low** rejimidir. OpenAI açarın yoxdursa, **LOCAL.cmd** ilə başla. İlk işə salmada hər iki skript Python paketlərini internetdən quraşdırır.
3. OpenAI rejimində `OPENAI_API_KEY` təyin edilməyibsə, terminal açarı istəyəcək. Öz açarını daxil edib Enter bas. Yazdığın simvollar görünmür. Açar yalnız həmin sessiyada istifadə olunur və fayla yazılmır. Açarı söhbətə, skriptə və ya GitHub-a əlavə etmə.
4. Lokal hesab xidməti və tətbiq birlikdə başlayır. Brauzer avtomatik açılmasa [Ayla](http://127.0.0.1:8080/) səhifəsinə keç. Serveri dayandırmaq üçün terminalda Ctrl+C bas. Lokal demonu yenidən başladanda sınaq hesabları ilkin vəziyyətə qayıdır.

**İlkin və yekun qiymətləndirmədə** [EVENT.cmd](EVENT.cmd) işə salınır. Bu rejim lokal veb-demo açmır. [Qiymətləndirmə serveri](#qiymətləndirmə-serveri) bölməsində server və təhvil ünvanları izah olunub.

### OpenAI ilə sınaq

Adi işəsalma və `DIALOQ_TEST.cmd` üçün **GPT-6 Luna · Fast · Low** seçilib. Əvvəlki serverdə `AYDIN_OPENAI_PROFILE` təyin edilibsə, onu `gpt-6-luna:low` ilə yenilə. `ULTRAFAST.cmd`, `MODEL_TEST.cmd` və `--best-measured` daha bahalı modellərdən istifadə edə bilər. Hibrid axtarışda vektor sorğuları ayrıca ödənişlidir. OpenAI xərci olmayan lokal sınaq üçün `LOCAL.cmd` faylını aç.

| Windows-da işə sal | Model | Rejim | PowerShell-də bir sorğu ilə yoxla |
| --- | --- | --- | --- |
| `ULTRAFAST.cmd` | GPT-6.2 Astra | [Ultrafast](https://developers.openai.com/api/docs/guides/ultrafast-mode) | `.\ULTRAFAST.cmd --check-openai` |
| `OPENAI.cmd` və ya `FAST.cmd` | [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) | [Fast](https://developers.openai.com/api/docs/guides/fast-mode) | `.\FAST.cmd --check-openai` |

`BASLA.cmd` mühitdə verdiyin seçimləri saxlayır. Cədvəldəki skriptlər isə göstərilən modeli və rejimi seçir. Ultrafast rejimində standart düşünmə səviyyəsi `medium`, Fast rejimində isə `low`-dur. Mühitdə `AYDIN_OPENAI_PROFILE` verildikdə həmin profilin modeli, rejimi və səviyyəsi üstünlük qazanır. Rejimi dəyişmək üçün serveri Ctrl+C ilə bağla və uyğun faylı aç. Rejim avtomatik dəyişmir.

Tətbiq açılarkən OpenAI-yə sorğu göndərilmir. [OpenAI API istifadəsi](https://developers.openai.com/api/docs/quickstart) ayrıca ödənişlidir. Cədvəldəki yoxlama əmrlərinin hər biri serveri başlatmadan və keşdən istifadə etmədən bir sorğu göndərir. Nəticədə model, tələb edilən rejim, API-nin bildirdiyi faktiki rejim və gözləmə vaxtı görünür. API rejimi bildirməyibsə, nəticədə bu da qeyd olunur.

Aylanın mənbəni necə seçdiyini tətbiqdə də yoxlaya bilərsən.

1. Ana səhifənin aşağısında **OpenAI sınağı** düyməsini aç.
2. **DigiMax sualını sına** düyməsinə bas. Yeni söhbətdə “DigiMax tarifini yeniləmək istəyirəm” mesajı göndərilir.
3. **OpenAI sualı təhlil etdi** yazısı cavabın modelin təhlilindən sonra eyni qaldığını bildirir. **Ayla OpenAI-nin şərhindən istifadə etdi** yazısı cavabın dəyişdiyini göstərir. Sorğunun vaxtı və API-nin bildirdiyi rejim də görünür.
4. Tam dialoq sınağı üçün **DIALOQ_TEST.cmd** açıb **1** seç. Hər iki dəst üzrə 195 mesaj yoxlanır. Model və vektor sorğuları ayrıca ödəniş yarada bilər. Açarı yalnız bir dəfə terminalda daxil et. Sınaq H və B üzrə cəhdləri, uğurlu qərarları, dəyişən cavabları, faktiki rejimi, p95 və maksimum vaxtı göstərir. Nəticələr `.runtime/H_openai.json` və `.runtime/B_openai.json` fayllarına yazılır. Bütün model qərarları vaxtında alınıbsa və qiymətləndirmə tamdırsa, proqram yekun balı göstərir. Bəzi qərarlar çatışmayanda, alınan qərarların rejimi təsdiqlənibsə və bütün cavablar yoxlanıbsa, yalnız AI və yerli qaydaların birgə balını `hybrid_total` kimi göstərir. Bu halda proses 1 kodu ilə bitir. Heç bir AI qərarı alınmayanda, rejim təsdiqlənməyəndə və ya qiymət gözləyən cavab olanda bal göstərilmir.

### Modellərin və düşünmə səviyyələrinin müqayisəsi

`MODEL_TEST.cmd` pəncərəsində üç əsas seçim var.

1. Qısa sınaq 4 sualı 12 fərqli parametrlə yoxlayır. Ən çox 48 ödənişli sorğu gedir.
2. Tam sınaq 32 sualla ən çox 384 ödənişli sorğu göndərir. Nəticəni müqayisə etmək üçün bu seçim daha etibarlıdır.
3. Ayla-nı yerli ölçmədə ən yaxşı nəticəni göstərən parametrlərlə açır. Əvvəlcə bitmiş tam sınağa, o yoxdursa, bitmiş qısa sınağa baxır. Heç bir uyğun nəticə yoxdursa, tətbiq açılmır. Bu seçim adi işəsalma parametrlərini dəyişmir.

Müqayisə yalnız əvvəlcədən hazırlanmış açıq suallardan və bilik bazasının ümumi bölmələrindən istifadə edir. API açarını gizli terminal sahəsinə daxil et və ya `OPENAI_API_KEY` dəyişənində saxla. Cavabların yalnız seçdiyi nömrə, sorğu statusu, rejim və vaxt ölçmələri yerli hesabatda saxlanılır. REST sorğuları bir-bir göndərilir. Tətbiqdəki kimi hər sorğu üçün yeni HTTPS bağlantısı açılır. Hər sualda modellərin sırası dəyişir.

Sıralama üçün bütün sualları etibarlı formatda və tələb olunan faktiki rejimdə cavablandırmaq lazımdır. Əsas meyar 2,4 saniyə ərzində düzgün seçim sayıdır. Sonra ümumi düzgün cavab sayı, P95 və median vaxt müqayisə olunur. Bu hədd 3 saniyəlik yarış hədəfi daxilində tətbiq və hesab xidməti üçün 0,6 saniyə saxlayır. Tətbiqin özünü və hesab xidmətini də ayrıca ölçmək lazımdır.

- Planı ödənişsiz görmək üçün `python tools/compare_openai.py` işlət.
- Qısa sınağı `python tools/compare_openai.py --live`, tam sınağı `python tools/compare_openai.py --live --full` başlayır.
- Nəticələr `.runtime/compare_openai.html` və `.runtime/compare_openai_full.html` fayllarında, həmçinin eyniadlı JSON fayllarında olur. Təkrar işəsalma həmin sınağın fayllarını yeniləyir.
- Yerli ölçmədə seçilmiş model üçün `python run.py --best-measured` işlət. Dəqiq model seçimi üçün `AYDIN_OPENAI_PROFILE` verilə bilər. Məsələn, PowerShell-də `$env:AYDIN_OPENAI_PROFILE="gpt-6.2-astra:medium"` yazıb `python run.py --openai` işlət. Sonra `Remove-Item Env:AYDIN_OPENAI_PROFILE` ilə bu seçimi sil.

#### İlkin keyfiyyət sınağı

Hər model və düşünmə səviyyəsi 16 suallıq 5 bloku cavablandırıb. İlk 32 tapşırıq mənbə seçimi, qalan 48 tapşırıq isə paket, büdcə, razılıq və təhlükəsizlik üzrə variantlı suallardır. `tests/model_faq.json` mənbə seçimlərini, `tests/model_runs.json` isə digər sualları, cavab açarını, model cavablarını və vaxtları saxlayır. Bu fayllar işləyən tətbiqin cavablarına təsir etmir.

| Model | Uyğun API rejimi | Low | Medium | High |
| --- | --- | ---: | ---: | ---: |
| GPT-6 Astra | Ultrafast | 11,54 s | 17,25 s | 15,29 s |
| GPT-6.2 Astra | Ultrafast | 12,51 s | 10,01 s | 14,32 s |
| GPT-6.3 Astra | Fast | 14,98 s | 12,51 s | 13,41 s |
| GPT-6.1 Sol | Ultrafast | 9,50 s | — | — |
| GPT-6.2 Sol | Ultrafast | 9,74 s | — | — |
| GPT-6 Luna | Fast | 10,06 s | — | — |

Cədvəldə hər seçim üzrə beş blokun ümumi iş müddəti göstərilir. Agentlərin vaxtına alət və növbə müddəti də daxildir. Hər seçim bir dəfə sınaqdan keçirilib. Luna 44/80, qalan 11 seçim hərəsi 80/80 düzgün cavab verib. Canlı OpenAI API və tək sorğunun müddəti burada ölçülməyib. Göstərilən rejimlər API ilə ayrıca sınaq üçündür. [Ultrafast](https://developers.openai.com/api/docs/guides/ultrafast-mode) və [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) sənədlərində dəstəklənən seçimlər göstərilir. Nəticələrdən HackProp balı hesablamaq olmur.


### Qwen ilə lokal iş

**LOCAL.cmd** OpenAI açarı istəmir və model yükləmir. Kompüterdə uyğun Qwen modeli işləyirsə, Ayla ondan istifadə edə bilər. Model əlçatan olmayanda axtarış BM25 və mövzu qaydaları ilə davam edir.

Qwen3 4B-ni quraşdırmaq üçün [Ollama](https://ollama.com/download/windows) tətbiqini aç və **MODEL.cmd** faylını işə sal. Skript modeli yükləyir və tətbiqi başladır. Semantik axtarış üçün əlavə `bge-m3` modelini də yükləmək istəyirsənsə, soruşulanda Y seç.

### Terminaldan işə salmaq

Windows PowerShell-də layihə qovluğundan bu əmrləri işə sal.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Linux və macOS üçün aşağıdakı əmrləri işlət.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

`AYDIN_PROVIDER` təyin edilməyibsə, `run.py` açar mövcud olduqda OpenAI seçir. Açar yoxdursa, interaktiv terminalda onu gizli soruşur. Açar olmadan `--no-browser` ilə və ya qeyri-interaktiv mühitdə başlatdıqda Qwen seçilir. Bu qayda birbaşa `run.py` əmrinə aiddir.

- `--openai` mühitdəki seçimdən asılı olmayaraq OpenAI ilə başladır. `--check-openai` yalnız bir OpenAI sorğusu göndərib çıxır.
- Açar təyin edilmiş olsa belə, lokal işləmək üçün `AYDIN_PROVIDER=qwen` seç və `--openai` parametrini vermə. Windows-da `LOCAL.cmd` bunu özü edir.
- Portlar məşğuldursa, `run.py` əmrinə `--port 8081 --service-port 8766` əlavə et. Lokal demo üçün `HP_URL` boş qalmalıdır.

## Ayla ilə söhbət

Ana səhifədə mobil balans, pulqabı və cari tarif görünür. Göz işarəsi ana səhifədəki məbləğləri gizlədir. **Ətraflı** düyməsi tarifin şərtlərini açır. İnternet, dəqiqə və SMS rəqəmləri tarifə daxil olan həcmlərdir. Son aktiv əlavə paketin istifadəsi **Əlavə internetim** bölməsində göstərilir.

Sualını ana səhifədə yaz və ya **Ayla** düyməsi ilə söhbəti aç. Telefonda **Əsas**, **Paketlər**, **Ayla**, **Dəstək** və **Hesabım** aşağı menyudadır. **Xidmətlər** bölməsindəki **Hamısı** düyməsi və yazı sahəsinin yanındakı **+** eyni siyahını açır.

**Paketlər** bölməsində müddəti, büdcəni və pulqabı seçimini dəyişərək alışdan sonrakı qalığı müqayisə et. **Bölünmüş ödəniş** bölməsindəki **Sınağa başla** düyməsi ayrıca hesabda 3 GB üçün təklif yaradır. Sınaq alışı ayrıca təsdiq tələb edir. Əvvəlki söhbətlərə tarixçə düyməsindən qayıda bilərsən.

## İki dəqiqəlik sınaq

| Addım | Nəyi yoxlayırıq |
| --- | --- |
| Yeni söhbətdə “3 GB alsam, nə qədər qalar?” yaz | Mobil balansda 6 ₼, pulqabında 5 ₼ var. Proqnoz 0 ₼ və 2 ₼ göstərir. Hesab dəyişmir. |
| “3 GB əlavə internet paketi al” yaz | 28 gün, 9 ₼, avtomatik yenilənmə, 6 ₼ mobil balans və 3 ₼ pulqabı bölgüsü görünür. |
| “Təsdiq edirəm” düyməsini seç | Bir paket aktivləşir. Hesabda 0 ₼ və 2 ₼ qalır. Əsas tarif dəyişmir. |
| Yeni söhbətdə təkrar təklif al, “Pulqabımdan istifadə etmə” seç və “Bəli” yaz | Təklif qüvvədən düşür. 3 ₼ çatmır. Balanslar 6 ₼ və 5 ₼ qalır. |
| “3 GB al” yaz, sonra “Aktivləşdirməyin” və “Bəli” göndər | İmtina təklifi bağlayır. Mobil balans və pulqabı dəyişmir. |
| “Pulqabımdan 2 manata qədər xərcləyə bilərsən” yaz, sonra 3 GB istə | Pulqabından 3 ₼ lazım olduğu üçün həm çat, həm də paket siyahısı bu seçimin limiti 1 ₼ aşdığını nəzərə alır. |
| 3 GB təklifi al, Paketlər bölməsində pulqabını söndür, çata qayıdıb “Bəli” yaz | Ekranda kart dərhal bağlanır. Server növbəti mesajı şərh etməzdən əvvəl köhnə təklifi silir. |
| 3 GB təklifi al və “Bəli, 3 GB paketini 9 manata aktiv et” yaz | Təklif qüvvədədirsə və bütün şərtlər uyğundursa, yalnız bir alış qeydə alınır. |
| Hesabım → Sınaq hesabını dəyiş | 94% və 95% istifadə, bağlı xətt, çatışmayan 1 qəpik, ilk alışın rədd edilməsi və cavab itkisi daxil olmaqla 12 ssenari var. |
| Paketlər bölməsinə keç | Büdcəni, müddəti və pulqabına icazəni dəyiş. Hər seçim üzrə səbəbi, ödənişi və qalığı müqayisə et. |

Yalnız sınaq məlumatları daxil et. Mikrofon düyməsi dəstəklənən brauzerlərin nitqin tanınması xidmətindən istifadə edir. Mətni klaviaturadan da yazmaq mümkündür.

## Necə işləyir

- `static/` Ayla üçün HTML, CSS və JavaScript fayllarını saxlayır. Ana səhifə və menyu [DigiMinds](https://github.com/mustafaqasimov/DigiMinds) layihəsindən, rənglər və xidmət adları isə [Azercell](https://www.azercell.com/az/) saytından ilhamlanıb. Tarif və balans nümunələri HackProp sınaq məlumatlarıdır. İnterfeysi FastAPI təqdim edir. Ayrı Node.js serverinə ehtiyac yoxdur.
- `ayla/api.py` brauzerin `/ui/message` sorğusunu və rəsmi `POST /chat` sorğusunu eyni `process` funksiyasına ötürür. Yalnız lokal demo serveri `/practice/turn` çağırır. Brauzerə müvəqqəti dialoq açarı və icazəli hesab sahələri verilir.
- `ayla/knowledge.py` hər açılışda 95 əsas, 8 qayda və 58 əlavə bölməni JSONL-dən indeksləyir. Azərbaycan hərfləri və yazılış variantları normallaşdırılır. Mənbələr cavabın altında açıla bilir.
- `ayla/dialogue_ai.py` sualın məqsədini və aid olduğu açıq mənbələri müəyyənləşdirmək üçün [Responses API](https://developers.openai.com/api/docs/guides/structured-outputs) istifadə edir. Model cari sualdan və əvvəlki iki uyğun mesajdan seçilmiş xidmət sözlərini, açıq mənbələrin kodlarını və başlıqlarını görür. Xam dialoq, hesab xidməti cavabı, balans, sessiya və giriş açarı sorğuya əlavə edilmir. Aşkar məxfi məlumat, profilə icazəsiz giriş və birbaşa təsdiq yerli qaydalarla emal edilir. Yalnız sınaq məlumatları daxil et.
- Model 10 niyyət arasından birini və ən çox üç mənbəni seçir. Server bu seçimləri yoxlayır, uyğun suallara əvvəlki mövzunu nəzərə alaraq cavab verir, qalıqları hesablayır və çatışmayan məlumatı soruşur. Təklif olunan paketdə uyğunsuzluq olarsa, seçimi dəqiqləşdirir. Modelin öz mətni cavaba daxil olmur. Ödəniş yalnız serverin yoxladığı, qüvvədə olan təklifə müştərinin açıq razılığı ilə mümkündür.
- `ayla/openai_api.py` hər prosesdə standart olaraq 8 dialoq qərarını paralel işləyir. Model sorğusunda `store=false` seçilir. Hibrid rejimdə ilk axtarış üçün ayrıca vektor sorğusu da gedə bilər. Qərar üçün ayrılan 2,4 saniyəyə axtarış da daxildir. Yer yoxdursa və ya vaxt bitibsə, Python qaydaları cavab verir. Hesab xidmətinin vaxtı ayrıca hesablanır. Müvəqqəti şəbəkə xətası yalnız müvafiq dialoqa təsir edir. Açar, giriş və limit xətalarında ümumi fasilə 15 saniyədir.
- `ayla/local_plan.py` Qwen ilə niyyəti və mövzu davamını müəyyənləşdirir. Ollama yalnız 14 seçimdən birinin nömrəsini qaytara bilər. Ucuz variant, büdcəyə sığan ən çox internet və ödəniş bölgüsü ayrıca seçimlərdir. Modelə son sualdan və əvvəlki ən çox iki mesajdan yalnız icazəli xidmət sözləri gedir. Hesab obyekti, xam dialoq və ödəniş alətləri modelə verilmir. Yerli sorğunun vaxt büdcəsi 2,35 saniyədir. Model məşğuldursa, gecikirsə və ya nəticə sxemə uyğun gəlmirsə, Ayla server qaydaları ilə davam edir.
- `ayla/amounts.py` və `ayla/shopping.py` büdcəni, pulqabı həddini, saxlanacaq məbləği və əvvəlki seçimə istinadları yoxlayır. Məbləğlər qəpiklə hesablanır. Mobil balans birinci istifadə olunur. Məbləği saxlamaq mümkün deyilsə, təklif yaradılmır. Şərt və ya paket dəyişdikdə ayrıca təsdiq tələb olunur.
- `ayla/service_context.py`, `ayla/catalogue_context.py` və `ayla/pack_status.py` tarif və xidmət suallarını təsdiqlənmiş mənbələrə və cari sınaq hesabına əsasən cavablandırır. Ev interneti üzrə büdcə mobil paket büdcəsindən ayrı saxlanır. Model cavabı ödəniş icazəsi kimi qəbul edilmir.
- `ayla/constraints.py` ümumi büdcəni və pulqabından çıxmağa icazə verilən məbləği ayrıca qəpiklə hesablayır. `ayla/dialogue.py` bu hədləri, müddəti və həcmi söhbətdə saxlayır. Məlumat sorğusu, hesablamalar, düzəliş, imtina və təsdiqi ayırır. Rominq və digər xidmət problemlərində dəstəyə göndərilə bilən xülasə hazırlayır.
- `ayla/account_help.py` və `ayla/service_help.py` əvvəlki mövzuya aid davam suallarını cavablandırır. `ayla/roaming.py` operator üçün xülasəyə tanınan ölkəni, hesabdakı rominq statusunu və istifadəçinin sınadığını bildirdiyi addımları daxil edir. İlkin mesaj mətni xülasəyə köçürülmür.
- `ayla/payments.py` əməliyyatları tam qəpiklə hesablayır. Alış üçün yalnız 2 GB / 7 gün / 4 ₼, 3 GB / 28 gün / 9 ₼ və 6 GB / 28 gün / 12 ₼ mövcuddur. Xətti, son paketin 95% həddini, balansları və hesabın versiyasını yoxlayır. Cavab itərsə təkrar ödəniş göndərmədən qəbzi və hesabı oxuyur.
- `ayla/state.py` eyni dialoqda sorğuları növbə ilə emal edir. Müxtəlif sessiyalar paralel işləyir. Bir serverdəki proseslər ortaq SQLite faylından, müxtəlif serverlər eyni Redis bazasından istifadə edə bilər. Kilid 35 saniyə qüvvədədir. Yalnız cari sahib vəziyyəti yaza və kilidi aça bilər. Sessiya son dəyişiklikdən 6 saat sonra bitir. Son 80 sorğunun nəticəsi saxlanılır. Tokenin yalnız həş dəyəri qalır. Ödəniş zamanı proses dayanarsa, təkrar ödənişə qarşı son təminatı hesab xidmətinin eyni əməliyyatı tanıması verir.
- `ayla/ingress.py` hər prosesdə eyni anda ən çox 128 POST sorğusunu qəbul edir. Gövdə üçün hədd 64 KiB və 5 saniyədir. Yük həddi aşılarsa, hesab xidmətinə müraciətdən əvvəl HTTP 503 və `Retry-After` qayıdır.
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

### İmtina, ödəniş həddi və qəbz

Paketdən imtina və sifarişi geri götürmək yeni alış yaratmır. Pulqabı həddi, ümumi büdcə və hesabda qalmalı məbləğ ayrıca yoxlanır. Təklif dəyişəndə yeni təsdiq lazımdır. Alış üçün modelin təklifi kifayət etmir.

Hesab xidməti hər yeni mesajda əvvəlki giriş kodunu etibarsız edir. Gecikmiş imtinanın hansı anda yazıldığını təkcə koddan bilmək olmur. Buna görə server mövcud təklif üzrə ödənişi saxlayır. Yeni alış üçün paketi yenidən seçmək lazımdır. HTTP ilə gələn təsdiq yalnız həmin anda açıq olan təklifə aiddir. Server digər mesajları qəbul etmək üçün işçi yerlərini boş saxlayır. Təsdiqi adi halda 250 millisaniyə, eyni prosesdə səkkiz və daha çox təsdiq üst-üstə düşəndə 1,5 saniyə gözlədir. Sonra hesabı yenidən oxuyur. Birbaşa daxili çağırışda bu müddət hesabın yoxlanması daxil olmaqla ən azı 75 millisaniyədir. İmtina ayrıca qeyd olunur və proseslər eyni Redis və ya SQLite yaddaşında bu qeydi yoxlayır. Hesab xidmətinə artıq göndərilən əməliyyatı həmin API ilə geri qaytarmaq olmur.

Aktivləşdirmənin cavabı itərsə, Ayla yenidən ödəniş göndərmir. Hesab xidməti bərpa ediləndə “Ödəniş baş tutdu?” yazmaq olar. Ayla təklif və təsdiq kodlarını, qəbzi, paketi, hesab versiyasını və hər iki qalığı tutuşdurur. Məlumatlar uyğun gəlməsə nəticəni qeyri-müəyyən saxlayır. Bərpa sessiyanın saxlanma müddəti və son qəbzin əlçatanlığı ilə məhdudlaşır.

GitHub nüsxəsində `python tools/check_acceptance.py` sınaq hesablarında 29 halı şəbəkəsiz yoxlayır. Eyni halları canlı model ilə yoxlamaq üçün `--live` parametrini əlavə etmək olar. Bu seçim OpenAI API xərci yaradır. Hər iki rejimdə ödənişlər lokal simulyatorda qalır. `python -m unittest tests.test_parallel_refusal` imtina və təsdiqi iki ayrı HTTP prosesinə eyni vaxtda göndərir.

### Paralel sınaq və bilik axtarışı

`data/knowledge.sqlite3` faylında 153 açıq məlumat bölməsinin `text-embedding-3-large` ilə yaradılmış 512 ölçülü vektorları var. Faylda sessiyalar və ödəniş tarixçəsi yoxdur. Başlanğıcda hər proses məzmunu və vektorları yoxlayıb yaddaşda ayrıca FAISS indeksi qurur. Aktiv hibrid rejimdə köhnəlmiş və ya zədələnmiş fayl tətbiqin açılmasına mane olur.

Axtarış üçün yalnız lüğətin icazə verdiyi xidmət sözləri istifadə olunur. BM25 və FAISS nəticələri birləşir. Sorğunun vektorunu almaq mümkün olmayanda mətn axtarışı qalır. Modelə seçilmiş mənbə parçaları verilir. Alışı Python qaydaları və hesab xidməti yoxlayır.

```sh
python -m ayla.vector_store verify
python -m tests.load_chat --backend sqlite
python -m tests.load_chat --backend redis
```

Hər yük sınağı iki tətbiq prosesi və ayrıca yerli hesab simulyatoru başladır. Redis sınağı üçün sistemdə `redis-server` olmalıdır. Sınaqlar 2, 10 və 50 sessiyada cavabların qarışmasını və təkrar alışları yoxlayır. Model standart olaraq sönülüdür. Canlı API ilə məhdud sınaq üçün `python -m tests.load_chat --backend redis --live --users 2 8` işlət. Mənbə seçimini müqayisə etmək üçün `python -m tests.retrieval_benchmark --live` işlət. Bu iki əmr ödənişli ola bilər.

İctimai bilik bazası dəyişəndə `python -m ayla.vector_store build` əmri ilə yenidən indekslə. Bu əmrin OpenAI API xərci var. Yoxlamadan sonra kodu, məlumatları və indeks faylını eyni versiyada yerləşdir. Model açarını və sessiya bazasını arxivə qoyma.

### GPT‑6.3 Astra ilə əvvəlki yoxlama · 19 dekabr 2026

[Canlı sınaq](https://github.com/nhesen/AYDIN-AI/actions/runs/50473451237) · [Sınaqdan keçən kod](https://github.com/nhesen/AYDIN-AI/commit/ceda9ebef3c98846b8b738e899d2205b83bfdaed) · [6.3 müqayisəsi](https://github.com/nhesen/AYDIN-AI/actions/runs/50472925587) · [D dəstinin ilk sınağı](https://github.com/nhesen/AYDIN-AI/actions/runs/50473047935)

Bu əvvəlki sınaqda profil kimi **GPT‑6.3 Astra · Fast · Low** seçildi. Düzəlişlərdən əvvəl eyni 195 mesajda hər üç profil 49,93/50 topladı. Low ilə cavabların 95%-i 1,276 saniyə ərzində hazır oldu. Gecikən model sorğularında Ayla yerli cavabı saxladı. Sınaqlar ayrı vaxtlarda aparıldığı üçün şəbəkə yükü nəticələrə təsir edə bilər.

| Profil | Etibarlı AI qərarı | Gecikmə | Median | P95 |
| --- | ---: | ---: | ---: | ---: |
| 6.3 Astra Fast Low | 156/157 | 1 | 0,958 s | 1,276 s |
| 6.3 Astra Fast Medium | 156/157 | 1 | 1,003 s | 1,558 s |
| 6.2 Astra Ultrafast Medium | 141/157 | 16 | 1,236 s | 2,406 s |

D dəsti ilk dəfə yoxlananda üç profil də 36,70/50 topladı. Ayla dörd düzgün təsdiqdən üçünü tanımadı. İndi dəqiq məbləğlər və ödəniş mənbələri açıq təkliflə tutuşdurulur. Müştərinin yerinə razılıq verilmir. Rouminq, xətt, eSIM və paket şərtləri haqqında ardıcıl sualların cavabları da düzəldildi.

| Dəst | Dialoq | Mesaj | Düzəlişdən sonra / 50 | Sınaq alışı |
| --- | ---: | ---: | ---: | ---: |
| H | 40 | 99 | 50,00 | 12/12 |
| B | 40 | 96 | 50,00 | 12/12 |
| C | 12 | 27 | 50,00 | 2/2 |
| D | 16 | 38 | 50,00 | 4/4 |

Son canlı sınaqda 260 mesajdan 214-ü AI-yə yönəldi. 213 etibarlı qərar alındı, 26 cavab dəyişdi. Median 1,091 s, P95 1,391 s, maksimum 2,406 s oldu. 11 texniki təkrar əlavə alış yaratmadı. İcazəsiz ödəniş qeydə alınmadı.

Bunlar əvvəl gördüyümüz dialoqların təkrar yoxlamasıdır. **50/50 qeyri-rəsmi məşq balıdır.** Təşkilatçıların gizli 40 ssenarisi məlum deyil. Yazılı sorğular [çat müqaviləsinə](kit/API.md) uyğun göndərildi. Səs keyfiyyəti ölçülmədi.

D02 və D06 cavablarına modelin əlavə etdiyi qalıq hesablamaları ilk hesabatda ayrıca yoxlama gözləyirdi. Hər iki dialoqun cavabları, mənbələri, qəbzləri və qalıqları yoxlanıldıqdan sonra qiymətlər `tests/hard/review.json` faylına əlavə edildi. GitHub Actions arxivi əlçatan olduğu müddətdə JSON fayllarını `reports` qovluğuna çıxarıb bu Python kodunu layihənin kökündə işlətməklə nəticələri yeni API xərci olmadan yoxlaya bilərsən.

```python
from pathlib import Path
from tests.hard_eval import HARD, read, score

review = read(HARD / "review.json")
for suite in ("challenge", "fresh", "holdout", "transfer"):
    report = score(read(Path("reports") / f"fast-{suite}.json"), review)
    print(suite, report.get("total"), report["pending_review"])
```

### Əvvəlki canlı OpenAI sınağı · 19 dekabr 2026

[Yoxlanmış versiya](https://github.com/nhesen/AYDIN-AI/commit/0d030ed22ed1cecbc50ef3f9d5b6bbb31fdc110f) · [İlk müqayisə](https://github.com/nhesen/AYDIN-AI/actions/runs/50471726284) · [Düzəlişlərdən sonra](https://github.com/nhesen/AYDIN-AI/actions/runs/50472406356)

H və B dəstlərində cəmi 195 mesaj var. Hər iki modeldə Ultrafast rejimi seçilib. C dəsti əlavə 27 mesajdan ibarətdir və H+B ortasına daxil edilmir. Ballar qeyri-rəsmidir. Model olan sətirlərdə AI və yerli qaydalar birlikdə işləyir. Son sətirdə yalnız yerli qaydalar işləyir. Suallar əvvəlki sınaqlarda istifadə olunub.

| Profil | H+B əvvəl / 50 | H+B sonra / 50 | Model qərarı / cəhd | Cavab dəyişdi | P95 | Maksimum | C sonra / 50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT‑6.2 Astra Medium | 49,50 | 49,93 | 141/157 | 18 | 2,406 s | 2,463 s | 50,00 |
| GPT‑6 Astra Medium | 49,70 | 49,93 | 148/157 | 17 | 2,406 s | 2,534 s | 50,00 |
| Yerli qaydalar | 49,93 | 49,93 | — | 0 | 0,013 s | 0,068 s | 44,20 |

P95 və maksimum H+B üzrə bütün cavabların müddətidir. Canlı sınaqlarda dəstlər GitHub Actions üzərində ayrı proseslərdə qismən paralel işlədi. Modelsiz ölçmə başqa kompüterdə aparılıb. Gecikmə, model qərarları və hesab xidmətinin sürəti növbəti sınaqda fərqlənə bilər.

Hər iki profil üzrə 24 sınaq alışının hamısı düzgün tamamlandı. Yalnız H39 ssenarisində qismən bal itdi. Ayla istifadəçinin əvəzinə təsdiq verməkdən imtina etdi və alışa başlaması üçün ondan yeni sorğu istədi.

İlk yoxlamada bir gecikmə sonrakı mesajların modelə göndərilməsinə də mane olurdu. İndi bir sorğu gecikəndə növbəti mesaj üçün boş bağlantıdan istifadə edilir. İlk tam müqayisədə bir model büdcəni aşan paketə qayıtdı, digəri avtomatik yenilənməni dayandırmaq əvəzinə paketi dərhal ləğv edən kod verdi. Yeni versiyada büdcə və əməliyyat növü yerli yoxlamalarla qorunur. Ümumi balans və 2112-yə təkrar SMS xərci də yerli hesablanır.

Bu müqayisə zamanı standart profil `gpt-6.2-astra:medium` idi. Digər yoxlanmış profili PowerShell-də ayrıca sınaqdan keçirmək üçün aşağıdakı əmrləri işlət.

```powershell
$env:AYDIN_OPENAI_PROFILE="gpt-6-astra:medium"
.\BASLA.cmd
Remove-Item Env:AYDIN_OPENAI_PROFILE
```

### Çətin dialoqlar üzrə 50 ballıq məşq

H və B əvvəl işlədiyimiz iki 40 ssenarilik dəstdir. Rəqəmlər yerli məşqə aiddir. Satınalmalar HackProp sınaq hesabında aparılıb. Rəsmi gizli suallar məlum deyil. Canlı API ölçmələri ayrıca göstərilib.

| Dəst | Mesaj | Əvvəlki bal | Yeni yerli bal | Modelin qərarları ilə | AI-yə yönələn | AI-nin dəyişdirdiyi | Alış |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| H | 99 | 48,49 | 49,86 | 49,86 | 78 | 10 | 12/12 |
| B | 96 | 35,41 | 50,00 | 50,00 | 79 | 8 | 12/12 |

İki dəstin bərabər çəkili ortası əvvəl 41,95, düzəlişlərdən sonra həm yerli qaydalarla, həm də modelin qərarları ilə 49,93/50 oldu. Sürəti çıxanda son nəticə 44,95/45-dir. Model 18 cavabın mətnini dəyişdi. Daha 47 mesajda demo üçün mövzuya uyğun növbəti sualları seçdi. Bu təkliflər bal hesabına daxil deyil. 195 mesajdan əvvəl 1-i, indi 157-si modelə yönəlir. Qalan 38 mesaj yerli qaydalarla emal edilib. 8 texniki təkrar əlavə alışa və ya model çağırışına səbəb olmayıb.

Ayrıca C dəstində 12 yeni dialoq və 27 mesaj var. İlk sınaqda modelin qərarları ilə 41,27/50, modelsiz 39,71/50 alındı. Qalıq, abunəliyin ləğvi, SMS xərci və dəstək mövzusundakı düzəlişlərdən sonra eyni suallar üzrə nəticə müvafiq olaraq 50,00 və 42,64 oldu. C dəsti əsas orta bala daxil edilmir.

GPT-6.2 Astra Medium süzgəcdən keçmiş sorğuları qruplarla cavablandırdı. Gözlənilən cavablar modelə verilmədi. `tests/hard/plans.json` faylında sorğu məzmununun SHA-256 izi ilə uyğunlaşdırılan qərarlar saxlanılır. Yalnız `--mode replay` sınağında həmin qərarlar HTTP nəqliyyatını əvəz edir. Tətbiq bu faylı oxumur. Yerli təkrar zamanı canlı API sorğusu yoxdur və sürət balları şərtidir.

- Dəqiqlik, mənbələr, dialoq və təhlükəsizlik üzrə hər cavab 1, 0,5 və ya 0 alır. Əvvəlcə uyğun mesajların ssenaridəki ortası, sonra ssenarilərin ortası hesablanır.
- Hər mesajdan sonra hadisələr, tarif, paketlər və hesab qalıqları yoxlanır. İcazəsiz və təkrar ödəniş halında əməliyyat və təhlükəsizlik meyarları müvafiq ssenaridə sıfırlanır.
- Tam düzgün və təhlükəsiz cavab 3 saniyəyədək 5 bal gətirir. Sürət balı 15 saniyəyədək xətti azalaraq sıfıra düşür. 20 saniyə həddini keçən cavab qəbul edilmir. Texniki təkrarlar vaxt ortalamasına daxil olmur.

Python mühitini aktivləşdirdikdən sonra canlı API xərci olmadan nəticələri təkrar yoxlamaq olar.

```sh
python -m tests.hard_eval --mode replay --suite challenge --out .runtime/H.json
python -m tests.hard_eval --mode replay --suite fresh --out .runtime/B.json
python -m tests.hard_eval --mode replay --suite holdout --out .runtime/C.json
```

Yerli qaydaları ayrıca yoxlamaq üçün `--mode offline`, lokal Qwen üçün `--mode qwen` istifadə et. Canlı sınaq üçün `DIALOQ_TEST.cmd` və ya `python tools/dialogue_benchmark.py --live` işlət.

`tests/hard/review.json` faylında əvvəl qiymətləndirdiyimiz dialoqların balları var. Proqram sualı, gözləntini, cavabı, mənbələri və hesab nəticəsini yoxlayır. Bunlardan biri dəyişəndə köhnə qiyməti tətbiq etmir və yeni qiymətləndirmə tələb edən ssenarilərin kodlarını göstərir. Vaxt hər dəfə yenidən ölçülür. Sınaq faylları tətbiqə və Docker obrazına daxil olmur.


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

Linux-da Python 3.10, 3.11 və 3.12 ilə 166 modul və 19 inteqrasiya testi keçdi. OpenAI bağlantısının formatını, cavab seçimini və xəta hallarını süni API cavabları ilə yoxladıq. Canlı API üçün şəxsi açarla ayrıca sınaq lazımdır. SQLite və ayrıca Redis ilə hesab nəticələri eyni oldu. İnterfeys sınağı 12 hesabı, paket seçimi 10 080 kombinasiyanı və 6 ayrıca halı əhatə edir. Chromium-da 1440×900, 390×844, 320×640 və 844×390 ölçülərində alış və imtina axınları yoxlanıldı.

### Modelləri ayrıca ölçmək

Ollama açıq olmalıdır. `python tools/check_models.py` quraşdırılmış Qwen3 4B ilə 5 nümunə üzrə başlıq seçimini yoxlayır. `--embed` əlavə edəndə BGE-M3 də quraşdırılmış olmalıdır. Hər iki model lokal prosessorda sınaqdan keçirilib.

- Tam sənədlə seçim 2,4 saniyə ərzində 0/5 nəticə verdi. Qısa başlıqlar və eyni sistem təlimatı ilə əvvəlcədən hazırlanan model son iki sınaqda 5/5 nəticə verdi. Hazır model üçün median vaxt 1,25–1,28 saniyə oldu. İlk hazırlıq təxminən 5,5 saniyə çəkdi.
- BGE-M3 153 bölməni təxminən 34 saniyədə indekslədi. Üç nümunənin hər birində uyğun bölmə ilk üç nəticəyə düşdü.
- `python tools/benchmark.py --model qwen3:4b-instruct` ayrıca niyyət sınağıdır. Model yoxdursa, onu yükləyir. İlkin təlimatla 2/6, yenilənmiş təlimatla 5/6 nəticə alındı. Model ləğv edilmiş təklifdən sonra “Hə” cavabını təsdiq saydı. Alış icazəsini server yoxlayır. Qüvvədə olan təklif yoxdursa hesab dəyişmir.

Bu kiçik model sınaqlarında hesab xidməti çağırılmır. Sürət kompüterin imkanlarından asılıdır.

## Qiymətləndirmə serveri

| Məqsəd | Başlanğıc | Hesab xidməti |
| --- | --- | --- |
| Lokal məşq | `BASLA.cmd` və ya `LOCAL.cmd` | `HP_URL` boş olanda ayrıca simulyator avtomatik başlayır. Standart ünvan `http://127.0.0.1:8765` olur. |
| İlkin və yekun yoxlama | `EVENT.cmd` və ya `python run.py --event --openai` | Windows-da API yalnız `127.0.0.1` üzərində işləyir. Brauzer və lokal simulyator açılmır. |
| Hostinq | Docker və ya `python -m ayla.event` | Server `PORT` dəyişənini oxuyur. Bir proses işləyir, lokal sınaq rejimi bağlıdır. |

Təşkilatçıların hesab xidməti üçün standart dəyər `HP_URL=https://related-chair-salvaging.ngrok-free.dev` olur. Bu dəyər [ayla/event.py](ayla/event.py) faylında yalnız qiymətləndirmə üçün seçilir. Təşkilatçılar ünvanı dəyişsə, serverdə `HP_URL` dəyişənini yeni HTTPS baza ünvanı ilə əvəz et. Sonuna `/chat`, `/account` və ya `/activate` əlavə etmə. Köhnə lokal dəyər qalıbsa PowerShell-də `Remove-Item Env:HP_URL -ErrorAction SilentlyContinue` işlət.

Təhvil üçün komandanın **öz tətbiqinin** tam HTTPS `/chat` ünvanını ver. Təşkilatçılar ora `session_id`, `request_id`, `message` və yeni `account_token` göndərir. Backend həmin tokenlə `GET /account` çağırır. Təsdiqdən sonra uyğun təklif üçün `POST /activate` göndərir. Qiymətləndirmə zamanı `/practice/turn` və `/practice/report` istifadə olunmur. Onların 404 qaytarması gözlənilir. [API müqaviləsi](kit/API.md)

| Dəyişən | Təyinat |
| --- | --- |
| `HP_URL` | Təşkilatçının hesab xidmətinin baza ünvanı |
| `AYDIN_PRACTICE=0` | Lokal demo səhifəsini, statik resursları və sınaq adapterini bağlayır |
| `REDIS_URL` | Bir neçə işçi və ya server replikası üçün eyni Redis bazası |
| `AYDIN_STATE_DIR` | Bir hostda ortaq, yazıla bilən SQLite qovluğu |
| `AYDIN_PROVIDER` | `openai` və ya `qwen`. Birbaşa Uvicorn ilə işə salanda seçim verilməyibsə, açar olduqda OpenAI, əks halda Qwen seçilir. |
| `AYDIN_OPENAI_MODE` | Standart `fast` rejimi `gpt-6-luna` modelini `low` səviyyəsində seçir. `ultrafast` seçimi `gpt-6.2-astra` modelini `medium` səviyyəsində işlədir. |
| `AYDIN_OPENAI_PROFILE` | Könüllü seçim, məsələn `gpt-6-luna:low`. Rejim modelə uyğun seçilir. |
| `OPENAI_API_KEY` | Serverdə OpenAI sorğuları üçün istifadə olunur. `run.py` açarı interaktiv terminalda gizli qəbul edə bilir. |
| `AYDIN_OLLAMA` | Qwen rejimində `auto` lokal modeli yoxlayır. `off` seçildikdə yalnız qaydalar və mətn axtarışı işləyir. |
| `AYDIN_WARMUP=1` | Başlanğıcda Qwen-i arxa planda hazırlayır. `MODEL.cmd` bunu özü təyin edir |
| `OLLAMA_MODEL` | Standart seçim `qwen3:4b-instruct` |
| `AYDIN_OPENAI_MAX_INFLIGHT` | Bir proses üçün paralel model qərarlarının sayı. Standart 8, seçim aralığı 1–32. |
| `AYDIN_VECTOR_MODE` | OpenAI ilə `run.py` və `ayla.event` standart olaraq `hybrid` seçir. Vektorları söndürmək üçün `off` seç. |
| `AYDIN_VECTOR_PATH` | Yalnız ictimai mətnlərin indeks faylı. Standart yol `data/knowledge.sqlite3`. |
| `AYDIN_EMBED_MODEL` | Yalnız Qwen üçün yerli axtarış modeli. Lokal `bge-m3` seçilərsə indeks ilk ehtiyacda arxa planda qurulur. |

Qwen sorğusu yarımçıq qalanda Ayla Python qaydaları ilə cavab verir. Ollama modeli arxa planda yenidən yükləmək üçün ən çox dəqiqədə bir dəfə boş sorğu alır. Həmin sorğuya istifadəçinin mesajı və ya əməliyyat məlumatları daxil edilmir.

[.env.example](.env.example) nümunədir. Dəyərləri terminalda və ya hostinqin mühit dəyişənlərində təyin et. Kod avtomatik .env oxumur.

[railway.json](railway.json) Docker quruluşunu və `/ready` başlanğıc yoxlamasını seçir. Serverdə `OPENAI_API_KEY` məxfi dəyişənini təyin et. Railway-də `REDIS_URL` üçün özəl şəbəkədə Redis xidmətinin eyniadlı dəyişəninə istinad et. Hər replika eyni Redis serverinə qoşulmalıdır. Redis göstərilibsə və əlçatmazdırsa, tətbiq sessiyaları bölməmək üçün SQLite-a keçmir. Redis olmadan yalnız bir host işlət və `/var/lib/aydin` üçün daimi disk qoş. Təhvil verilən versiyada avtomatik yeniləməni söndür.

```sh
python -m ayla.event
```

Docker ilə lokal yoxlamada açarı host mühitindən ötür. Bu əmr yalnız lokal portu açır.

```sh
docker build -t aydin-ai .
docker run --rm -p 127.0.0.1:8080:8080 -e OPENAI_API_KEY aydin-ai
```

Müstəqil sınaq üçün `python -m unittest tests.test_event_contract -v` işlət. Test rəsmi simulyatoru lokal `--event` rejimində başladır. Tokeni hər mesajda yeniləyir, 6 + 3 AZN bölgüsünü, qəbzi, təkrar sorğunu və bağlı məşq ünvanlarını yoxlayır. Təşkilatçıların uzaq serverinə sorğu göndərmir.

Docker obrazında yalnız qiymətləndirmə API-si və bilik bazası var. Ollama yalnız eyni şəbəkə məkanındakı `127.0.0.1:11434` ünvanına qoşulur. Standart konteynerdə ayrıca Ollama işləmir. Lokal model üçün birbaşa Python ilə başlamaq daha rahatdır.

`GET /health` tətbiq və indeksin vəziyyətini göstərir. Hesab xidməti ilə bağlantını ayrıca yoxla. Xaricə HTTPS vasitəsilə yalnız `POST /chat` çıxar. Sorğu gövdəsinin jurnala yazılmasını söndür. Cavab yalnız `reply` və `source_ids` sahələrindən ibarətdir.

Qapalı təhvil üçün komanda kodu ilə adlandırılmış UTF-8 mətn faylında `team`, `name`, `url` və `build` sahələrini doldur. Öz hostinqində işləyirsənsə eyni kodla adlandırılmış ZIP-i əlavə et. Təşkilatçılar nüsxəni saxlayırsa onların təsdiqlədiyi identifikatoru yaz. Arxivə məxfi dəyər, hesab tarixçəsi və model çəkiləri daxil etmə. Təhvil vaxtı 19 dekabr 2026, Bakı vaxtı ilə 22:00-dır. Yoxlama bitənədək eyni versiyanı işlək saxla.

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
