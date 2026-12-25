# Geo Console — Kullanım ve teknik notlar

Geo Console, QGIS araçlarını, komutlarını ve katmanlarını tek bir klavye odaklı arama paletinde birleştiren bağımsız bir QGIS eklentisidir. Sürüm **0.3.0**.

[Tanıtım ve proje ana sayfası](../README.md)

## Kullanım

- **Ctrl+Space:** arama penceresini aç / kapat. Araç çubuğundaki yeşil simge de aynı işi yapar. Kısayol başka bir komuta ayrılmışsa eklenti uygun alternatif seçer; atanmış kısayol pencerenin sağ üstünde görünür.
- Bir araç, komut veya katman adı yaz. Örneğin `buffer`, `tampon`, `kırp`, `projeksiyon`, `katman özellikleri`.
- **↑ / ↓:** sonucu seç. **Enter:** aç. **Esc:** kapat.
- **Tab / Shift+Tab:** filtre değiştir. **Ctrl+D** veya yıldız: favoriye ekle / çıkar.
- `#` yalnız araçlar, `>` yalnız komutlar, `@` yalnız katmanlar, `*` yalnız favoriler içinde arar.

## Türkçe ve İngilizce arama

`buffer` / `tampon`, `clip` / `kırp`, `attribute table` / `öznitelik tablosu` gibi adlarla arayabilirsin. QGIS'in Türkçe çeviri kataloğundaki araç ve komut adları iki dilde eşleştirilir; QGIS'in arayüz dilini değiştirmek gerekmez. Yaygın işlemler için ek arama karşılıkları da bulunur. Üçüncü taraf sağlayıcıların çevrilmemiş adlarında kapsam, mevcut çeviri ve ek karşılıklara bağlıdır.

## Görünen yazıyı değiştir

Başlığın altındaki **QGIS için hızlı erişim** yazısını değiştirmek için sağ üstteki **⚙** düğmesine bas. İstediğin isim veya notu yazıp **Kaydet**'i seç. Yazı mevcut QGIS profilinde saklanır; pencereyi veya QGIS'i kapatıp açınca aynı kalır. En fazla 80 karakter. **Varsayılanı getir** düğmesi veya boş metni kaydetmek varsayılan yazıyı geri getirir. **Vazgeç** mevcut yazıyı değiştirmez.

Araçlar QGIS'in kendi Processing penceresinde açılır. Uyumluysa aktif katman birincil girişe otomatik atanır; parametreleri kontrol ettikten sonra **Çalıştır**'a basarsın. Diğer girişleri (örneğin kırpma katmanı) sen seçersin. **Yalnız seçili objeler** kutusu destekleyen araçlarda açılabilir. Bu seçenek açıkken seçim kaybolursa veya araç seçimi desteklemiyorsa işlem uyarıyla durur; tüm katman sessizce işlenmez.

Favoriler ve son açılanlar mevcut QGIS profilinde saklanır. Aramayı yeniden açınca araç kataloğu, menüler ve katmanlar yeniden okunur. Katman ve seçim değişiklikleri açık pencereye de yansır. Aktif Processing sağlayıcılarının araçları ve modelleri bulunabilir. Devre dışı QGIS komutları gri görünür.

Pencereyi üst başlığından sürükleyebilir, sağ alt köşesinden boyutlandırabilirsin. Uzun adlar görünümde kısaltılır; üzerine gelince tam metin görünür. Çok uzun arama metinleri (512 karakter veya 32 farklı kelime üzeri) eşleştirilmez.

## Stil ve harita görüntüsü

`stil` yazarak `.qml` stil dosyası yükleyebilir veya aktif katmanın stilini kaydedebilirsin. Yüklenen stil aktif katmanın görünümünü değiştirir; geometriye müdahale etmez.

`görüntü` / `snapshot` araması PNG veya JPEG dışa aktarma ve panoya kopyalama seçeneklerini getirir. Haritanın o anki ekran görünümü kaydedilir; coğrafi referans dosyası üretilmez. Coğrafi referans veya belirli çıktı ölçeği gerekiyorsa QGIS'in kendi harita dışa aktarma araçlarını kullan.

Görüntü ve stil dosyaları geçici dosya üzerinden yazılır; kaydetme hatası mevcut hedef dosyanın üzerine yarım içerik bırakmaz. Dosya seçim penceresini iptal etmek son açılanlar geçmişine eklenmez.

## Kısayolu değiştir

QGIS **Ayarlar → Kısayolları yapılandır** bölümünde **Geo Console** ara ve istediğin kısayolu ata. Varsayılan `Ctrl+Space`. QGIS'in standart `Ctrl+K` araması da kullanılmaya devam eder.

## Kurulum / kaldırma

Kaynak depodan kurulum için `geo_console` klasörünü, ZIP arşivinin kökünde bu klasör olacak şekilde sıkıştır. ZIP'i açmadan QGIS **Eklentiler → Eklentileri Yönet ve Yükle → ZIP'ten yükle** bölümünden seç; ardından Geo Console'u etkinleştir. Daha önce hazırlanmış kurulum paketin varsa doğrudan onu seçebilirsin.

Kurulum ZIP'ini flaş bellekle başka bilgisayara taşıyabilir ve aynı menüden kurabilirsin. QGIS 4.x kurulu olmalı. Eklenti QGIS içinde çalışır; QGIS açıldıktan sonra **Ctrl+Space** veya araç çubuğu simgesiyle erişilir. İnternet, ek Python paketi veya senin kullanıcı klasörüne erişim gerektirmez.

Dağıtılan paket kişisel proje ve profil ayarlarını içermez. Her alıcı, görünen yazıyı kendi QGIS profilinde değiştirebilir; favoriler ve kişiselleştirme o bilgisayarın profilinde tutulur.

Yerel entegrasyon mevcut QGIS kullanıcı profilinin `python/plugins/geo_console` klasörüne yapılır. Sonraki açılışlarda yüklenmesi için `PythonPlugins/geo_console` ayarı etkinleştirilir. Kapatmak veya kaldırmak için QGIS eklenti yöneticisindeki Geo Console girişini kullan.

## Sürüm

Hedef **QGIS 4.x / Qt 6**. Doğrulanan ortam **Windows, QGIS 4.2.1, Qt 6.11, Python 3.12**. QGIS 3.x bu paketin destek aralığı dışındadır; farklı sürüm veya işletim sisteminde ayrıca doğrulama gerekir. Ayrı Python veya ek paket kurulumu gerektirmez; QGIS'in kendi Python ortamını kullanır.

Sürüm numarasını QGIS **Yardım → Hakkında** bölümünde görebilirsin. Öğretmeninin sürümü bilinmiyorsa kurmadan önce burada kontrol et.

Bu sürüm hızlı arama, favoriler, stil dosyaları ve görüntü aktarmayı kapsar.

## Tasarım geçmişi

Kısayolla açılan arama paleti fikrinin ilk tasarım ilhamı Video Copilot'un FX Console aracıdır. Geo Console, QGIS'e özgü işlevleri ve entegrasyonu olan bağımsız bir eklentidir; Video Copilot ile bağlantısı yoktur.
