# LLM entegrasyonu: deneysel değerlendirme ve düzeltme yol haritası

**Tarih:** 7 Eylül 2026  
**Kapsam:** `g4llm.py`, `g4autofill.py`, `g4llmui.py`, ilgili çalışma çözümleyicisi ve testler.  
**Yöntem:** Mevcut regresyon testleri, kontrollü hata deneyleri, yerel HTTP sunucuları ve gerçek Ollama modeliyle uçtan uca taslak üretimi/uygulama/çözümleme.

## 11 Eylül 2026 uygulama güncellemesi

Bu raporun ilk değerlendirmesinden sonra LLM akışına model kurma ve mevcut
modeli düzenleme desteği eklendi. Qwen artık mevcut `SystemSpec` içindeki gövde,
şekil, ebeveyn, konum, malzeme karışımı, sıcaklık ve fizik anahtarlarını okur;
yalnızca istekte açıkça bulunan değişiklikleri `add / edit / remove` işlemleri
olarak önerir. İşlemler canlı model yerine bir kopyada uygulanır ve Geant4
geometri doğrulamasından geçirilir.

Arayüz, metinsel çalışma önerisinin yanında mevcut veya önerilen geometrinin
2B/3B önizlemesini gösterir. Düğme `Apply proposal` olarak değiştirildi.
Kullanıcı bu düğmeye basana kadar ne çalışma ne de model değişir. Kabul sırasında
model ve çalışma kopyalanır, tüm geometri kontrolleri ve çalışma çözümlemesi
kopyalarda tamamlanır, ardından iki canlı nesne birlikte güncellenir. Enjekte
edilmiş geç çözümleme hatasında iki nesnenin de serileştirilmiş durumu aynı
kalmıştır; bu, aşağıdaki F3 bulgusunu LLM uygulama yolu için kapatır.

Gerçek `qwen2.5:7b-instruct` ile üç akış denendi:

- Açık `rmin / rmax / half_z` kullanan istek, boş modelde eksiksiz ve geçerli
  bir su gövdesi üretti; canlı model 0 gövdede kalırken önizleme 1 gövde gösterdi.
- Mevcut `Core` gövdesinin yarıçap ve sıcaklık düzenlemesi doğru önerildi;
  belirtilmeyen su karışımı korundu. Qwen'in boş bileşen listeli `contents`
  nesnesi deterministik olarak “koru” biçiminde düzeltildi ve kullanıcıya
  düzeltme kaydı olarak gösterildi.
- “1 m çapında, 2 m uzunluğunda silindir” gibi doğal boyut anlatımı güvenli
  biçimde `rmax=0.5 m`, `half_z=1 m` değerlerine çevrildi. Qwen'in yeni gövdeyi
  eksik `add` ve ayrı `edit` işlemlerine bölmesi birleştirildi ve kayda alındı.

Tam uçtan uca denemede Qwen, yeni `Tank` gövdesini oluşturdu; `temperature_max`
hedefini bu gövdeye bağladı; 1000 W yükü ve 3600 s çalışma süresini çıkardı.
Canlı model öneri boyunca değişmedi. Qwen ayrıca gereksiz bir `HeatSource`
gövdesi önerdi; bilinmeyen içeriği nedeniyle bu işlem reddedildi ve düzeltmeler
listesinde gösterildi. Seçilen ısı yönteminin katalog varsayılanları hâlâ kullanıcı
kontrolü gerektiren uyarı olarak kalır.

Regresyon sonucu: mevcut `tests/test_autofill.py` içindeki 103 kontrol ve yeni
`tests/test_model_autofill.py` içindeki oluşturma, düzenleme, kanıt, ebeveyn,
önizleme ve atomik uygulama kontrolleri başarılıdır. Tk pencere testi bu çalışma
ortamında yine kullanılabilir `init.tcl` bulunamadığı için uygulama koduna
ulaşmadan durmuştur; görsel yerleşim gerçek masaüstü Python/Tk ortamında ayrıca
kontrol edilmelidir. Aşağıdaki F4 ve zamanlı olay bulguları bu değişiklikle
kapanmış sayılmaz.

## 1. Yönetici değerlendirmesi

Entegrasyon temel bağlantı ve taslak üretimi bakımından çalışıyor. Yerel model bulunabiliyor, JSON üretimi kullanılabiliyor, bazı model hataları deterministik kurallarla düzeltiliyor ve kullanıcı geometrisi korunuyor. Buna rağmen mevcut testlerin başarılı olması, üretilen çalışmanın kullanıcı isteğini eksiksiz temsil ettiğini göstermiyor.

