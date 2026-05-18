import json
import os
from app.models.scan_item import ScanItem


def run_checks(detected_sections: dict) -> dict:
    # 'data/kvkk_gdpr_checklist.json' okunur
    base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    json_path = os.path.join(base_dir, 'data', 'kvkk_gdpr_checklist.json')

    if not os.path.exists(json_path):
        json_path = 'data/kvkk_gdpr_checklist.json'

    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            checklist = json.load(f)
    except FileNotFoundError:
        raise FileNotFoundError(f"Kontrol listesi dosyası bulunamadı: {json_path}")

    kvkk_score = 0.0
    gdpr_score = 0.0
    kvkk_items = []
    gdpr_items = []

    # Eğer is_critical=True olan bir madde False dönerse bu True olacak
    has_critical_failure = False

    # KVKK Kontrolleri
    for item in checklist.get("kvkk", []):
        key = item["key"]
        label = item["label"]
        weight = float(item["weight"])
        is_critical = item.get("is_critical", False)

        is_passed = detected_sections.get(key, False)
        status = 1 if is_passed else 0

        if is_passed:
            kvkk_score += weight
        elif is_critical:
            # Kritik bir madde eksik!
            has_critical_failure = True

        scan_item = ScanItem(
            category="kvkk",
            item_key=key,
            item_label=label,
            status=status
        )
        kvkk_items.append(scan_item)

    # GDPR Kontrolleri
    for item in checklist.get("gdpr", []):
        key = item["key"]
        label = item["label"]
        weight = float(item["weight"])
        is_critical = item.get("is_critical", False)

        is_passed = detected_sections.get(key, False)
        status = 1 if is_passed else 0

        if is_passed:
            gdpr_score += weight
        elif is_critical:
            # Kritik bir madde eksik!
            has_critical_failure = True

        scan_item = ScanItem(
            category="gdpr",
            item_key=key,
            item_label=label,
            status=status
        )
        gdpr_items.append(scan_item)

    # Risk Seviyesi Hesaplama
    average_score = (kvkk_score + gdpr_score) / 2

    # Kritik madde yoksa otomatik Yüksek Risk verilir
    if has_critical_failure:
        risk_level = "Yüksek Risk"
    elif average_score >= 80:
        risk_level = "Düşük Risk"
    elif average_score >= 50:
        risk_level = "Orta Risk"
    else:
        risk_level = "Yüksek Risk"

    return {
        "kvkk_score": float(kvkk_score),
        "gdpr_score": float(gdpr_score),
        "risk_level": risk_level,
        "kvkk_items": kvkk_items,
        "gdpr_items": gdpr_items
    }