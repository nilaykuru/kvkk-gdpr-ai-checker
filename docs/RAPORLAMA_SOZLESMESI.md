# Raporlama Modülü — API Sözleşmesi

> **Sahip:** Üye 5 (Raporlama)
> **Hedef okuyucu:** Üye 1 (Backend/Routing), Üye 2 (Uyumluluk Analizi), Üye 3 (AI Entegrasyonu)
> **Amaç:** `app/services/report_service.py` içindeki fonksiyonların imzalarını, beklenti ve dönüş değerlerini sözleşme olarak sabitler.

---

## 1. Modülün Konumu

```
app/
└── services/
    └── report_service.py   ← bu modül
reports/                    ← üretilen dosyalar buraya kaydedilir
```

---

## 2. Dışa Açık Fonksiyonlar

### `generate_json_report`

```python
def generate_json_report(scan: Scan, kvkk_items: list, gdpr_items: list) -> str:
```

Tarama sonucunu JSON formatında `reports/` klasörüne kaydeder.

**Döndürür:** Oluşturulan dosyanın tam yolunu `str` olarak.

---

### `generate_html_report`

```python
def generate_html_report(scan: Scan, kvkk_items: list, gdpr_items: list) -> str:
```

Tarama sonucunu bağımsız HTML raporu olarak `reports/` klasörüne kaydeder (harici CSS gerektirmez).

**Döndürür:** Oluşturulan dosyanın tam yolunu `str` olarak.

---

## 3. Parametre Şemaları

### `scan: Scan`

`app/models/scan.py` içindeki `Scan` sınıfı örneği. Aşağıdaki alanlar kullanılır:

| Alan | Tip | Açıklama |
|------|-----|----------|
| `scan.id` | `int \| None` | Veritabanı ID'si. `None` ise dosya adında `"tmp"` kullanılır. |
| `scan.url` | `str` | Taranan URL. |
| `scan.kvkk_score` | `float` | 0–100 arası KVKK uyum skoru. |
| `scan.gdpr_score` | `float` | 0–100 arası GDPR uyum skoru. |
| `scan.risk_level` | `str` | `"Düşük Risk"` / `"Orta Risk"` / `"Yüksek Risk"` |
| `scan.llm_suggestions` | `str \| None` | LLM'den gelen Türkçe öneriler. `None` olabilir. |
| `scan.created_at` | `str \| None` | Tarama zamanı. |

### `kvkk_items / gdpr_items: list[ScanItem]`

`app/models/scan_item.py` içindeki `ScanItem` örneklerinden oluşan liste. Kullanılan alanlar:

| Alan | Tip | Açıklama |
|------|-----|----------|
| `item.item_key` | `str` | Kontrol anahtarı (örn. `"has_privacy_policy"`). |
| `item.item_label` | `str` | Gösterilen metin (örn. `"Gizlilik Politikası"`). |
| `item.status` | `int` | `1` = geçti, `0` = eksik. |

---

## 4. JSON Rapor Yapısı

```json
{
  "rapor_tarihi": "2026-04-01 14:30:00",
  "url": "https://orneksite.com",
  "kvkk_skoru": 35.0,
  "gdpr_skoru": 20.0,
  "risk_seviyesi": "Yüksek Risk",
  "kvkk_kontrolleri": [
    {
      "kontrol": "Gizlilik Politikası",
      "anahtar": "has_privacy_policy",
      "durum": "Geçti"
    }
  ],
  "gdpr_kontrolleri": [
    {
      "kontrol": "Veri İşleme Bilgisi",
      "anahtar": "has_data_processing_info",
      "durum": "Eksik"
    }
  ],
  "ai_onerileri": "1. Gizlilik politikası ekleyin..."
}
```

| Alan | Tip | Notlar |
|------|-----|--------|
| `rapor_tarihi` | `string` | `"YYYY-MM-DD HH:MM:SS"` formatı |
| `url` | `string` | Ham URL, escape edilmez |
| `kvkk_skoru` | `number` | 0.0–100.0 |
| `gdpr_skoru` | `number` | 0.0–100.0 |
| `risk_seviyesi` | `string` | Üç olası değer (bkz. § 2) |
| `kvkk_kontrolleri` | `array` | Her eleman: `kontrol`, `anahtar`, `durum` |
| `gdpr_kontrolleri` | `array` | Aynı yapı |
| `durum` | `string` | `"Geçti"` veya `"Eksik"` |
| `ai_onerileri` | `string` | `""` (boş string) eğer `None` geldiyse |

---

## 5. Dosya İsimlendirme

```
reports/rapor_<scan_id>_<YYYYMMDD_HHMMSS>.json
reports/rapor_<scan_id>_<YYYYMMDD_HHMMSS>.html
```

**Örnekler:**
```
reports/rapor_42_20260401_143022.json
reports/rapor_42_20260401_143022.html
reports/rapor_tmp_20260401_143022.json   ← scan.id = None ise
```

`reports/` klasörü yoksa otomatik oluşturulur.

---

## 6. İndirme Endpoint'i

`app/routes.py` içinde tanımlıdır. **Üye 1'in modülüdür; bu endpoint'in kaynağı routes.py'dedir.**

### `GET /report/<scan_id>/<format>`

| Parametre | Değerler | Hata |
|-----------|----------|------|
| `scan_id` | pozitif tam sayı | 404 — tarama bulunamadı |
| `format` | `"json"` veya `"html"` | 400 — geçersiz format |

**Başarılı yanıt:** Dosya indirme (`Content-Disposition: attachment`).

| Format | MIME türü | İndirilen dosya adı |
|--------|-----------|---------------------|
| `json` | `application/json` | `rapor_<id>.json` |
| `html` | `text/html` | `rapor_<id>.html` |

**Örnek URL'ler:**
```
GET /report/5/json
GET /report/5/html
```

---

## 7. Entegrasyon Noktaları

### `scan_service.py`'ye import

`scan_service.py` içinde şu yorum satırı bulunmaktadır:

```python
# from app.services.report_service import generate_json_report, generate_html_report
```

Bu satır, tarama tamamlandıktan sonra raporu otomatik kaydetmek için açılabilir. Şu an rapor indirme **isteğe bağlı** olarak kullanıcının `/report/<id>/<format>` isteğiyle tetiklenir.

### Arayüzden tetikleme (Üye 4)

Scan detail veya result sayfasına şu bağlantılar eklenebilir:

```html
<a href="/report/{{ scan.id }}/json">JSON İndir</a>
<a href="/report/{{ scan.id }}/html">HTML İndir</a>
```

---

## 8. Güvenlik Notları

- HTML raporunda tüm kullanıcı girdileri (`url`, `item_label`, `llm_suggestions`) HTML escape edilir: `&`, `<`, `>`, `"` karakterleri dönüştürülür.
- JSON raporu `ensure_ascii=False` ile UTF-8 olarak yazılır; Türkçe karakterler olduğu gibi saklanır (`\uXXXX` escape yok).

---

## 9. Testler

```
tests/test_report_service.py
```

28 adet birim testi. Çalıştırma:

```bash
python -m pytest tests/test_report_service.py -v
```

Test kapsamı: dosya oluşturma, dosya isim formatı, JSON geçerliliği, tüm zorunlu anahtarlar, durum değerleri (Geçti/Eksik), UTF-8 kodlama, XSS koruması, `None` ID fallback, risk CSS sınıfları.

---

## 10. Sürüm Notu

| Tarih | Değişiklik |
|-------|-----------|
| 2026-05-18 | İlk sürüm — JSON + HTML rapor, indirme endpoint'i, 28 birim test |