En önemli açıklar şunlar: birim ve alıntı doğrulaması yanlış sayıları kabul edebiliyor; taslağı uygulama işlemi hata halinde kısmen değişiklik bırakıyor; boş alanların anlamı belirsiz olduğu için eski çalışma verileri yeni taslağa taşınabiliyor; desteklenmeyen bir hedefin gövde kapsamı genişletilebiliyor. Zamanlı olayların çıkarılması ise henüz tamamlanmış bir özellik değil.

**Karar:** Özellik, sonuçları kullanıcı tarafından ayrıntılı incelenecek bir çalışma taslağı yardımcısı olarak kullanılabilir. Denenen akışlardan hareketle, doğal dildeki karmaşık talebi doğrudan eksiksiz ve çalıştırılmaya hazır bir fizik çalışmasına dönüştürdüğü kabul edilmemelidir. Öncelikli yatırım model büyütmekten önce veri doğrulaması, mevcut çalışma üzerine uygulama ve eksikliklerin açık temsilidir.

## 2. Test ortamı ve sınırlar

- Windows / PowerShell; proje içindeki `.venv-engines/Scripts/python.exe`, Python 3.12.14.
- Gerçek sunucu: `http://127.0.0.1:11434`; model: `qwen2.5:7b-instruct`.
- Kayıtlı ayarlar: sıcaklık 0,1; bağlam ayarı 8192; istek zaman aşımı 600 saniye. Ayarlar değiştirilmedi.
- Deneyler mevcut çalışma ağacındaki kodla yapıldı. Başlangıçta projede başka değişiklikler vardı; bunlar geri alınmadı veya rapor çalışmasına mal edilmedi.
- Fizik motorlarıyla sayısal simülasyon çalıştırılmadı. Gerçek model deneyleri taslak oluşturma, bellekte uygulama ve bağımlılık çözümleme düzeyindedir. Buradaki başarı, fizik sonuçlarının doğrulandığı anlamına gelmez.
- Üretim kodunda veya mevcut test dosyalarında düzeltme yapılmadı. Ek kontrollü deneyler Python'a standart girdiden verildi; uygulama ayarları ve çalışma dosyaları kaydedilmedi. Python çağrılarında `-B` kullanıldı.
- Görsel arayüzü başlatma denemesi `_tkinter.TclError: Can't find a usable init.tcl` hatasıyla durdu. Tcl/Tk yollarını yalnızca deney sürecinde belirtmek de sorunu çözmedi. Bu nedenle gerçek pencere üzerinde tıklama, yerleşim ve animasyon değerlendirmesi yapılmış sayılmamalıdır. Bu hata kullanılan test çalışma ortamının sınırlamasıdır; tek başına uygulamanın kullanıcının normal açılış ortamında bozuk olduğunu kanıtlamaz.
- Gerçek model senaryoları tek çalıştırmaya dayanır; model başarısı için istatistiksel doğruluk oranı verilmez.

## 3. Denenen özellikler ve ölçülen sonuçlar

| Deney | Gözlenen sonuç | Değerlendirme |
|---|---|---|
| Mevcut `tests/test_autofill.py` | 95 kontrol, 0 başarısız kontrol; 3 hedef tutuldu, 11 düzeltme bildirildi, geometri korundu | Mevcut regresyon kapsamı başarılı |
| Gerçek yerel sunucuda bağlantı + model listesi | İkisi birlikte yaklaşık 0,031 s; tek model bulundu | Bağlantı çalışıyor; bu süre üretim süresi değildir |
| Gerçek `discover()` | Yaklaşık 7,531 s; Ollama bulundu | Sunucu bulunmasına rağmen tüm adresler taranıyor |
| OpenAI uyumlu yerel sahte sunucu | `/v1/chat/completions`, `json_schema`, `{"answer":42}` başarıyla işlendi | Temel ikinci protokol yolu çalışıyor; gerçek LM Studio/vLLM testi değildir |
| Listede olmayan model adıyla `check()` | `True` ve modelin listelenmediğine dair mesaj | Test düğmesinin olumlu sonucu üretim yapabildiğini kanıtlamıyor; bu davranış kodda bilinçli tolerans olarak açıklanmış |
| Şemaya aykırı ama geçerli JSON | `{"goals":"wrong type"}` geri döndü | Yerel şema doğrulaması yok |
| Planlayıcıda `goals` liste yerine sözlük | `_ask()` kabul etti; `_read_goals()` `KeyError` verdi | Hata alan bazında yakalanmıyor |
| 400 / 401 / 404 / 429 hata enjeksiyonu | Her kodda 3 `_request` çağrısı | Tüm 4xx hataları biçim uyumsuzluğu gibi tekrar deneniyor |
| Gecikmeli gerçek yerel HTTP cevabı sırasında iptal | İptal 0,15 s'de istendi; `Cancelled` yaklaşık 1,516 s'de döndü | Aktif istek kesilmiyor; cevap sonrasında iptal fark ediliyor |
| Geçerli geometriyle çözümleme hatası enjeksiyonu | `RuntimeError` sonrasında başlık `ORIGINAL` yerine `CHANGED` kaldı | Uygulama atomik değil |
| Yeni taslakta boş yük listesi | Eski `heat_load=123` korunmuş kaldı | Boş liste temizleme anlamına gelmiyor |
| Bilinmeyen gövde `Atlantis` | `temperature` hedefinin `where` alanı `[]` oldu | Yerel hedef tüm kapsama genişletildi; düzeltme kaydı var |
| Türkçe/İngilizce süre karşılaştırması | `20 yıl` → 3600 s + uyarı; `20 years` → 631152000 s | Doğru model sayısı bile Türkçe kaynak doğrulanamadığında varsayılanla değiştiriliyor |

