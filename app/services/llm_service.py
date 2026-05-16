import requests
from app.config import Config

def generate_suggestions(detected_sections: dict, relevant_text: str, kvkk_score: float, gdpr_score: float) -> str:
    """
    Analiz sonuçlarını Ollama API'sine göndererek Türkçe düzeltme önerileri üretir.
    """
    
    # 1. Prompt'u (Yönergeyi) Dinamik Olarak Oluştur
    # LLM'in durumu daha iyi anlaması için eksikleri ve skorları belirtiyoruz.
    eksikler = []
    if not detected_sections.get("has_privacy_policy"): eksikler.append("Gizlilik politikası")
    if not detected_sections.get("has_cookie_policy"): eksikler.append("Çerez politikası")
    if not detected_sections.get("has_kvkk_text"): eksikler.append("KVKK aydınlatma metni")
    if not detected_sections.get("has_consent_mechanism"): eksikler.append("Açık rıza mekanizması")
    if not detected_sections.get("has_retention_info"): eksikler.append("Veri saklama süresi bilgisi")
    if not detected_sections.get("has_user_rights"): eksikler.append("Veri sahibi/Kullanıcı hakları")
    if not detected_sections.get("has_data_processing_info"): eksikler.append("Veri işleme amaçları")

    eksikler_metni = ", ".join(eksikler) if eksikler else "Büyük bir eksik tespit edilmedi."

    prompt = f"""
    Sen bir KVKK ve GDPR uyumluluk uzmanısın. Bir web sitesini analiz ettik ve aşağıdaki sonuçları aldık:
    - KVKK Uyum Skoru: {kvkk_score}/100
    - GDPR Uyum Skoru: {gdpr_score}/100
    - Tespit edilen temel eksiklikler: {eksikler_metni}
    
    Siteden alınan ilgili metin özetleri şunlardır:
    {relevant_text[:1000]}...
    
    Lütfen bu web sitesinin sahibi için KVKK ve GDPR uyumluluğunu artıracak, uygulanabilir ve madde madde Türkçe düzeltme önerileri yaz. 
    SADECE TÜRKÇE YANIT VER. Yanıtın doğrudan önerilerle başlasın.
    """

    # 2. Ollama API'sine İstek At
    url = f"{Config.OLLAMA_BASE_URL}/api/generate"
    payload = {
        "model": Config.OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False
    }

    # 3. Hata Yakalama ve Yanıt Döndürme
    try:
        response = requests.post(url, json=payload, timeout=30)
        response.raise_for_status()
        
        # Ollama'dan gelen JSON yanıtını parse et
        data = response.json()
        return data.get("response", "Yapay zekâdan anlamlı bir yanıt alınamadı.").strip()
        
    except requests.exceptions.ConnectionError:
        return "Bağlantı hatası: Ollama servisine ulaşılamıyor. Lütfen arka planda 'ollama serve' komutunun çalıştığından emin olun."
    except requests.exceptions.Timeout:
        return "Zaman aşımı hatası: Yapay zekâ modeli yanıt vermek için çok uzun süre bekledi."
    except Exception as e:
        return f"Öneriler üretilirken beklenmeyen bir hata oluştu: {str(e)}"