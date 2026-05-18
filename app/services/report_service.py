import json
import os
from datetime import datetime
from pathlib import Path

from app.models.scan import Scan

REPORTS_DIR = Path(__file__).resolve().parent.parent.parent / "reports"


def _ensure_reports_dir():
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def _make_filepath(scan_id, extension: str) -> Path:
    date_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    sid = scan_id if scan_id is not None else "tmp"
    return REPORTS_DIR / f"rapor_{sid}_{date_str}.{extension}"


def _risk_css_class(risk_level: str) -> str:
    return {
        "Düşük Risk": "risk-low",
        "Orta Risk":  "risk-medium",
        "Yüksek Risk": "risk-high",
    }.get(risk_level or "", "risk-medium")


# ---------------------------------------------------------------------------
# JSON rapor
# ---------------------------------------------------------------------------

def generate_json_report(scan: Scan, kvkk_items: list, gdpr_items: list) -> str:
    """Tarama sonucunu JSON olarak reports/ klasörüne kaydeder.
    Döndürür: dosya yolu (str)
    """
    _ensure_reports_dir()

    report = {
        "rapor_tarihi": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "url": scan.url,
        "kvkk_skoru": scan.kvkk_score,
        "gdpr_skoru": scan.gdpr_score,
        "risk_seviyesi": scan.risk_level,
        "kvkk_kontrolleri": [
            {
                "kontrol": item.item_label,
                "anahtar": item.item_key,
                "durum": "Geçti" if item.status == 1 else "Eksik",
            }
            for item in kvkk_items
        ],
        "gdpr_kontrolleri": [
            {
                "kontrol": item.item_label,
                "anahtar": item.item_key,
                "durum": "Geçti" if item.status == 1 else "Eksik",
            }
            for item in gdpr_items
        ],
        "ai_onerileri": scan.llm_suggestions or "",
    }

    filepath = _make_filepath(scan.id, "json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    return str(filepath)


# ---------------------------------------------------------------------------
# HTML rapor
# ---------------------------------------------------------------------------

def generate_html_report(scan: Scan, kvkk_items: list, gdpr_items: list) -> str:
    """Tarama sonucunu bağımsız HTML olarak reports/ klasörüne kaydeder.
    Döndürür: dosya yolu (str)
    """
    _ensure_reports_dir()

    rapor_tarihi = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    risk_cls = _risk_css_class(scan.risk_level or "")
    scan_id_display = scan.id if scan.id is not None else "—"
    created_at_display = str(scan.created_at) if scan.created_at else rapor_tarihi

    kvkk_rows = _build_checklist_rows(kvkk_items)
    gdpr_rows  = _build_checklist_rows(gdpr_items)

    if scan.llm_suggestions:
        suggestions_block = f"<pre>{_escape_html(scan.llm_suggestions)}</pre>"
    else:
        suggestions_block = '<p class="muted">AI önerisi üretilmedi.</p>'

    html = _HTML_TEMPLATE.format(
        url=_escape_html(scan.url or ""),
        rapor_tarihi=rapor_tarihi,
        scan_id=scan_id_display,
        created_at=created_at_display,
        kvkk_score=scan.kvkk_score,
        gdpr_score=scan.gdpr_score,
        risk_level=_escape_html(scan.risk_level or "—"),
        risk_cls=risk_cls,
        kvkk_count=len(kvkk_items),
        gdpr_count=len(gdpr_items),
        kvkk_rows=kvkk_rows,
        gdpr_rows=gdpr_rows,
        suggestions_block=suggestions_block,
    )

    filepath = _make_filepath(scan.id, "html")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(html)

    return str(filepath)


# ---------------------------------------------------------------------------
# Yardımcı fonksiyonlar
# ---------------------------------------------------------------------------

def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
    )


def _build_checklist_rows(items: list) -> str:
    rows = []
    for item in items:
        if item.status == 1:
            cls, icon = "pass", "&#10003;"
        else:
            cls, icon = "fail", "&#10007;"
        rows.append(
            f'<li class="item {cls}">'
            f'<span class="icon">{icon}</span>'
            f'<span class="lbl">{_escape_html(item.item_label)}</span>'
            f"</li>"
        )
    return "\n".join(rows)