İptal ve hata testlerinde kontrol edilen yanıtlar kullanıldı. Bunlar gerçek modelin o hataları üretme sıklığını değil, entegrasyonun hata karşısındaki davranışını gösterir.

## 4. Gerçek modelle senaryo değerlendirmesi

Deney düzeneği `tests/manual_complex_autofill.py` içindeki 16 gövdeli reaktör modelidir. Her senaryo sonunda taslak yeni bir `Study` nesnesine uygulanıp çözülür; geometri deney öncesi kopyasıyla karşılaştırılır.

### 4.1. Kontrol çubuğu çekilmesi ve scram

**İstek:** 3 GW nominal termal güç, 40 mikrosaniye nötron üretim süresi, 1,2 saniyede scram, toplam 60 saniye; Core_Fuel nötron gücü ve tepe sıcaklığı, Moderator boşluk oranı ve trip durumu; güvenlik düzeyi.

**Çıktı:** 4 hedef, 6 fizik alanı, 17 açık soru; bunların 4'ü çalışmayı engelleyen zorunlu soru. Geometri değişmedi.

Başarılı davranışlar:

- `rated_power=3000000000.0` ve `generation_time≈4e-05` ilgili point-kinetics yöntemine gerçekten aktarıldı; deneyin aktarım kontrolü `True` döndü.
- Modelin 4,0 olarak verdiği üretim süresi, kaynak alıntısıyla 40 mikrosaniyeye düzeltildi.
- Modelin 120 saniyelik çalışma süresi 60 saniyeye düzeltildi.
- Açıklamada olmayan `1e14 n/cm2/s` nötron akısı atıldı.
- Modelin `design` seçimi metindeki güvenlik ifadesiyle `safety` olarak düzeltildi.
- 0,3 saniyelik zaman adımı, bildirilen fizik zaman ölçeği kontrolüyle 0,1 saniyeye indirildi. Bu bir kontrolün çalıştığını gösterir; bağımsız sayısal yakınsama testi değildir.

Eksikler:

- Core_Fuel için istenen `temperature_max`, bu gövdede uygun bulunmadığında `anywhere` haline geldi. Ardından Core_Fuel yanında Moderator, Core_Shroud ve Downcomer için de zorunlu sıcaklık soruları oluştu. Bu, yalnızca modelin yanlış cevabı değildir: kapsamı genişleten uygulama kuralı da hataya katkıda bulunuyor.
- 1,2 saniyedeki scram olayı uygulanmadı. Taslak, zamanlı olayların desteklenmediğini ve bu zamanın temsil edilmediğini doğru biçimde uyardı.
- Altı seçilmiş yöntem hâlâ katalog varsayılanları kullanıyordu; trip eşiği ve izlenen büyüklük gibi ayarlar kaynakla doğrulanamadığı için atıldı.

**Karar:** Parametre çıkarma ve bazı uydurma verileri engelleme çalışıyor; senaryo eksiksiz oluşturulmuş değil. Scram profilinin ayrıca girilmesi ve hedef kapsamının düzeltilmesi gerekiyor.

### 4.2. Station blackout / elektrik kaybı

**İstek:** Resirkülasyon akışının düşmesi, 30 saniye sonra ECCS devreye girmesi, iki saatlik çalışma, tepe RPV basıncı ve Core_Fuel sıcaklığı, buhar boşluk oranı, suppression-pool sıcaklığı, trip eşikleri; başlangıçta 18 MW bozunma ısısı.

