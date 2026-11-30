# Kripto Portföy Risk Analizi

Kripto portföyünün dağılımını, kaldıraçlı pozisyonların tasfiye mesafesini ve stop-loss'a göre pozisyon boyutunu hesaplayan Flask uygulaması. Fiyat ve günlük mum verisi Bybit'in herkese açık API'sinden gelir.

> **English:** A Flask app that analyses crypto portfolio concentration, approximate liquidation distance and stop-loss based position size, using Bybit public market data. Includes sign-up with e-mail code, read-only Bybit account sync (API v5) and a Stripe subscription flow. Educational project, not investment advice.

> ⚠️ Eğitim amaçlıdır, **yatırım tavsiyesi değildir**. Skor ağırlıkları ve tasfiye fiyatı basitleştirilmiş varsayımlardır; borsanın kendi değerleri esastır.

![Portföy analizi ekranı](docs/portfoy.png)

## Neden?

Kaldıraç kullanırken en kolay karıştırılan iki şey "ne kadar para yatırdım" ile "ne kadar kaybedebilirim"dir. Uygulama ikisini ayrı gösterir: pozisyon, **stop'ta kaybedilecek para** üzerinden hesaplanır; kaldıraç yalnızca gereken teminatı değiştirir.

## Ne yapar?

| Bölüm | Hesap |
|---|---|
| Portföy analizi | Değer dağılımı, Herfindahl (HHI) tabanlı çeşitlilik, yoğunlaşma, son 30 günün yıllıklandırılmış volatilitesi, 0–100 risk skoru |
| Kaldıraç analizi | Kâr/zarar, teminat kullanımı, yaklaşık tasfiye fiyatı ve mesafesi |
| Pozisyon boyutu | `pozisyon = riske edilen para / stop mesafesi`, tek pozisyonda bakiyenin en çok %15'i |
| Risk/ödül | Giriş, stop ve hedef fiyattan oran |
| Bybit bağlantısı | Salt-okunur anahtarla bakiye ve açık pozisyonları çeker (API v5, HMAC-SHA256). İmza testle doğrulandı, gerçek hesapla denenmedi |
| Üyelik | E-posta kodu, günlük analiz hakkı, Stripe aboneliği (kurulum ister; gerçek ödemeyle denenmedi) |

**Veri yoksa uydurulmaz:** fiyatı bulunamayan coin toplama katılmaz ve ekranda adı yazılır; volatilite alınamazsa skor kalan bileşenlerle hesaplanır ve bu belirtilir.

### Bilinen sınırlar

- Tasfiye fiyatı, teminatın %90'ı kaybedilince tasfiye varsayar; borsanın kademeli teminat kuralları hesaba katılmaz.
- Portföy volatilitesi ağırlıklı ortalamadır, coinler arası korelasyonu ölçmez (üst sınırdır).
- "Korelasyon riski" fiyat verisinden değil, coin kategorisinden gelen kaba bir kuraldır.
- Skor ağırlıkları proje kararıdır; geçmiş veriyle doğrulanmamıştır.
- Şifreyle girişte deneme sınırı henüz yoktur.

## Kurulum

Python 3.10 ile (Windows PowerShell):

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python app.py
```

Tarayıcı: <http://localhost:5000>. Veritabanı ayarlanmazsa yerel SQLite kullanılır. Hesap oluşturmak için `.env` içindeki e-posta ayarları gerekir.

## Test

```powershell
pip install pytest
python -m pytest
```

Testler ağa çıkmaz. Hesap formülleri, giriş/doğrulama güvenliği, webhook imzası, Bybit v5 imzası ve günlük hak sınırlarını kapsar.

## Güvenlik notları

- Şifreler bcrypt ile özetlenir; doğrulama kodu 10 dakika geçerlidir, yanlış denemeler sınırlıdır ve kod günlüğe yazılmaz.
- Bybit anahtarları veritabanına yazılmaz; oturum çerezinde şifreli durur, çıkışta silinir. Yalnızca **Read** izni verin.
- Stripe bildirimi, `STRIPE_WEBHOOK_SECRET` tanımlı değilse kabul edilmez.
- Yayında `SECRET_KEY` mutlaka ayarlanmalıdır.

## Yapı

```text
app.py               Flask uygulaması ve API uçları
auth.py, payment.py  Üyelik ve Stripe
models.py            Veritabanı modelleri
validation.py        API girdilerinin denetimi
secret_box.py        Oturumdaki anahtarların şifrelenmesi
services/            Hesap motorları ve Bybit bağlantısı
templates/, static/  Arayüz (Bootstrap 5, Chart.js)
tests/               pytest testleri
```

**Teknolojiler:** Python, Flask, SQLAlchemy (SQLite/PostgreSQL), NumPy, Bootstrap, Chart.js, Stripe, Bybit API v5.
