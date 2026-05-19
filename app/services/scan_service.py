from app.models.scan import Scan
from app.repositories import scan_repository
from app.services.crawler import fetch_html, find_policy_links
from app.services.parser import detect_sections, extract_relevant_text
from app.services.compliance_checker import run_checks
from app.services.llm_service import generate_suggestions


def run_scan(url: str) -> dict:
    """
    Tüm tarama sürecini koordine eder.

    Dönüş değeri:
    {
        "success": bool,
        "error": str | None,
        "scan": Scan,
        "kvkk_items": list[ScanItem],
        "gdpr_items": list[ScanItem]
    }
    """

    # ADIM 1: Ana sayfanın HTML'ini çek
    crawl_result = fetch_html(url)
    if crawl_result["error"]:
        return {
            "success": False,
            "error": crawl_result["error"],
            "scan": None,
            "kvkk_items": [],
            "gdpr_items": []
        }

    main_html = crawl_result["html"]          # ← DÜZELTME 1: html değişkeni çıkarıldı
    base_url = url                             # ← DÜZELTME 2: base_url tanımlandı

    # ADIM 2: Politika linklerini bul ve içeriklerini çek
    policy_links = find_policy_links(main_html, base_url)

    combined_html = main_html                  # ← DÜZELTME 3: combined_html tanımlandı

    # Politika sayfaları varsa içeriklerini de ekle
    for page_url in policy_links.values():
        if page_url:
            result = fetch_html(page_url)
            if not result["error"] and result["html"]:
                combined_html += " " + result["html"]

    # ADIM 3: Bölümleri tespit et
    detected_sections = detect_sections(combined_html)
    relevant_text = extract_relevant_text(combined_html)

    # ADIM 4: Uyumluluk kontrolü yap
    check_result = run_checks(detected_sections)

    kvkk_score = check_result["kvkk_score"]
    gdpr_score = check_result["gdpr_score"]
    risk_level = check_result["risk_level"]
    kvkk_items = check_result["kvkk_items"]
    gdpr_items = check_result["gdpr_items"]

    # ADIM 5: LLM önerileri üret
    suggestions = generate_suggestions(        # ← DÜZELTME 4: argümanlar dolduruldu
        detected_sections=detected_sections,
        relevant_text=relevant_text,
        kvkk_score=kvkk_score,
        gdpr_score=gdpr_score
    )

    # ADIM 6: Veritabanına kaydet
    scan = Scan(                               # ← DÜZELTME 5: tüm alanlar dolduruldu
        url=url,
        kvkk_score=kvkk_score,
        gdpr_score=gdpr_score,
        risk_level=risk_level,
        llm_suggestions=suggestions
    )
    scan_id = scan_repository.save_scan(scan)
    scan.id = scan_id

    all_items = kvkk_items + gdpr_items        # ← DÜZELTME 6: liste oluşturuldu
    scan_repository.save_scan_items(scan_id, all_items)

    # scan_item'lara scan_id ata
    for item in all_items:
        item.scan_id = scan_id

    return {                                   # ← DÜZELTME 7: eski hata döndürme kaldırıldı
        "success": True,
        "error": None,
        "scan": scan,
        "kvkk_items": kvkk_items,
        "gdpr_items": gdpr_items
    }