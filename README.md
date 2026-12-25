<div align="center">

<img src="geo_console/icon.svg" width="72" alt="Geo Console logosu">

# Geo Console

### QGIS için klavye odaklı komut ve araç paleti

**Daha az menü, daha akıcı CBS iş akışı.**

`QGIS 4.x` · `Python / Qt 6` · `Türkçe + English` · `v0.3.0`

[Kurulum](#kurulum) · [Kullanım](#kullanım) · [Teknik dokümantasyon](geo_console/README.md)

<img src="geo-console-demo.gif" width="100%" alt="Geo Console ile tampon ve buffer araması, favoriler, katmanlar, QML stilleri ve görüntü işlemleri">

*QGIS 4.2.1 ortamında gerçek Geo Console arayüzü ve örnek proje katmanlarıyla hazırlanmış tanıtım.*

</div>

## Geo Console nedir?

Geo Console, coğrafi bilgi sistemlerinde sık kullanılan işlem araçlarını, QGIS komutlarını ve proje katmanlarını tek bir arama penceresinde bir araya getiren bir QGIS eklentisidir. Menü hiyerarşisinde zaman kaybetmeden, klavyeyle arama yaparak ilgili araca veya katmana ulaşmayı amaçlar.

QGIS'in mevcut işlem motorunu kullanır. Böylece araçları yeniden geliştirmek yerine, erişim biçimini sadeleştirir ve kullanıcıya kendi iş akışını kişiselleştirebileceği bir çalışma alanı sunar.

## Öne çıkan özellikler

| Özellik | Sağladığı kolaylık |
| :--- | :--- |
| **Hızlı erişim** | `Ctrl + Space` ile araç, komut ve katman aramasını aç. |
| **Çift dilde arama** | `buffer` ya da `tampon`, `clip` ya da `kırp` yaz; QGIS arayüz dilini değiştirme. |
| **Dinamik araç kataloğu** | Etkin Processing sağlayıcılarının araçlarını ve modellerini bul. |
| **Katman bağlamı** | Uyumlu işlem araçlarında aktif katmanı giriş olarak öner; desteklenen işlemlerde seçili objelerle çalış. |
| **Favoriler ve geçmiş** | Sık kullanılan işlemleri favorilere ekle; son açılanlara kolayca eriş. |
| **Stil yönetimi** | Aktif katmanın `.qml` stilini kaydet veya bir stil dosyası yükle. |
| **Harita görüntüsü** | Mevcut harita görünümünü PNG / JPEG olarak kaydet veya panoya kopyala. |
| **Kişiselleştirme** | Pencerenin alt başlığını, boyutunu ve klavye kısayolunu kendi çalışma biçimine uyarla. |

## Kullanım

1. Bir QGIS projesi aç ve **Ctrl + Space** tuşlarına bas.
2. Aradığın işlemi Türkçe veya İngilizce yaz. Örneğin `tampon`.
3. Sonucu ok tuşlarıyla seç, **Enter** ile aç.
4. Processing penceresinde parametreleri kontrol et ve işlemi çalıştır.

| Kısayol | İşlev |
| :--- | :--- |
| `Ctrl + Space` | Paleti aç / kapat |
| `↑ / ↓` · `Enter` | Sonuç seç / aç |
| `Tab / Shift + Tab` | Kategori değiştir |
| `Ctrl + D` | Favoriye ekle / çıkar |
| `Esc` | Paleti kapat |
| `#` · `>` · `@` · `*` | Araçlar · komutlar · katmanlar · favoriler |

*Varsayılan açma kısayolu başka bir QGIS komutuna ayrılmışsa Geo Console uygun alternatif bir kısayol seçer.*

## Kurulum

**Gereksinim:** QGIS **4.x** (Qt 6). Ayrı Python kurulumu veya ek Python paketi gerekmez.

1. Bu deponun **Code → Download ZIP** seçeneğiyle kaynak kodunu indir ve arşivi aç.
2. İçindeki `geo_console` klasörünü, arşivin kökünde bu klasör olacak şekilde yeni bir ZIP dosyasına sıkıştır.
3. QGIS'te **Eklentiler → Eklentileri Yönet ve Yükle → ZIP'ten yükle** menüsünden oluşturduğun ZIP dosyasını seç.
4. Eklentiyi etkinleştir, **Ctrl + Space** ile kullanmaya başla.

> Doğrulanan ortam: Windows, QGIS 4.2.1, Qt 6, Python 3.12. QGIS 3.x bu sürümün destek aralığı dışındadır. Diğer ortamlar ayrıca doğrulanmalıdır.

## Teknik yapı

Geo Console, **Python**, **PyQGIS** ve **Qt 6** ile geliştirilmiştir. Arama paleti QGIS'in kendi Processing araçlarını, menü eylemlerini ve proje katmanlarını dinamik olarak okur. Favoriler, geçmiş ve kişiselleştirme bilgileri kullanıcının yerel QGIS profilinde tutulur.

| Modül | Görev |
| :--- | :--- |
| `plugin.py` | QGIS entegrasyonu, araç çağrıları, katman ve dosya işlemleri |
| `palette.py` | Komut paleti, klavye etkileşimi, kullanıcı arayüzü |
| `search.py` | Arama, sıralama ve yazım toleransı |
| `bilingual.py` | Türkçe / İngilizce araç ve komut eşleştirmesi |

## Dokümantasyon

- [Ayrıntılı kullanım ve teknik notlar](geo_console/README.md)
- [Sürüm geçmişi](geo_console/CHANGELOG.md)
- [MIT Lisansı](geo_console/LICENSE.txt)

---

<div align="center">

**Geo Console** · Coğrafi bilgi sistemleri için pratik araç erişimi.

*Keyboard-first command palette for QGIS — search processing tools, commands and layers in Turkish or English.*

</div>

<div align="center">

**Geliştirici:** [Oğulcan Özen](https://github.com/ogulcvn)

Bu proje, Oğulcan Özen tarafından yapay zekâ (AI) desteğiyle geliştirilmiştir.

</div>
