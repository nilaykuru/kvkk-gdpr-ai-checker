"""
Unit testleri — app/services/report_service.py

Çalıştırma:
    python -m pytest tests/test_report_service.py -v

Flask uygulaması veya veritabanı olmadan çalışır;
Scan ve ScanItem nesneleri doğrudan oluşturulur.
"""

import json
import os
import sys

# Proje kökünü Python yoluna ekle
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

from app.models.scan import Scan
from app.models.scan_item import ScanItem
from app.services.report_service import generate_json_report, generate_html_report


# ---------------------------------------------------------------------------
# Ortak test verisi
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_scan():
    return Scan(
        id=42,
        url="https://ornek-site.com",
        kvkk_score=70.0,
        gdpr_score=55.0,
        risk_level="Orta Risk",
        llm_suggestions="1. Gizlilik politikası ekleyin.\n2. Çerez onayı mekanizması kurun.",
        created_at="2026-05-17 12:00:00",
    )


@pytest.fixture
def sample_kvkk_items():
    return [
        ScanItem(scan_id=42, category="kvkk", item_key="has_kvkk_text",
                 item_label="KVKK aydınlatma metni mevcut", status=1),
        ScanItem(scan_id=42, category="kvkk", item_key="has_privacy_policy",
                 item_label="Gizlilik politikası mevcut", status=1),
        ScanItem(scan_id=42, category="kvkk", item_key="has_consent_mechanism",
                 item_label="Açık rıza mekanizması mevcut", status=0),
        ScanItem(scan_id=42, category="kvkk", item_key="has_user_rights",
                 item_label="Veri sahibi hakları belirtilmiş", status=0),
        ScanItem(scan_id=42, category="kvkk", item_key="has_data_processing_info",
                 item_label="Veri işleme amaçları belirtilmiş", status=1),
        ScanItem(scan_id=42, category="kvkk", item_key="has_retention_info",
                 item_label="Veri saklama süresi belirtilmiş", status=0),
    ]


@pytest.fixture
def sample_gdpr_items():
    return [
        ScanItem(scan_id=42, category="gdpr", item_key="has_privacy_policy",
                 item_label="Gizlilik politikası mevcut", status=1),
        ScanItem(scan_id=42, category="gdpr", item_key="has_cookie_policy",
                 item_label="Çerez politikası mevcut", status=0),
        ScanItem(scan_id=42, category="gdpr", item_key="has_consent_mechanism",
                 item_label="Açık rıza mekanizması mevcut", status=0),
        ScanItem(scan_id=42, category="gdpr", item_key="has_user_rights",
                 item_label="Kullanıcı hakları belirtilmiş", status=1),
        ScanItem(scan_id=42, category="gdpr", item_key="has_retention_info",
                 item_label="Veri saklama süresi belirtilmiş", status=0),
        ScanItem(scan_id=42, category="gdpr", item_key="has_data_processing_info",
                 item_label="Veri işleme amaçları belirtilmiş", status=1),
    ]


# ---------------------------------------------------------------------------
# generate_json_report testleri
# ---------------------------------------------------------------------------

