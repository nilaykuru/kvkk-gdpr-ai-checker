# Raporlama Kılavuzu — KVKK / GDPR AI Checker

> Bu doküman, tarama sonuçlarını JSON veya HTML formatında nasıl indireceğinizi ve oluşturulan raporları nasıl yorumlayacağınızı açıklar.

---

## 1. Rapor İndirme

Bir tarama tamamlandıktan sonra iki farklı formatta rapor indirebilirsiniz.

### Tarama Detayı Sayfasından

1. **Geçmiş Taramalar** sayfasına gidin ve ilgili taramaya tıklayın (`/scan/<id>`).
2. Sayfada bulunan indirme bağlantılarından birini seçin:
   - **JSON Raporu İndir** → `GET /report/<id>/json`
   - **HTML Raporu İndir** → `GET /report/<id>/html`
3. Dosya otomatik olarak indirilir.

### Doğrudan URL ile

Tarama ID'sini biliyorsanız URL'yi doğrudan tarayıcı adres çubuğuna yazabilirsiniz:

```
http://127.0.0.1:5000/report/5/json
http://127.0.0.1:5000/report/5/html
```

`5` yerine kendi tarama ID'nizi yazın.

---

## 2. JSON Raporu

JSON raporu, makine tarafından okunabilir ham veri içerir. Otomasyon, başka araçlarla entegrasyon veya arşivleme için uygundur.

### Örnek içerik

```json
{
  "rapor_tarihi": "2026-05-18 14:30:00",
  "url": "https://orneksite.com",
  "kvkk_skoru": 75.0,
  "gdpr_skoru": 60.0,
  "risk_seviyesi": "Orta Risk",
  "kvkk_kontrolleri": [
    { "kontrol": "Gizlilik Politikası",  "anahtar": "has_privacy_policy",  "durum": "Geçti" },
    { "kontrol": "Çerez Politikası",     "anahtar": "has_cookie_policy",   "durum": "Eksik" }
  ],
  "gdpr_kontrolleri": [
    { "kontrol": "Veri İşleme Bilgisi", "anahtar": "has_data_processing_info", "durum": "Eksik" }
  ],
  "ai_onerileri": "1. Çerez politikası ekleyin..."
}
```

### Alanlar

| Alan | Açıklama |
|------|----------|
| `rapor_tarihi` | Raporun oluşturulma zamanı |
| `url` | Taranan site adresi |
| `kvkk_skoru` | 0–100 arası KVKK uyum skoru |
| `gdpr_skoru` | 0–100 arası GDPR uyum skoru |
| `risk_seviyesi` | Düşük / Orta / Yüksek Risk |
| `kvkk_kontrolleri` | Her kontrol maddesi için sonuç listesi |
| `gdpr_kontrolleri` | Her kontrol maddesi için sonuç listesi |
| `durum` | `"Geçti"` — kriter sağlandı, `"Eksik"` — sağlanmadı |
| `ai_onerileri` | LLM tarafından üretilen Türkçe öneriler |

### Dosya adı

```
rapor_<tarama_id>_<YYYYMMDD_HHMMSS>.json
```
Örnek: `rapor_5_20260518_143000.json`

---

## 3. HTML Raporu

HTML raporu, doğrudan tarayıcıda açılabilen, bağımsız (harici dosya gerektirmeyen) bir görsel rapordur.

### Raporun bölümleri

| Bölüm | İçerik |
|-------|--------|
| **Üst başlık** | Rapor tarihi, Tarama ID, Tarama zamanı |
| **URL kartı** | Taranan site adresi |
| **Skor blokları** | KVKK skoru, GDPR skoru, Risk seviyesi (renk kodlu) |
| **Kontrol listeleri** | Yan yana iki sütun: KVKK ve GDPR maddeleri |
| **AI Önerileri** | LLM'den gelen Türkçe iyileştirme önerileri |
| **Alt bilgi** | Yasal uyarı ve rapor bilgisi |

### Risk seviyesi renkleri

| Renk | Seviye | Kural |
|------|--------|-------|
| Yeşil | Düşük Risk | Her iki skor ≥ 80 |
| Turuncu | Orta Risk | Her iki skor 50–79 |
| Kırmızı | Yüksek Risk | Herhangi biri < 50 |

### Kontrol maddesi gösterimi

- Yeşil arka plan + ✓ işareti → kriter **karşılandı**
- Kırmızı arka plan + ✗ işareti → kriter **eksik**

### Yazdırma / PDF olarak kaydetme

HTML raporu açıkken tarayıcının yazdırma özelliğini kullanabilirsiniz (`Ctrl + P`):
- "Hedef" olarak **"PDF Olarak Kaydet"** seçin.
- Sayfa A4 boyutuna otomatik uyar; butonlar ve gezinme çubuğu baskıda görünmez.

### Dosya adı

```
rapor_<tarama_id>_<YYYYMMDD_HHMMSS>.html
```
Örnek: `rapor_5_20260518_143000.html`

---

## 4. Raporlar Nerede Saklanır?

Üretilen tüm raporlar proje kökündeki `reports/` klasörüne yazılır:

```
kvkk-gdpr-ai-checker-main/
└── reports/
    ├── rapor_5_20260518_143000.json
    ├── rapor_5_20260518_143000.html
    └── ...
```

Bu klasör `.gitignore` ile takipten çıkarılabilir; her ortamda yeniden üretilir.

---

## 5. SSS

**Aynı tarama için birden fazla rapor indirebilir miyim?**
Evet. Her indirme isteğinde zaman damgalı yeni bir dosya oluşturulur; öncekiler silinmez.

**JSON raporunu başka bir araçta kullanabilir miyim?**
Evet. Dosya standart UTF-8 JSON'dur; Türkçe karakterler olduğu gibi saklanır (`\uXXXX` escape yok).

**HTML raporunu çevrimdışı açabilir miyim?**
Evet. Tüm CSS ve içerik tek dosyada gömülüdür; internet bağlantısı gerekmez.

**ID'yi nereden öğrenirim?**
Geçmiş Taramalar sayfasındaki URL'ye bakın: `/scan/5` → ID = `5`.

**Rapor tarayıcıda açılmıyor, indiriliyor. Normal mi?**
Evet, rapor dosyası `attachment` olarak sunulur (indirme davranışı kasıtlıdır). İndirilen dosyayı çift tıklayarak tarayıcıda açabilirsiniz.

**AI önerileri kısmı boşsa ne anlama gelir?**
Tarama sırasında LLM servisi (Ollama) yanıt vermemiş veya öneri üretememiştir. Diğer alanlar etkilenmez.

**Bu rapor hukuki olarak bağlayıcı mı?**
Hayır. Akademik ve teknik bir ön değerlendirme aracıdır. Resmi uyumluluk denetimi için sertifikalı bir KVKK/GDPR danışmanına başvurun.