**Çıktı:** 4 hedef, 4 fizik alanı, 8 açık soru; 2 zorunlu soru açık. Geometri değişmedi.

Başarılı davranışlar:

- Modelin `18` olarak verdiği ısı yükü, alıntıdaki 18 MW üzerinden `18000000 W` olarak düzeltildi; iki saatlik süre doğru okundu.
- Buhar boşluk oranı hedefi uygun rol eşleştirmesiyle Steam_Dome'a taşındı; suppression-pool sıcaklığı doğru gövdede kaldı.
- RPV katı olduğu için istenen sistem basıncını katıdaki gaz basıncı gibi yorumlayan yol engellendi. Bu hedef atıldı ve uygun soğutucu kontrol hacminin seçilmesi gerektiği bildirildi. Yanlış fizik seçimini önleme başarılı, isteği tamamlama eksik.
- Açıklamada bulunmayan nötron akısı ve 23 yöntem ayarı kabul edilmedi.

Eksikler:

- Başlangıç bozunma ısısı, bütün **16 gövdeye** uygulanan **sabit** bir dış ısı yükü oldu. Sayının doğru olması, bu fiziksel temsilin doğru olduğu anlamına gelmiyor. Taslak hem kapsam hem zaman bağımlılığı uyarısı verdi.
- 30 saniyedeki ECCS başlangıcı ve akışın zamanla azalması kodlanmadı. Bu zamanın temsil edilmediği açıkça bildirildi.
- Core_Fuel tepe sıcaklığı yine genel kapsama genişledi. Yöntem yanıtları bazı sıcaklık sorularını `nothing - left at zero` ile cevapladı; son çözümlemede RPV ve Suppression_Pool için iki zorunlu soru kaldı. Bu cevapların varlığı sıcaklığın hesaplandığını göstermez.
- Model, iki yöntem sorusunda seçeneklerde bulunmayan `core/temperature_max` ve `pool/temperature_max` değerleri önerdi; bunlar atıldı.

**Karar:** Taslak önemli hataları görünür kılıyor ama senaryoyu tamamlamıyor. Özellikle “başlangıç değeri”, “bozunma”, “hedef gövde” ve “olay zamanı” ayrı yapısal alanlar olmadan doğru sayı yanlış probleme uygulanabiliyor.

### 4.3. Kırk yıllık yaşlanma / lisanslama

**İstek:** Kırk yıl boyunca `1e14 n/cm2/s` hızlı nötron akısı altında RPV gevrekleşmesi ve geçiş sıcaklığı kayması, duvar incelmesi, Core_Shroud yorulma kullanımı ve kullanılmış yakıt aktivitesi; başlangıç veya hızlı reaktör kinetiği simüle edilmemeli.

**Çıktı:** 4 hedef, 9 fizik alanı, 3 açık soru; engelleyici soru sayısı **0**. Geometri değişmedi.

Başarılı davranışlar:

- `dbtt_shift` → RPV, `wall_loss` → RPV, `fatigue_usage` → Core_Shroud, `activity` → Spent_Fuel_Pool eşlemeleri oluştu.
- Kırk yıl doğru okundu. Modelin `1e11` verdiği akı `1e14` olarak düzeltildi; açıklamada olmayan doz hızı atıldı.
- Duvar incelmesi için korozyon yöntemi seçildi; kaynakta bulunmayan 34 yöntem ayarı kabul edilmedi.

Eksikler:

- Akı yine bütün 16 gövdeye uygulandı; hangi bölgelerin aynı akıya maruz kaldığı belirlenmedi. Taslak bunu uyardı.
- Yedi yöntem katalog varsayılanları kullanıyordu. Başlangıç envanteri, korozyon ve yorulma parametreleri gibi sistem tanımlayıcıları doğrulanmış değildi.
- Kullanıcı kırk yıldaki etkileri sormasına rağmen çalışma türü “ne zaman başarısız olur” anlamındaki `lifetime` seçildi. Bu yorum, sabit süreli değerlendirmeyi ömür/eşik arama problemine çevirebilir; kullanıcı kararı gerektirir.
- İstekte belirtilmeyen **50 K DBTT sınırı** ve **0,001 m duvar incelmesi sınırı** hedeflere eklendi. Bunlar modelin rastgele yazdığı sayılar değil, seçilen katalog kriterlerinin eşikleridir. Yine de bu projeye uygun ve kullanıcı tarafından kabul edilmiş oldukları doğrulanmadı. Yorulma ve aktivite için limit bulunmadığı ayrıca uyarıldı.

