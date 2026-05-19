import logging

from app.models.scan import Scan
from app.models.scan_item import ScanItem
from app.repositories import scan_repository
from app.services import compliance_checker, crawler, llm_service, parser
from app.services.gdpr_maddeler import GDPR_MADDELER
from app.services.kvkk_maddeler import KVKK_MADDELER

logger = logging.getLogger(__name__)

_ALL_MADDELER = {m["id"]: m for m in KVKK_MADDELER + GDPR_MADDELER}


def _to_scan_item(result: dict, category: str = "kvkk") -> ScanItem:
    durum = result["durum"]
    status = 1 if durum in ("TAM", "KISMI") else 0
    return ScanItem(
        category=category,
        item_key=result["madde_id"],
        item_label=result["baslik"],
        status=status,
        durum=durum,
        kanit=result.get("kanit", ""),
        guvenskor=result.get("guvenskor", 0.0),
        notlar=result.get("notlar", ""),
    )


def _clarify_belirsiz(sonuclari: list[dict], policy_text: str) -> list[dict]:
    """
    For each BELIRSIZ article, ask the LLM for a clear TAM/KISMI/EKSIK verdict.
    Returns a new list with BELIRSIZ entries replaced where the LLM responds clearly.
    """
    result = list(sonuclari)
    belirsiz_count = sum(1 for r in result if r["durum"] == "BELIRSIZ")
    if belirsiz_count:
        logger.info("LLM clarification: %d BELIRSIZ articles to resolve", belirsiz_count)

    for i, r in enumerate(result):
        if r["durum"] != "BELIRSIZ":
            continue
        madde = _ALL_MADDELER.get(r["madde_id"])
        if not madde:
            continue
        llm = llm_service.clarify_article(madde, policy_text)
        if llm:
            result[i] = {
                "madde_id": r["madde_id"],
                "baslik": r["baslik"],
                "durum": llm["durum"],
                "kanit": llm["kanit"],
                "guvenskor": llm["guvenskor"],
                "notlar": llm["notlar"],
            }
            logger.debug(
                "LLM clarified %s: BELIRSIZ → %s", r["madde_id"], llm["durum"]
            )
        else:
            logger.debug("LLM unavailable for %s; keeping BELIRSIZ", r["madde_id"])

    return result


def run_scan(url: str) -> dict:
    """
    Orchestrate a full KVKK/GDPR compliance scan for the given URL.

    Evaluation strategy:
      1. Keyword-based (primary) — fast, deterministic, tuned per-article.
      2. LLM per-article clarification (secondary) — only for BELIRSIZ articles;
         resolves ambiguous cases to TAM / KISMI / EKSIK.

    Returns:
    {
        "success": bool,
        "error": str | None,
        "scan": Scan | None,
        "kvkk_items": list[ScanItem],
        "gdpr_items": list[ScanItem],
    }
    """
    empty = {"success": False, "error": None, "scan": None, "kvkk_items": [], "gdpr_items": []}

    # ── Step 1: Crawl ─────────────────────────────────────────────────────────
    logger.info("Crawling: %s", url)
    crawl = crawler.fetch_policy_content(url)

    if crawl["error"] and not crawl["pages"]:
        empty["error"] = crawl["error"]
        return empty

    if not crawl["pages"]:
        empty["error"] = (
            "Sayfadan içerik alınamadı. "
            "Site JavaScript ile yükleniyor olabilir ya da erişim engellendi."
        )
        return empty

    # ── Step 2: Parse pages ───────────────────────────────────────────────────
    MAX_PLAYWRIGHT_CALLS = 2
    playwright_calls = 0
    processed_pages: list[dict] = []

    for page in crawl["pages"]:
        if not page["html"]:
            continue

        page_info = parser.process_page(page["html"], page["url"])

        if parser.needs_js_rendering(page_info):
            if playwright_calls < MAX_PLAYWRIGHT_CALLS:
                playwright_calls += 1
                logger.info(
                    "Playwright fallback (%d/%d): %s",
                    playwright_calls, MAX_PLAYWRIGHT_CALLS, page["url"],
                )
                js_result = crawler.fetch_page_js(page["url"])
                if js_result["html"]:
                    page_info = parser.process_page(js_result["html"], page["url"])
            else:
                logger.info("Playwright cap reached; skipping: %s", page["url"])

        if page_info["text"].strip():
            processed_pages.append(page_info)

    if not processed_pages:
        empty["error"] = (
            "Politika sayfalarından metin çıkarılamadı. "
            "Sayfalar JavaScript tabanlı olabilir ya da Playwright kurulu değil."
        )
        return empty

    logger.info(
        "Pages processed: %d total, %d policy pages, %d candidates found",
        len(processed_pages),
        sum(1 for p in processed_pages if p["is_policy_page"]),
        crawl["candidates_found"],
    )

    # ── Step 3: Keyword-based compliance check (primary) ─────────────────────
    logger.info("Running keyword-based compliance check…")
    keyword_result = compliance_checker.run_checks(processed_pages)
    kvkk_sonuclari = keyword_result["kvkk_sonuclari"]
    gdpr_sonuclari = keyword_result["gdpr_sonuclari"]

    # ── Step 4: LLM clarification for BELIRSIZ articles ──────────────────────
    policy_text = parser.extract_relevant_text(processed_pages, max_chars=4000)

    kvkk_sonuclari = _clarify_belirsiz(kvkk_sonuclari, policy_text)
    gdpr_sonuclari = _clarify_belirsiz(gdpr_sonuclari, policy_text)

    compliance = compliance_checker.calculate_scores_and_risk(kvkk_sonuclari, gdpr_sonuclari)

    # ── Step 5: LLM suggestions ───────────────────────────────────────────────
    suggestions = llm_service.generate_suggestions(compliance, policy_text)

    # ── Step 6: Build ScanItems ───────────────────────────────────────────────
    kvkk_items = [_to_scan_item(r, "kvkk") for r in compliance["kvkk_sonuclari"]]
    gdpr_items = [_to_scan_item(r, "gdpr") for r in compliance["gdpr_sonuclari"]]

    # ── Step 7: Persist ───────────────────────────────────────────────────────
    scan = Scan(
        url=url,
        kvkk_score=compliance["kvkk_score"],
        gdpr_score=compliance["gdpr_score"],
        risk_level=compliance["risk_level"],
        llm_suggestions=suggestions,
    )
    try:
        scan_id = scan_repository.save_scan(scan)
        scan.id = scan_id
        scan_repository.save_scan_items(scan_id, kvkk_items + gdpr_items)
    except Exception as e:
        logger.exception("DB save failed")
        empty["error"] = f"Veritabanına kaydedilemedi: {e}"
        return empty

    return {
        "success": True,
        "error": None,
        "scan": scan,
        "kvkk_items": kvkk_items,
        "gdpr_items": gdpr_items,
    }