# ---------------------------------------------------------------------------
# Tek parça HTML şablonu (bağımsız — harici CSS yok)
# ---------------------------------------------------------------------------

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>KVKK/GDPR Raporu &mdash; {url}</title>
<style>
  *, *::before, *::after {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; }}
  body {{
    font-family: 'Inter Tight', 'Inter', system-ui, -apple-system, sans-serif;
    font-size: 15px;
    line-height: 1.65;
    color: #11172a;
    background: #f7f8fb;
    -webkit-font-smoothing: antialiased;
  }}
  .page {{
    max-width: 900px;
    margin: 40px auto;
    padding: 0 24px 60px;
  }}

  /* Başlık */
  .rpt-header {{
    border-bottom: 3px solid #2f5bea;
    padding-bottom: 20px;
    margin-bottom: 28px;
  }}
  .brand-tag {{
    display: inline-block;
    background: #2f5bea;
    color: #fff;
    font-size: 0.7rem;
    font-weight: 800;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    padding: 3px 10px;
    border-radius: 999px;
    margin-bottom: 10px;
  }}
  .rpt-header h1 {{
    font-size: 1.75rem;
    font-weight: 800;
    color: #11172a;
    margin: 0 0 8px;
    letter-spacing: -0.02em;
  }}
  .meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 12px 20px;
    font-size: 0.85rem;
    color: #7a8198;
  }}
  .meta span::before {{ content: "• "; color: #2f5bea; font-weight: 700; }}

  /* URL kartı */
  .url-card {{
    background: #fff;
    border: 1px solid #e4e7ef;
    border-left: 4px solid #2f5bea;
    border-radius: 10px;
    padding: 14px 18px;
    margin-bottom: 28px;
    box-shadow: 0 1px 4px rgba(17,23,42,.04);
  }}
  .url-card strong {{
    display: block;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: #7a8198;
    margin-bottom: 4px;
  }}
  .url-card span {{
    font-family: ui-monospace, Menlo, monospace;
    font-size: 0.88rem;
    color: #4a5167;
    word-break: break-all;
  }}

  /* Skor blokları */
  .scores {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
    margin-bottom: 28px;
  }}
  .score-box {{
    background: #fff;
    border: 1px solid #e4e7ef;
    border-radius: 12px;
    padding: 20px 16px;
    text-align: center;
    box-shadow: 0 1px 4px rgba(17,23,42,.05);
  }}
  .score-box .slbl {{
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #7a8198;
    margin-bottom: 8px;
  }}
  .score-box .sval {{
    font-size: 2.4rem;
    font-weight: 800;
    letter-spacing: -0.04em;
    color: #11172a;
    line-height: 1;
  }}
  .score-box .sval .unit {{
    font-size: 1rem;
    color: #7a8198;
    font-weight: 600;
  }}
  .risk-pill {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 14px;
    border-radius: 999px;
    font-weight: 700;
    font-size: 0.92rem;
    margin-top: 6px;
  }}
  .risk-low    {{ background: #e6f7f1; color: #047857; }}
  .risk-medium {{ background: #fef3e2; color: #b45309; }}
  .risk-high   {{ background: #fdecec; color: #b91c1c; }}

  /* Kontrol listeleri */
  .checklists {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
    margin-bottom: 28px;
  }}
  .cl-card {{
    background: #fff;
    border: 1px solid #e4e7ef;
    border-radius: 12px;
    overflow: hidden;
    box-shadow: 0 1px 4px rgba(17,23,42,.05);
  }}
  .cl-head {{
    padding: 12px 18px;
    background: #f2f4f9;
    border-bottom: 1px solid #e4e7ef;
    font-weight: 700;
    font-size: 0.92rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .cl-head .cnt {{
    font-size: 0.78rem;
    font-weight: 600;
    color: #7a8198;
  }}
  .cl-card ul {{
    list-style: none;
    margin: 0;
    padding: 10px;
    display: flex;
    flex-direction: column;
    gap: 7px;
  }}
  .item {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 9px 11px;
    border-radius: 7px;
    border-left: 3px solid transparent;
    font-size: 0.88rem;
  }}
  .item.pass {{ background: #f0faf6; border-left-color: #10b981; color: #065f46; }}
  .item.fail {{ background: #fff5f5; border-left-color: #ef4444; color: #7f1d1d; }}
  .icon {{
    width: 21px; height: 21px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 0.78rem;
    font-weight: 700;
    flex-shrink: 0;
    color: #fff;
  }}
  .item.pass .icon {{ background: #10b981; }}
  .item.fail .icon {{ background: #ef4444; }}
  .lbl {{ flex: 1; }}

  /* AI önerileri */
  .ai-section {{
    background: #fff;
    border: 1px solid #e4e7ef;
    border-radius: 12px;
    overflow: hidden;
    margin-bottom: 28px;
    box-shadow: 0 1px 4px rgba(17,23,42,.05);
  }}
  .ai-head {{
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 12px 18px;
    background: #f2f4f9;
    border-bottom: 1px solid #e4e7ef;
    font-weight: 700;
    font-size: 0.92rem;
  }}
  .ai-badge {{
    background: linear-gradient(135deg, #2f5bea, #6b8aff);
    color: #fff;
    font-size: 0.62rem;
    font-weight: 800;
    letter-spacing: 0.1em;
    padding: 2px 7px;
    border-radius: 4px;
    text-transform: uppercase;
  }}
  .ai-body {{ padding: 18px; }}
  .ai-body pre {{
    margin: 0;
    white-space: pre-wrap;
    font-family: 'Inter Tight', sans-serif;
    font-size: 0.88rem;
    line-height: 1.75;
    color: #11172a;
  }}
  .disclaimer {{
    font-size: 0.78rem;
    color: #7a8198;
    margin-top: 12px;
    padding-top: 12px;
    border-top: 1px solid #e4e7ef;
  }}
  .muted {{ color: #7a8198; font-style: italic; }}

  /* Sayfa altı */
  .rpt-footer {{
    border-top: 1px solid #e4e7ef;
    padding-top: 14px;
    font-size: 0.78rem;
    color: #7a8198;
    text-align: center;
    line-height: 1.7;
  }}

  /* Yazdırma */
  @media print {{
    body {{ background: #fff; font-size: 11pt; }}
    .page {{ margin: 0; padding: 0; max-width: 100%; }}
    .score-box, .cl-card, .ai-section, .url-card {{ box-shadow: none !important; border-color: #999 !important; }}
    .checklists {{ grid-template-columns: 1fr 1fr; }}
    @page {{ size: A4; margin: 15mm; }}
  }}

  @media (max-width: 600px) {{
    .scores {{ grid-template-columns: 1fr; }}
    .checklists {{ grid-template-columns: 1fr; }}
  }}
</style>
</head>
<body>
<div class="page">

  <div class="rpt-header">
    <div class="brand-tag">KVKK / GDPR AI Checker</div>
    <h1>Uyumluluk Raporu</h1>
    <div class="meta">
      <span>Rapor Tarihi: {rapor_tarihi}</span>
      <span>Tarama ID: {scan_id}</span>
      <span>Tarama Zamanı: {created_at}</span>
    </div>
  </div>

  <div class="url-card">
    <strong>Taranan URL</strong>
    <span>{url}</span>
  </div>

  <div class="scores">
    <div class="score-box">
      <div class="slbl">KVKK Skoru</div>
      <div class="sval">{kvkk_score:.1f}<span class="unit">/100</span></div>
    </div>
    <div class="score-box">
      <div class="slbl">GDPR Skoru</div>
      <div class="sval">{gdpr_score:.1f}<span class="unit">/100</span></div>
    </div>
    <div class="score-box">
      <div class="slbl">Risk Seviyesi</div>
      <div class="risk-pill {risk_cls}">{risk_level}</div>
    </div>
  </div>

  <div class="checklists">
    <div class="cl-card">
      <div class="cl-head">
        KVKK Kontrol Maddeleri
        <span class="cnt">{kvkk_count} madde</span>
      </div>
      <ul>
{kvkk_rows}
      </ul>
    </div>
    <div class="cl-card">
      <div class="cl-head">
        GDPR Kontrol Maddeleri
        <span class="cnt">{gdpr_count} madde</span>
      </div>
      <ul>
{gdpr_rows}
      </ul>
    </div>
  </div>

  <div class="ai-section">
    <div class="ai-head">
      <span class="ai-badge">AI</span>
      Yapay Zek&acirc; &Ouml;nerileri
    </div>
    <div class="ai-body">
      {suggestions_block}
      <div class="disclaimer">
        Bu &ouml;neriler yapay zek&acirc; taraf&#x131;ndan otomatik &uuml;retilmi&#x15F;tir.
        Hukuki dan&#x131;&#x15F;manl&#x131;k yerine ge&ccedil;mez.
      </div>
    </div>
  </div>

  <div class="rpt-footer">
    <p>Bu rapor <strong>KVKK / GDPR AI Checker</strong> taraf&#x131;ndan
       {rapor_tarihi} tarihinde otomatik olarak &uuml;retilmi&#x15F;tir.</p>
    <p>Akademik ve teknik &ouml;n de&#x11F;erlendirme arac&#x131;d&#x131;r.
       Hukuki dan&#x131;&#x15F;manl&#x131;k yerine ge&ccedil;mez.</p>
  </div>

</div>
</body>
</html>"""
