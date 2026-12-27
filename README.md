<div align="center">

# Geo Console 4.5.0

**QGIS'te daha az tıklama, daha hızlı iş akışı.**

Türkçe ve İngilizce arama · Kişiselleştirilebilir temalar · Tam ve kompakt görünüm

**Final sürüm** · QGIS 4.x · MIT

[Kurulum ZIP'ini indir](https://github.com/ogulcvn/geo-console/raw/refs/heads/main/Geo-Console-4.5.0.zip) · [Kurulum](#kurulum) · [Sürüm geçmişi](#sürüm-geçmişi)

<img src="geo-console-demo.gif" alt="Geo Console: iki dilli arama, dört tema, tam ve kompakt görünüm, favoriler, QML ve harita görüntüsü" width="100%">

<p align="center">
  <a href="geo-console-modern.png"><img src="geo-console-modern.png" alt="Modern tema - orijinal Geo Console ekran görüntüsü" width="32%"></a>
  <a href="geo-console-toprak.png"><img src="geo-console-toprak.png" alt="Toprak tema - orijinal Geo Console ekran görüntüsü" width="32%"></a>
  <a href="geo-console-neon.png"><img src="geo-console-neon.png" alt="Neon tema - orijinal Geo Console ekran görüntüsü" width="32%"></a>
</p>

</div>

## Geo Console nedir?

QGIS araçlarını, komutlarını ve proje katmanlarını tek arama penceresinde buluşturan, klavye odaklı bir CBS eklentisidir. Menüleri tek tek dolaşmak yerine **Ctrl + Space** ile aradığını bul, seç ve çalıştır.

- **İki dilli arama:** `tampon` veya `buffer` gibi Türkçe ve İngilizce sorgular.
- **Dört tema:** Modern, Toprak, Neon ve kişiselleştirilebilir Özel.
- **İki çalışma modu:** detaylı tam pencere ve beş sütunlu kompakt görünüm. Pencere konumları ayrı ayrı saklanır.
- **Favoriler ve filtreler:** araç, komut, katman ve favorilere hızlı erişim.
- **QML stilleri ve harita görüntüsü:** stilleri kaydet/yükle; harita görüntüsünü PNG veya JPEG olarak dışa aktar ya da panoya kopyala.

## Kurulum

1. [**Geo-Console-4.5.0.zip**](https://github.com/ogulcvn/geo-console/raw/refs/heads/main/Geo-Console-4.5.0.zip) dosyasını indir.
2. QGIS 4.x'i aç. **Eklentiler → Eklentileri Yönet ve Yükle → ZIP'ten yükle** bölümüne git.
3. ZIP dosyasını çıkarmadan seç ve eklentiyi yükle. Geo Console'un etkin olduğundan emin ol.
4. **Ctrl + Space** (veya eklenti simgesi) ile aç. Kısayol çakışıyorsa atanan alternatif, pencerenin sağ üstünde görünür.

<img src="geo-console-install.gif" alt="Dört adımda Geo Console kurulumu – şematik anlatım" width="100%">

## Sürüm geçmişi

| Sürüm | Neler geldi? |
| --- | --- |
| 0.1.0 | İlk arama paleti; araç, komut, katman ve favori araması, QML ve harita görüntüsü. |
| 0.2.0 | İyileştirilen arayüz, simgeler, yazım hatası toleransı, arama ve dışa aktarma güvenilirliği. |
| 0.3.0 | Türkçe/İngilizce eşleştirme, değiştirilebilir alt başlık ve ZIP dağıtımı. |
| 0.4.0 | Baştan geliştirilen tema sistemi, hazır temalar, katman bilgi paneli ve uyarlanabilir pencere. |
| 4.3.0 | Modern, Toprak ve Neon; bağımsız Özel tema; tam/kompakt mod ve kalıcı tercihler. |
| 4.3.1 | Beş sütunlu kompakt sonuç düzeni, kısa adlar ve klavye navigasyonu. |
| 4.3.2 | İnce kompakt pencere, konum kaydı, ekran sınırları ve özel tema önizlemesi. |
| 4.3.3 | Tam/kompakt konum ayrımı, hızlı yeniden açma, çoklu monitör sınırları ve kalıcı özel tema düzeltmeleri. |
| **4.5.0 Final** | Doğrulanan 4.3.3 tabanı son sürüm olarak paketlendi; güncel dokümantasyon ve tanıtım. |

[Ayrıntılı değişiklik günlüğü](geo_console/CHANGELOG.md) · [Kullanım ve teknik notlar](geo_console/README.md)

## Geliştirme süreci

12 Ekim – 27 Aralık 2026. İlk fikirden iki dilli aramaya, yeni temalardan kompakt moda ve son testlere. Aşağıdaki 10 saniyelik animasyon gerçek geliştirme sohbetindeki istemleri özetler ve uygulamanın gerçek ekran görüntülerini kullanır. Sonradan hazırlanmış bir süreç canlandırmasıdır; orijinal sohbet kaydı değildir.

<img src="geo-console-development.gif" alt="Geo Console'un dört aşamalı, gerçek geliştirme sohbetine dayalı süreç özeti" width="100%">

---

**Geliştirici:** [Oğulcan Özen](https://github.com/ogulcvn)

Bu proje Oğulcan Özen tarafından ChatGPT (yapay zekâ) desteğiyle geliştirilmiştir.

QGIS'e özgü bağımsız bir projedir. [MIT Lisansı](geo_console/LICENSE.txt).