class TestGenerateJsonReport:

    def test_returns_string_filepath(self, tmp_path, monkeypatch, sample_scan,
                                     sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        result = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        assert isinstance(result, str)

    def test_file_is_created(self, tmp_path, monkeypatch, sample_scan,
                             sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        assert os.path.isfile(filepath)

    def test_filename_contains_scan_id(self, tmp_path, monkeypatch, sample_scan,
                                        sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        assert "rapor_42_" in os.path.basename(filepath)
        assert filepath.endswith(".json")

    def test_json_is_valid(self, tmp_path, monkeypatch, sample_scan,
                           sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        assert isinstance(data, dict)

    def test_json_required_keys(self, tmp_path, monkeypatch, sample_scan,
                                 sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        required = {"rapor_tarihi", "url", "kvkk_skoru", "gdpr_skoru",
                    "risk_seviyesi", "kvkk_kontrolleri", "gdpr_kontrolleri", "ai_onerileri"}
        assert required <= data.keys()

    def test_json_url_matches(self, tmp_path, monkeypatch, sample_scan,
                               sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        assert data["url"] == "https://ornek-site.com"

    def test_json_scores_match(self, tmp_path, monkeypatch, sample_scan,
                                sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        assert data["kvkk_skoru"] == 70.0
        assert data["gdpr_skoru"] == 55.0

    def test_json_risk_level(self, tmp_path, monkeypatch, sample_scan,
                              sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        assert data["risk_seviyesi"] == "Orta Risk"

    def test_json_kvkk_item_count(self, tmp_path, monkeypatch, sample_scan,
                                   sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        assert len(data["kvkk_kontrolleri"]) == 6
        assert len(data["gdpr_kontrolleri"]) == 6

    def test_json_item_durum_values(self, tmp_path, monkeypatch, sample_scan,
                                    sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        durumlar = {item["durum"] for item in data["kvkk_kontrolleri"]}
        assert durumlar <= {"Geçti", "Eksik"}

    def test_json_ai_suggestions(self, tmp_path, monkeypatch, sample_scan,
                                  sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        assert "Gizlilik politikası" in data["ai_onerileri"]

    def test_json_no_suggestions_fallback(self, tmp_path, monkeypatch,
                                           sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        scan_no_suggestions = Scan(
            id=99, url="https://bos-site.com",
            kvkk_score=0.0, gdpr_score=0.0,
            risk_level="Yüksek Risk",
            llm_suggestions=None,
            created_at="2026-05-17 12:00:00",
        )
        filepath = generate_json_report(scan_no_suggestions, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            data = json.load(f)
        assert data["ai_onerileri"] == ""

    def test_json_utf8_encoding(self, tmp_path, monkeypatch, sample_scan,
                                 sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            raw = f.read()
        assert "\\u" not in raw  # Türkçe karakterler escape edilmemeli


# ---------------------------------------------------------------------------
# generate_html_report testleri
# ---------------------------------------------------------------------------

class TestGenerateHtmlReport:

    def test_returns_string_filepath(self, tmp_path, monkeypatch, sample_scan,
                                     sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        result = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        assert isinstance(result, str)

    def test_file_is_created(self, tmp_path, monkeypatch, sample_scan,
                             sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        assert os.path.isfile(filepath)

    def test_filename_contains_scan_id(self, tmp_path, monkeypatch, sample_scan,
                                        sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        assert "rapor_42_" in os.path.basename(filepath)
        assert filepath.endswith(".html")

    def test_html_contains_doctype(self, tmp_path, monkeypatch, sample_scan,
                                    sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "<!DOCTYPE html>" in content

    def test_html_contains_url(self, tmp_path, monkeypatch, sample_scan,
                                sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "ornek-site.com" in content

    def test_html_contains_scores(self, tmp_path, monkeypatch, sample_scan,
                                   sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "70.0" in content
        assert "55.0" in content

    def test_html_contains_risk_level(self, tmp_path, monkeypatch, sample_scan,
                                       sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "Orta Risk" in content
        assert "risk-medium" in content

    def test_html_checklist_pass_fail(self, tmp_path, monkeypatch, sample_scan,
                                       sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert 'class="item pass"' in content
        assert 'class="item fail"' in content

    def test_html_contains_ai_suggestions(self, tmp_path, monkeypatch, sample_scan,
                                           sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        filepath = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "Gizlilik politikası ekleyin" in content

    def test_html_no_suggestions_shows_placeholder(self, tmp_path, monkeypatch,
                                                     sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        scan_no_sug = Scan(
            id=7, url="https://bos.com",
            kvkk_score=10.0, gdpr_score=5.0,
            risk_level="Yüksek Risk",
            llm_suggestions=None,
            created_at="2026-05-17 10:00:00",
        )
        filepath = generate_html_report(scan_no_sug, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "AI önerisi üretilmedi" in content

    def test_html_xss_escaping(self, tmp_path, monkeypatch,
                                sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        malicious_scan = Scan(
            id=1,
            url='https://evil.com?q=<script>alert("xss")</script>',
            kvkk_score=0.0, gdpr_score=0.0,
            risk_level="Yüksek Risk",
            llm_suggestions=None,
            created_at="2026-05-17 10:00:00",
        )
        filepath = generate_html_report(malicious_scan, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "<script>" not in content
        assert "&lt;script&gt;" in content

    def test_html_none_scan_id_fallback(self, tmp_path, monkeypatch,
                                         sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        scan_no_id = Scan(
            id=None, url="https://bos.com",
            kvkk_score=0.0, gdpr_score=0.0,
            risk_level="Yüksek Risk", llm_suggestions=None,
            created_at=None,
        )
        filepath = generate_html_report(scan_no_id, sample_kvkk_items, sample_gdpr_items)
        assert os.path.isfile(filepath)
        assert "rapor_tmp_" in os.path.basename(filepath)

    def test_html_high_risk_class(self, tmp_path, monkeypatch,
                                   sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        scan_high = Scan(
            id=5, url="https://test.com",
            kvkk_score=20.0, gdpr_score=15.0,
            risk_level="Yüksek Risk", llm_suggestions=None,
            created_at="2026-05-17 09:00:00",
        )
        filepath = generate_html_report(scan_high, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "risk-high" in content

    def test_html_low_risk_class(self, tmp_path, monkeypatch,
                                  sample_kvkk_items, sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        scan_low = Scan(
            id=6, url="https://guvenli.com",
            kvkk_score=90.0, gdpr_score=85.0,
            risk_level="Düşük Risk", llm_suggestions=None,
            created_at="2026-05-17 08:00:00",
        )
        filepath = generate_html_report(scan_low, sample_kvkk_items, sample_gdpr_items)
        with open(filepath, encoding="utf-8") as f:
            content = f.read()
        assert "risk-low" in content

    def test_both_reports_generate_different_files(self, tmp_path, monkeypatch,
                                                    sample_scan, sample_kvkk_items,
                                                    sample_gdpr_items):
        monkeypatch.setattr("app.services.report_service.REPORTS_DIR", tmp_path)
        json_path = generate_json_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        html_path = generate_html_report(sample_scan, sample_kvkk_items, sample_gdpr_items)
        assert json_path != html_path
        assert json_path.endswith(".json")
        assert html_path.endswith(".html")