**Karar:** Üç senaryo arasında hedef/gövde eşlemesi bakımından en iyi çıktı bu oldu. Buna rağmen “0 engelleyici soru”, bütün fiziksel girdilerin ve kabul ölçütlerinin doğrulandığı anlamına gelmiyor. Uyarılar, varsayılanlar ve problem türü ayrıca değerlendirilmelidir.

### 4.4. Senaryoların karşılaştırması

| Senaryo | Son hedef sayısı | Fizik alanı | Açık / engelleyici soru | Geometri | Tamamlanması gereken ana konu |
|---|---:|---:|---:|---|---|
| Scram | 4 | 6 | 17 / 4 | Korundu | 1,2 s olay profili, tepe sıcaklık kapsamı, trip ayarları |
| Station blackout | 4 | 4 | 8 / 2 | Korundu | 30 s ECCS, akış profili, bozunma ısısının kapsamı/zamanı, basınç hedefi |
| Kırk yıllık yaşlanma | 4 | 9 | 3 / 0 | Korundu | Çalışma türü, kriter eşikleri, ışınlanan bölgeler, yöntem varsayılanları |

Gerçek model üç akışı da hata vermeden tamamladı. Bu başarı iletişim ve taslak akışına aittir; yukarıdaki eksikler nedeniyle “üç senaryo da doğru ve tamamlandı” biçiminde yorumlanmamalıdır.

## 5. Doğrulanan kusurların kök nedenleri

### F1 — Birim önekleri yanlış yorumlanıyor (P1)

`stated_load_value('heat_load', '5 mW', '5 mW')` sonucu **5000000 W** oldu; beklenen **0,005 W**. Hata katsayısı **1 milyar**. `5 MW` de aynı sonuca dönüyor.

`LOAD_UNITS` içindeki güç birimleri küçük harfli ve eşleştirme `re.IGNORECASE` kullanıyor. Mili ve mega gibi harf duyarlılığı gerektiren SI önekleri ayrışmıyor. Aynı yaklaşım parametre birimlerinde de mevcut; diğer bütün birim çiftleri bu raporda çalıştırılmış sayılmamalıdır.

**Düzeltme:** Boyutu ve SI önekini ayrı ayrıştırmak; sembollerde büyük/küçük harfi korumak; bilinmeyen birimi tahminle dönüştürmemek. Kabul testi: `5 mW=0.005 W`, `5 MW=5000000 W`; `mA/MA`, `meV/MeV` için açık destek veya açık ret.

Kaynak: `g4autofill.py:90`, `:264`, `:299`.

### F2 — Kaynak alıntısı işaret ve ondalık farklarını ayıramıyor (P1)

Deneyde kullanıcı metni `1.5 bar`, model alıntısı `15 bar` olduğunda **1500000 Pa** kabul edildi. Kullanıcı metni `-5 bar`, alıntı `5 bar` olduğunda **500000 Pa** kabul edildi. İkinci deney negatif basıncın fiziksel uygunluğunu değil, alıntının gerçekten kaynakta bulunup bulunmadığını sınar.

`_squash()` yalnızca ASCII harf/rakamları tutarak noktayı ve eksi işaretini siliyor. Böylece farklı sayılar aynı alıntı gibi görülüyor. Kaynak doğrulamasının amacıyla ters düşen bir davranış oluşuyor.

**Düzeltme:** Kaynak metin aralıklarını saklamak; yalnızca güvenli boşluk normalleştirmesi yapmak; sayı, işaret, ondalık ve birimleri ayrı doğrulamak. Uyuşmazlık varsa alıntıyı reddetmek, yeni sayıyı doğru kabul etmemek.

Kaynak: `g4autofill.py:221`, `:264`.

### F3 — Uygulama hatası kısmi değişiklik bırakıyor (P1)

Gerçek reaktör geometrisiyle oluşturulmuş çalışma üzerinde `Study.resolve` kontrollü olarak hata verecek biçimde değiştirildi. `apply()` hata verdiğinde başlık çoktan değişmişti. Arayüzün bu durumda gösterdiği `Nothing was changed` mesajı kaynak koduna göre doğru değil.

**Düzeltme:** Mevcut çalışmanın kopyasını oluşturmak, tüm değişiklikleri ve çözümlemeyi kopyada tamamlamak, sonra tek aktarım yapmak. Hata halinde gerçek nesne ve ona bağlı önbellekler korunmalı. Kabul testi başlıkla sınırlanmamalı; tam serileştirilmiş çalışma önce/sonra karşılaştırılmalı.

Kaynak: `g4autofill.py:2008`, `g4llmui.py:404`, `g4interview.py:1769`.

