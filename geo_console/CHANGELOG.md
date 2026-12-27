# Geo Console değişiklikleri

## 4.5.0 — 27 Aralık 2026 · Final

- Doğrulanan 4.3.3 kaynak kodu, temalar ve kompakt pencere geliştirmeleriyle final dağıtımı olarak paketlendi.
- Sürüm bilgisi ve kurulum dokümantasyonu güncellendi; yeni işlev iddiası yoktur.

## 4.3.3 — Son paket doğrulaması

- Tam pencereden kompakt moda dönüşte kompakt pencerenin kendi konumu geri yüklenir; normal pencerenin taşınması bu kaydı değiştirmez.
- Hızlı kapatma, yeniden açma, negatif ekran koordinatları ve erişilemeyen ekran konumları doğrulandı.
- Özel tema için ayrı süreçte kalıcılık, siyah / beyaz renkler, hatalı ayarlar ve hazır temaların değişmemesi test edildi.

## 4.3.2

- Kompakt pencere konumu profil içinde kalıcı kaydedilir; ekran dışında kayıtlar görünür alana alınır.
- Yaklaşık165px kompakt şeritte menüsüz, beş sütunlu tek satır ikon:isim sonuçları.
- Özel kartı ilk durumda gri/yumuşatılmış beyaz parıltılı soru işaretidir; ayarlanınca kayıtlı paleti gösterir.

## 4.3.1

- Kompakt modda görünür beş sütunlu ikon / kısa ad sonuç ızgarası.
- Yazdıkça güncelleme, kaydırma, tıklama / klavye seçimi ve tam listeye dönüş doğrulandı.

## 4.3.0

- Kehribar → Toprak, Grafit → Modern; eski tercihler korunur.
- Tema fotoğrafları ve adlarıyla kart seçimi.
- Temel tema / vurgu rengi bağımsız saklanan Özel görünüm.
- Başlık düğmesinden kompakt şerit, tam pencereye dönüş ve kalıcı mod tercihi.
- Kompakt modda sonuç seçimi, seçili obje aktarımı ve Enter / Aracı aç desteği.

## 0.4.0 — 27 Aralık 2026

- Önceki arayüzün stil ve renkleri kaldırıldı; görsel sistem `themes.py` içinde sıfırdan tanımlandı.
- Ekran görüntülerinden türetilen Kehribar, Neon ve Grafit temaları. Varsayılan Grafit.
- Ayarlardan anında tema değişimi ve profil içinde kalıcı saklama.
- Tema ile birlikte değişen sonuç satırları, girişler, simgeler ve ayar / yardım pencereleri.
- Kehribar / Grafit için aktif katman ve seçili araç bilgisini gösteren sağ panel; dar ekranda kompakt görünüm.
- Arama, favoriler, kişisel yazı, seçim aktarımı ve araç çalıştırma davranışları korundu.

## 0.3.0 — 13 Ekim 2026

- QGIS'in yerel Türkçe çeviri kataloğu üzerinden Türkçe / İngilizce araç ve komut adı eşleştirmesi; arayüz dili değişmeden iki dilde arama.
- Başlığın altındaki yazıyı değiştirme, önizleme, varsayılana dönme ve profil içinde kalıcı saklama.
- Flaş bellekten paylaşım ve başka bilgisayara ZIP kurulumunu açıklayan güncel paket.

## 0.2.0 — 12 Ekim 2026

- Yeni arayüz: ayrı araç simgeleri, tür etiketleri, okunaklı başlıklar, sonuç sayısı, boş durumlar, görünür açma ve favori düğmeleri.
- Başlıktan sürükleme, ekran sınırlarına göre boyutlandırma, uzun adların kısaltılması.
- Türkçe / İngilizce arama ve yazım toleransı hızlandırıldı; uzun aramalarda takılma giderildi.
- Processing araçlarının menülerden ikinci kez listelenmesi giderildi; eski menü favorileri araç kimliklerine aktarılır.
- İptal edilen dosya işlemlerinin geçmişe eklenmesi ve başarısız kaydın başarılı görünmesi giderildi.
- Görüntü / stil kayıtları hataya karşı atomik yazılır; geçersiz stiller reddedilir, başarısız yüklemede önceki stil geri getirilir.
- Seçili obje desteği doğrulanır; desteklenmeyen veya kaybolmuş seçim sessizce tüm katmana dönüştürülmez.
- Silinmiş / gizlenmiş / devre dışı komutlar için anlaşılır uyarılar ve çalıştırma kontrolü.
- Klavye seçimleri, bekleyen aramalar, kısayol çakışmaları, yinelenen komut adları ve bozuk ayarlar için ek kontroller.

## 0.1.0

İlk sürüm: kısayol penceresi, araç / komut / katman araması, favoriler, .qml stilleri ve görüntü kaydı.
