# Ayla üçün əlavə alətlər

Əmrləri repozitoriyanın əsas qovluğunda, Python virtual mühitində icra et. Adi işəsalma üçün [BASLA.cmd](../BASLA.cmd) kifayətdir.

## Windows seçimləri

| Fayl | Nə edir |
| --- | --- |
| [OPENAI.cmd](windows/OPENAI.cmd) | OpenAI Fast rejimini seçir. |
| [ULTRAFAST.cmd](windows/ULTRAFAST.cmd) | Alternativ Ultrafast rejimini seçir. API xərci daha yüksək ola bilər. |
| [LOCAL.cmd](windows/LOCAL.cmd) | Açarsız yerli rejimi başladır. İstifadəçinin modelini dəyişmir. |
| [MODEL.cmd](windows/MODEL.cmd) | Ollama ilə Qwen modelini yükləyir. Əlavə axtarış modelini yükləməzdən əvvəl seçim verir. |
| [MODEL_TEST.cmd](windows/MODEL_TEST.cmd) | Ödənişli model müqayisəsi aparır. Qısa sınaq üçün ən çox 48, tam sınaq üçün 384 model sorğusu nəzərdə tutulur. |
| [DIALOQ_TEST.cmd](windows/DIALOQ_TEST.cmd) | İki dəstdə 195 mesajlıq ödənişli dialoq sınağını başladır. |

Standart model üçün `AYDIN_OPENAI_PROFILE` dəyişənini boş saxla. Əl ilə təyin edilmiş profil rejim seçimini üstələyə bilər. `python run.py --check-openai` açıq şəkildə başladıldıqda bir ödənişli API sorğusu göndərir.

## Yoxlamalar

- `python tools/check_acceptance.py` sınaq hesablarında imtinanı, limitləri, təkrar ödənişi və itmiş qəbzi yoxlayır.
- `python -m tests.hard_eval --mode offline --suite challenge` daxili məşqi başladır. Digər dəstlər `fresh`, `holdout` və `transfer` adlanır. Bunlar rəsmi müsabiqə nəticəsi vermir.
- `python -m tests.load_chat --backend redis --users 2 10 50 100` müvəqqəti lokal Redis ilə paralel dialoqları yoxlayır.
- `python tools/compare_openai.py --help` müqayisə seçimlərini göstərir. `--live` açıq şəkildə verildikdə real sorğular göndərilir. Uyğun ölçmə saxlanıbsa `python run.py --best-measured` istifadə edilə bilər.
- `python -m ayla.vector_store build` yalnız bilik bazası dəyişdikdə istifadə olunur. Bu əməliyyat ödənişli embedding sorğuları göndərir. İndeksi yoxlayıb paketdəki sabit nəzarət dəyərini yeniləmədən buraxılış hazırlama.

## Buraxılış

`python tools/package_event.py dist` yeni qovluqda T01.zip yaradır. Yalnız [manifestdə](package_event.py) göstərilən fayllar paketlənir. Testlər, ölçmə skriptləri, canlı açarlar və lokal sessiyalar təhvil paketinə daxil edilmir. Təqdim olunan interfeysdəki hər yeni resursu manifestlə tutuşdur.