### F4 — Boş taslak alanları eski çalışmayı temizlemiyor (P1)

Yeni taslakta yük olmamasına rağmen önceki 123 W yük kaldı. Bu davranış tek başına her kullanımda hata değildir; birleştirme amaçlanıyorsa kabul edilebilir. Sorun, birleştirme/değiştirme sözleşmesinin kullanıcıya açık olmaması ve ön denetimin boş bir çalışma üzerinde yapılmasıdır. Çözümleyici ayrıca sabitlenmiş eski yöntemleri korur; bunun tüm birleşimlerini deneysel olarak taramadım.

**Düzeltme:** Alan başına `koru / değiştir / temizle` anlamını tanımlamak. Önizleme, uygulanacağı mevcut çalışmanın kopyasından üretilmeli; korunacak eski yükler ve yöntemler de görünmeli.

Kaynak: `g4autofill.py:1788`, `:2008`; `g4study.py:531`.

### F5 — Yapısal çıktı doğrulaması eksik (P1)

Sunucuya şema verilmesi yerel doğrulama yerine geçmiyor. `chat_json()` şemaya aykırı JSON'u döndürüyor; `_ask()` yalnızca üst düzey sözlük kontrolü yapıyor. Yanlış iç tür planlayıcıda `KeyError` oluşturdu. Ayrıca `_number('1e999')` sonlu olmayan bir sayı döndürdü; metin yolunda `isfinite` kontrolü eksik.

**Düzeltme:** Her aşamanın çıktısında yerel şema ve anlamsal kontrol. Hata mesajı `goals: liste bekleniyordu` gibi alanı göstermeli. Eksik alan, fazladan alan, yanlış enum, taşan sayı ve yanlış kapsama ayrı testler yazılmalı. Geçersiz çıktının modelle düzeltilmesi sınırlı tekrar bütçesiyle yapılmalı.

Kaynak: `g4llm.py:323`, `g4autofill.py:152`, `:1014`, `:1985`.

### F6 — Hedef onarımı kapsamı genişletiyor (P1)

Kontrollü `Atlantis` deneyinde hedef `where=[]` oldu; bir düzeltme kaydı üretildi, `_read_goals()` aşamasında uyarı listesi boş kaldı. Son denetim bazı büyük model durumlarında ek uyarı üretebilir. Gerçek scram deneyinde de Core_Fuel hedefi genişleyerek ilave zorunlu sorular doğurdu.

**Düzeltme:** Tanınmayan veya uygulanamayan gövdeyi çözümlenmemiş hedef olarak korumak. Alternatif büyüklük/gövde önerilebilir; otomatik olarak kullanıcı isteğinin yerine geçirilmemeli. Basit yazım düzeltmeleri ile fiziksel anlam değişiklikleri ayrı sınıflandırılmalı.

Kaynak: `g4autofill.py:1014`.

### F7 — Türkçe süre doğrulaması doğru model çıktısını bozabiliyor (P1, Türkçe kullanım için)

Kontrollü aşama testinde modelin 20 yıla karşılık gelen doğru saniye değerini döndürmesi sağlandı. İngilizce `20 years` aynen korundu; Türkçe `20 yıl` doğrulanamadığı için **3600 saniyeye** çevrildi ve uyarı eklendi. Bu sonuç gerçek modelin Türkçe kapasitesini ölçmez; model doğru olsa bile sonraki katmanın Türkçe metni işleyemediğini gösterir.

**Düzeltme:** Türkçe süre ve sayı desteği; yerel ondalık biçimleri; desteklenmeyen metinde uydurma süre yerine çözümlenmemiş alan. Karşılaştırmalı Türkçe/İngilizce senaryo seti aynı normalleştirilmiş sonucu üretmeli.

Kaynak: `g4autofill.py:190`, `:1333`.

### F8 — Keşif ve iptal kullanıcıyı bekletiyor (P2)

Gerçek keşif **7,531 saniye** sürdü. Kodda `_discover`, `_refresh_models` ve `_test` Tkinter olay iş parçacığından doğrudan ağ çağrısı yapıyor. Dolayısıyla bloke etme nedeni kodla destekleniyor; pencere üzerinde donma süresi ayrıca ölçülemedi.

Gecikmeli HTTP deneyinde iptal işareti aktif soketi sonlandırmadı. Gerçek ayarlarda zaman aşımı 600 saniye olduğundan yavaş isteklerde bekleme önemli olabilir; 600 saniyelik bekleme bu deneyde ölçülmedi. Ayrıca `_with_fallback()` ara denemeler arasında iptal kontrolü yapmıyor.

