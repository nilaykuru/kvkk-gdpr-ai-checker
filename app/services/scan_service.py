from app.models.scan import Scan
from app.repositories import scan_repository

# 1. Adım: Yorum satırında bekleyen tüm servis fonksiyonlarını aktif hale getiriyoruz
from app.services.crawler import fetch_html, find_policy_links
from app.services.parser import detect_sections, extract_relevant_text
from app.services.compliance_checker import run_checks
from app.services.llm_service import generate_suggestions


def run_scan(url: str) -> dict:
    """
    Tüm tarama ve analiz sürecini sırasıyla koordine eden merkezi fonksiyon.
    """

    # ADIM 1: Ana sayfa HTML içeriğini çek (crawler.py)
    crawl_result = fetch_html(url)
    if crawl_result["error"]:
        return {
            "success": False,
            "error": crawl_result["error"],
            "scan": None,
            "kvkk_items": [],
            "gdpr_items": []
        }

    html = crawl_result["html"]

    # ADIM 2: Ana sayfadaki gizlilik, çerez ve KVKK bağlantılarını tespit et (crawler.py)
    # Bulunan alt sayfaların içeriklerini de çekip ana içeriğe ekliyoruz (combined_html)
    policy_links = find_policy_links(html, url)
    combined_html = html
    
    for link_type, link_url in policy_links.items():
        if link_url:
            page_result = fetch_html(link_url)
            if page_result["html"]:
                combined_html += " " + page_result["html"]

    # ADIM 3: Birleştirilmiş HTML içeriğinden gerekli bölümleri ve LLM özet metnini çıkar (parser.py)
    detected_sections = detect_sections(combined_html)
    relevant_text = extract_relevant_text(combined_html)

    # ADIM 4: Maddelerin varlığına göre KVKK ve GDPR skorlarını/risk seviyesini hesapla (compliance_checker.py)
    check_result = run_checks(detected_sections)
    kvkk_score = check_result["kvkk_score"]
    gdpr_score = check_result["gdpr_score"]
    risk_level = check_result["risk_level"]
    kvkk_items = check_result["kvkk_items"]
    gdpr_items = check_result["gdpr_items"]

    # ADIM 5: Elde edilen analiz verilerini Ollama API'sine (LLM) göndererek Türkçe öneriler üret (llm_service.py)
    suggestions = generate_suggestions(
        detected_sections, relevant_text, kvkk_score, gdpr_score
    )

    # ADIM 6: Üretilen tarama sonuçlarını yapılandırıp Veritabanına kaydet (scan_repository.py)
    scan = Scan(
        url=url,
        kvkk_score=kvkk_score,
        gdpr_score=gdpr_score,
        risk_level=risk_level,
        llm_suggestions=suggestions
    )
    
    # Taramayı kaydet ve SQLite tarafından otomatik oluşturulan benzersiz ID'yi al
    scan_id = scan_repository.save_scan(scan)
    scan.id = scan_id

    # Kontrol listesi maddelerini (ScanItem) tarama ID'si ile ilişkilendirerek kaydet
    all_items = kvkk_items + gdpr_items
    scan_repository.save_scan_items(scan_id, all_items)

    # Frontend context sözleşmesine tam uyumlu başarılı dönüş yapısı
    return {
        "success": True,
        "error": None,
        "scan": scan,
        "kvkk_items": kvkk_items,
        "gdpr_items": gdpr_items
    }