# Azərbaycan işarə dili dəstəyi (sınaq)

Cavabın yanındakı **İşarə ilə göstər** və maskot düymələri yerli avatar panelini açır. Göstəriş **Başlat** əmri ilə başlayır. Pauza, əvvəlki/növbəti işarə, təkrar, sürət və böyütmə mövcuddur.

Bu, tam cümlə tərcüməçisi deyil. 72 söz işarəsi və 32 hərfin qeydə alınmış koordinatları göstərilir. Paket, balans və tarif kimi bazada olmayan sözlər sürətli rejimdə bütöv yazılır. “Barmaq əlifbası” seçimi onları hərf-hərf göstərir. Uyğun olmayan simvollar və onluq məbləğlər dəyişdirilmədən mətnlə göstərilir. Tam yazılı cavab həmişə saxlanılır.

Cümlə quruluşu, avatarın əl kontaktları və mimikasının başa düşülməsi Azərbaycan işarə dili mütəxəssisi və istifadəçilərlə hələ yoxlanılmayıb. Tərcümə dəqiqliyi barədə faiz iddiası yoxdur.

## Mənbələr

- AzSLD: Nigar Alishzade və Jamaladdin Hasanov, [DOI 10.5281/zenodo.14222948](https://zenodo.org/records/14222948), CC BY 4.0.
- [Chevir](https://github.com/Chevir-App-Development-Team/chevir-web) tərəfindən çıxarılmış, fərdi fayllarda **AzSLD / CC BY 4.0** kimi qeyd edilmiş hərəkətlərin məhdud alt dəsti. Video və kadr metadatası `assets/signs/azsl.json` daxilində saxlanır. Atribusiya `assets/signs/ATTRIBUTION.txt` faylındadır.
- Chevir proqram kodu, VRM avatarı, Slovo və JestDili materialları daxil edilməyib.
- Bənövşəyi avatar DigiCell üçün hazırlanıb; rəsmi Aicell modeli deyil.

Əl koordinatları dəyişdirilmir və sağ-sol əks olunmur. 2D Canvas təsviri qeydə alınmış nöqtələrdən yaradılır; dərinlik çəkiliş sıralamasında nəzərə alınır. Bu üsulun 3D məkan və mimika məhdudiyyətləri var. Mənbədəki texniki `quality` göstəricisi tərcümə dəqiqliyi deyil.

## Məxfilik və ödəniş

Avatar yalnız ekranda göstərilən, mövcud məxfilik filtrindən keçmiş cavabı alır. Məbləğləri gizlətmək, yeni sessiya, girişin bağlanması və səhifədən çıxış əvvəlki mətni və hərəkətləri təmizləyir. Cavablar avatar tərəfindən saxlanılmır və xaricə göndərilmir.

Yalnız eyni origin-dən statik işarə bazası ilk istifadədə yüklənir. Oflayn keşi söhbət məzmunu daşımır. Avatarın oynatdığı “bəli” və “təsdiq” alış razılığı deyil. Komponent hesab və ödəniş endpoint-lərinə müraciət etmir. Rəsmi `/chat` müqaviləsi dəyişmir.

## Yoxlama

`node tests/signs.cjs` bütün söz/hərf kadrlarını, mənbələri, dəqiq məbləğləri, inkarları, korlanmış məlumatın rəddini və lokal işləmə sərhədlərini yoxlayır. CI bu testi işə salır.

`tests/signs_browser.cjs` Playwright ilə ayrılmış, OpenAI açarı olmayan practice serverinə qarşı işlədilir (`UI_PORT`). Mobil/masaüstü görünüş, animasiya, pauza, fokus, məxfilik, XSS, gecikmiş məlumatın sessiyadan sonra göstərilməməsi və yalnız ayrıca açıq təsdiqlə ödəniş yoxlanılır. `SIGN_SCREENSHOTS` mövcud qovluğa verilərsə görüntülər saxlanılır.

Yeni söz üçün fərdi mənbə/lisenziya və Azərbaycan işarə dili üzrə mütəxəssis yoxlaması lazımdır. Türk/ASL/RSL işarəsini Azərbaycan işarəsi adı ilə əvəz etməyin.

Təkrarlanan tam brauzer yoxlaması: `python -m tests.run_sign_browser` (Playwright/Chromium quraşdırılmış olmalıdır). Bu komanda serverləri öz ayrılmış portlarında açır, OpenAI açarını silir, testdən sonra birbaşa simulator SQLite bazasında yalnız bir açıq təsdiqli alış olduğunu və digər sessiyaların dəyişmədiyini yoxlayır.