**Düzeltme:** Keşif ve bağlantı testini arka plana almak; işlem başına ayar kopyası ve kimlik kullanmak; toplam istek süresi bütçesi, denemeler arası iptal ve arayüzün eski sonuçları reddetmesi. Sunucu tarafı üretimin durması ayrıca destek gerektirebilir; kullanıcı arayüzünün durmasıyla aynı garanti olarak sunulmamalı.

Kaynak: `g4llmui.py:218`, `:240`, `:295`, `:397`; `g4llm.py:220`, `:297`.

### F9 — Hatalar yanlış sınıflandırılıyor, bazı aşamalar sessiz atlanıyor (P2)

Kontrollü deneyde 401, 404 ve 429 da 400 gibi üç denemeye yol açtı. `_with_fallback()` hata metninde `the server answered 4` arıyor. Oysa kimlik doğrulama ve adres hataları biçimi azaltarak düzelmez. Parametre aşamasındaki geniş `except Exception: return` de kullanıcıya o aşamanın başarısızlığını bildirmiyor; bu ikinci konu statik bulgudur.

**Düzeltme:** Durum kodu ve hata nedenini yapılandırılmış biçimde taşımak; yalnızca açık biçim desteği reddinde alternatif istemek. Aşamaları `tamamlandı / eksik / başarısız / iptal` durumlarıyla raporlamak.

Kaynak: `g4llm.py:297`, `g4autofill.py:1675`.

### F10 — Zamanlı olaylar eksik özellik olarak kalıyor (P1, geçici rejim senaryoları için)

Scram deneyinde 1,2 saniyelik olay taslağa kodlanmadı; sistem bunu doğru biçimde bildirdi. Doğal dilde olay tanımayı yalnızca uyarıyla karşılamak, senaryonun kurulmuş olduğu anlamına gelmiyor. Bu bir bağlantı hatası değil, veri modeli ve planlayıcı kapsamı eksikliğidir.

**Düzeltme:** Olay türü, hedef, başlangıç, süre, profil ve kaynak alıntısını taşıyan ayrı olay şeması; desteklenen profil/yönteme deterministik eşleme; desteklenmeyen olayların uygulanacak taslakta açık eksiklik olarak kalması. Kullanıcıdan olayın gerçekten girildiğine dair alan bazlı karar alınmalı.

Kaynak: `g4autofill.py:1867` ve gerçek scram çıktısı.

### F11 — Katalogdaki geçerli kriter, kullanıcı tarafından istenmiş kriter sayılabiliyor (P1)

Yaşlanma deneyinde 50 K ve 1 mm eşikleri kaynak istekte olmadığı halde hedeflere eklendi. Kod, kriterin katalogda bulunmasını ve hedef büyüklüğüyle ilişkisini denetliyor; eşik için ayrı bir kaynak veya kullanıcı kararı aramıyor. Üstelik çalışma türü `lifetime` seçildiğinde limit seçme beklentisi güçleniyor.

**Düzeltme:** İstenen analiz türü, önerilen kabul kriteri ve onaylanmış kriter ayrı alanlar olmalı. Katalog eşiği otomatik önerilebilir fakat kaynağı “katalog varsayılanı” olarak gösterilmeli; kullanıcının açık talebi veya kararı olmadan doğrulanmış kriter statüsüne geçmemeli. Sabit zaman ufku olan açıklamalarda `transient`/`lifetime` ayrımı açıkça denetlenmeli.

**Kabul testi:** Eşik içermeyen kırk yıllık açıklama, 50 K veya 1 mm'yi kendiliğinden kabul edilmiş limit yapmamalı. Kullanıcı aynı eşikleri açıkça belirttiğinde doğru hedeflere aktarılmalı. Bu öneri bir mevzuat değerlendirmesi değil, yazılımın kullanıcı niyetini ve veri kaynağını korumasına ilişkindir.

Kaynak: `g4autofill.py:1131` civarındaki kriter eşlemesi, `:958` civarındaki istem kuralları; `g4catalog.py:2559`, `:2587`; gerçek yaşlanma çıktısı.

## 6. Uygulama yol haritası

Süreler tek geliştirici için ilk planlama tahminidir; ölçülmüş geliştirme süresi veya teslim taahhüdü değildir. Düzeltmeler bu rapor kapsamında yapılmadı.

| Aşama | İş paketi | Tahmini efor | Çıkış ölçütü |
|---|---|---|---|
| 1 | F1/F2/F5: birim, kaynak ve şema doğrulaması | 3–5 iş günü | Sayısal deneylerin tamamı doğru değeri üretir veya açıkça reddeder; geçersiz şema planlayıcıya geçmez |
| 2 | F3/F4: atomik uygulama ve mevcut durumdan önizleme | 2–4 iş günü | Enjekte edilen tüm uygulama hatalarında çalışma aynı kalır; önizleme ile kaydedilecek durum eşleşir |
| 3 | F6/F7/F11: kapsam, kriter kararları ve Türkçe doğrulama | 3–5 iş günü | Bilinmeyen hedef genişlemez; öneri kriterler onaylanmış sayılmaz; eşdeğer Türkçe/İngilizce süreler aynı sonucu verir |
| 4 | F8/F9: arka plan ağ işlemleri, iptal ve hata sınıflandırması | 2–4 iş günü | Keşifte arayüz yanıt verir; iptalden sonra yeni deneme başlamaz; 401/404 gereksiz tekrar edilmez |
| 5 | F10: zamanlı olay modeli ve profil aktarımı | 5–10 iş günü | 1,2 s scram ve 30 s ECCS için desteklenen olay doğru hedef/zamanda temsil edilir; desteklenmeyen durum açık eksikliktir |
| 6 | Gerçek model değerlendirmesi ve sürüm kabulü | 2–3 iş günü + model çalışma süresi | Aşağıdaki kabul matrisi ve tekrarlı model sonuçları raporlanır |

Öncelik bağımlılığı: Önce doğrulama ve atomik uygulama; ardından daha geniş otomasyon. Zamanlı olay desteği eklenmeden geçici rejim örneklerini “tamamlanmış çalışma” olarak sunmak uygun değildir.

### Kabul matrisi

1. Mevcut 95 kontrol korunmalı; bu rapordaki kusur deneyleri kalıcı regresyonlara dönüşmeli.
2. Hem Ollama hem OpenAI uyumlu protokol için başarılı çıktı, boş çıktı, yanlış şema, bozuk JSON, 401/404/429, zaman aşımı ve iptal sınanmalı.
3. Yeni ve önceden doldurulmuş çalışma ayrı ayrı sınanmalı; boş yükler, sabitlenmiş yöntemler, önceki cevaplar ve uygulama hataları kapsanmalı.
4. Türkçe/İngilizce eşdeğer metinler; negatif değer, ondalık nokta/virgül, bilimsel gösterim ve SI önekleri sınanmalı.
5. Gerçek modelde her senaryo en az üç kez tekrarlanmalı. Hedef doğruluğu, gövde doğruluğu, sayısal aktarım, olay kapsama oranı, engelleyici soru sayısı ve süre ayrı ölçülmeli. Tek bir genel “başarı” etiketi kullanılmamalı.
6. Modelin önerisi, uygulamanın düzeltmesi ve son karar ayrı kaydedilmeli. Böylece yanlış sonucun modelden mi, normalleştirmeden mi, çözümleyiciden mi kaynaklandığı anlaşılabilir.
7. GUI çalışma ortamı düzeltildikten sonra gerçek pencere üzerinde keşif, test, durdurma, kapatma, tekrar başlatma ve uygulama hatası akışları tamamlanmalı.

## 7. Tekrar üretim

Mevcut regresyon:

```powershell
.\.venv-engines\Scripts\python.exe -B -c "import runpy,sys; sys.path.insert(0,'.'); runpy.run_path('tests/test_autofill.py',run_name='__main__')"
```

Gerçek model senaryoları (yerel modelin çalışıyor olması gerekir):

```powershell
.\.venv-engines\Scripts\python.exe -B -u tests/manual_complex_autofill.py scram station_blackout lifetime
```

Sayısal kusurları yeniden üretmek için proje kökünde Python ile:

```python
import math
import g4autofill as a

print(a.stated_load_value('heat_load', '5 mW', '5 mW'))
# Gözlenen: 5000000.0; beklenen: 0.005
print(a.stated_load_value('ambient_pressure', '15 bar', '1.5 bar'))
# Gözlenen: 1500000.0; beklenen: hatalı alıntının reddi
print(a.stated_load_value('ambient_pressure', '5 bar', '-5 bar'))
# Gözlenen: 500000.0; beklenen: hatalı alıntının reddi
print(math.isfinite(a._number('1e999')))
# Gözlenen: False; beklenen: değerin sayı olarak kabul edilmemesi
print(a.duration_in_request('20 y\u0131l', '20 y\u0131l'))
# Gözlenen: None
```

Kaynak satır numaraları inceleme anındaki çalışma ağacına aittir; sonraki değişikliklerde kayabilir.
