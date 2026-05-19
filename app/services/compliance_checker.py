import logging

from app.services.gdpr_maddeler import GDPR_MADDELER
from app.services.kvkk_maddeler import KVKK_MADDELER
from app.services.parser import get_confidence, is_genuine_policy_content

logger = logging.getLogger(__name__)

_DURUM_SCORE = {
    "TAM": 1.0,
    "KISMI": 0.5,
    "BELIRSIZ": 0.0,  # excluded from positive score
    "EKSIK": 0.0,
    "GECERSIZ": None,  # excluded from denominator too
}


def _find_snippet(text: str, keywords: list[str], window: int = 250) -> str:
    """Return the best evidence snippet for a keyword hit."""
    text_lower = text.lower()
    best: tuple[int, str] = (0, "")

    for kw in keywords:
        kw_lower = kw.lower()
        idx = text_lower.find(kw_lower)
        while idx != -1:
            start = max(0, idx - window)
            end = min(len(text), idx + len(kw) + window)
            snippet = text[start:end].strip()
            # Prefer snippets that contain more unique keywords
            hits = sum(1 for k in keywords if k.lower() in snippet.lower())
            if hits > best[0]:
                best = (hits, snippet)
            idx = text_lower.find(kw_lower, idx + 1)

    return best[1]


def _evaluate_article(madde: dict, pages: list[dict]) -> dict:
    """
    Evaluate a single KVKK article against a list of processed page dicts.

    Each page dict must have: {url, text, title, is_policy_page}
    """
    keywords = madde["anahtar_kelimeler"]
    context_kws = madde["baglam_kelimeler"]

    high_score = 0.0   # from policy pages
    medium_score = 0.0  # from non-policy pages with supporting context
    low_score = 0.0    # from non-policy pages without context

    found_keywords: list[str] = []
    best_snippet = ""
    best_snippet_score = 0

    for page in pages:
        text = page.get("text", "")
        if not text:
            continue
        # Require actual policy vocabulary, not just a policy-looking URL.
        # This prevents SPA apps (e.g. YouTube Music) that serve their homepage at
        # /privacy from being treated as genuine policy pages.
        in_policy = page.get("is_policy_page", False) and is_genuine_policy_content(text)

        for kw in keywords:
            if kw.lower() not in text.lower():
                continue

            # Extract snippet around this keyword
            idx = text.lower().find(kw.lower())
            start = max(0, idx - 200)
            end = min(len(text), idx + len(kw) + 200)
            snippet = text[start:end]

            confidence = get_confidence(
                keyword_found=True,
                in_policy_page=in_policy,
                snippet=snippet,
                context_keywords=context_kws,
            )

            if confidence == "HIGH":
                high_score += 2.0
            elif confidence == "MEDIUM":
                medium_score += 1.0
            else:
                low_score += 0.25

            if kw not in found_keywords:
                found_keywords.append(kw)

            # Track best evidence snippet
            kw_density = sum(1 for k in keywords if k.lower() in snippet.lower())
            if in_policy and kw_density > best_snippet_score:
                best_snippet_score = kw_density
                best_snippet = snippet

    # Fallback: if no policy-page snippet, use any snippet
    if not best_snippet and found_keywords:
        for page in pages:
            text = page.get("text", "")
            if text:
                candidate = _find_snippet(text, keywords)
                if candidate:
                    best_snippet = candidate
                    break

    # --- Compute guvenskor ---
    # Cap max_possible at 20 so that articles with large keyword lists (many synonyms)
    # aren't penalised: finding 10 HIGH-confidence keywords is treated as full coverage.
    max_possible = min(len(keywords) * 2.0, 20.0)
    # Only count high + medium for the "real" score
    real_score = high_score + medium_score
    guvenskor = round(min(1.0, real_score / max_possible), 2) if max_possible else 0.0

    all_uncertain = (high_score == 0 and medium_score == 0 and low_score > 0)

    # --- Determine durum ---
    if real_score == 0 and low_score == 0:
        if madde["zorunlu"]:
            durum = "EKSIK"
        else:
            durum = "GECERSIZ"
    elif all_uncertain:
        durum = "BELIRSIZ"
    elif guvenskor >= 0.45:
        durum = "TAM"
    elif guvenskor >= 0.20:
        durum = "KISMI"
    else:
        durum = "BELIRSIZ"

    # --- Generate notes ---
    if durum == "TAM":
        top = ", ".join(found_keywords[:3])
        notlar = f"Madde kapsamlı biçimde ele alınmış. Bulunan ifadeler: {top}."
    elif durum == "KISMI":
        top = ", ".join(found_keywords[:2])
        notlar = (
            f"Madde kısmen karşılanmış ({top}). "
            f"Tam uyum için '{madde['kontrol_sorusu']}' sorusuna daha net yanıt gerekiyor."
        )
    elif durum == "EKSIK":
        notlar = (
            f"Bu madde hiç karşılanmamış. '{madde['kontrol_sorusu']}' "
            f"sorusuna yanıt verecek içerik bulunamadı."
        )
    elif durum == "GECERSIZ":
        notlar = "Bu madde söz konusu site için geçerli görünmüyor; ilgili veri işleme tespit edilmedi."
    else:  # BELIRSIZ
        notlar = (
            "İlgili ifadeler bulundu ancak politika sayfası bağlamında doğrulanamadı. "
            "İçerik yeniden gözden geçirilmeli."
        )

    kanit = best_snippet[:400] if best_snippet else ""

    logger.debug(
        "Madde %s → durum=%s guvenskor=%.2f high=%.1f mid=%.1f low=%.1f",
        madde["id"], durum, guvenskor, high_score, medium_score, low_score,
    )

    return {
        "madde_id": madde["id"],
        "baslik": madde["baslik"],
        "durum": durum,
        "kanit": kanit,
        "guvenskor": guvenskor,
        "notlar": notlar,
    }


def _calculate_kvkk_score(sonuclar: list[dict]) -> float:
    """Return a 0-100 compliance score, excluding GECERSIZ items."""
    total_possible = 0.0
    earned = 0.0

    for s in sonuclar:
        weight = _DURUM_SCORE.get(s["durum"])
        if weight is None:
            continue  # GECERSIZ — skip entirely
        total_possible += 1.0
        earned += weight

    if total_possible == 0:
        return 0.0
    return round((earned / total_possible) * 100, 1)


def _determine_risk(sonuclar: list[dict], score: float) -> str:
    all_articles = KVKK_MADDELER + GDPR_MADDELER
    has_mandatory_fail = any(
        s["durum"] == "EKSIK"
        for s in sonuclar
        if any(m["id"] == s["madde_id"] and m["zorunlu"] for m in all_articles)
    )
    if has_mandatory_fail:
        return "Yüksek Risk"
    if score >= 75:
        return "Düşük Risk"
    if score >= 50:
        return "Orta Risk"
    return "Yüksek Risk"


def _run_for_set(article_list: list[dict], pages: list[dict]) -> tuple[list[dict], list[dict], float]:
    """Evaluate a set of articles; returns (sonuclar, uncertain, score)."""
    sonuclar: list[dict] = []
    uncertain: list[dict] = []
    for madde in article_list:
        result = _evaluate_article(madde, pages)
        sonuclar.append(result)
        if result["durum"] == "BELIRSIZ":
            uncertain.append(result)
    score = _calculate_kvkk_score(sonuclar)
    return sonuclar, uncertain, score


def calculate_scores_and_risk(
    kvkk_sonuclari: list[dict],
    gdpr_sonuclari: list[dict],
) -> dict:
    """
    Compute final scores and risk from pre-evaluated article result lists.
    Accepts the same sonuclar format produced by _evaluate_article or LLM evaluation.
    """
    uncertain = [r for r in kvkk_sonuclari + gdpr_sonuclari if r["durum"] == "BELIRSIZ"]
    kvkk_score = _calculate_kvkk_score(kvkk_sonuclari)
    gdpr_score = _calculate_kvkk_score(gdpr_sonuclari)
    risk_level = _determine_risk(kvkk_sonuclari, kvkk_score)

    logger.info(
        "Scores: kvkk=%.1f gdpr=%.1f risk=%s uncertain=%d",
        kvkk_score, gdpr_score, risk_level, len(uncertain),
    )
    return {
        "kvkk_sonuclari": kvkk_sonuclari,
        "gdpr_sonuclari": gdpr_sonuclari,
        "uncertain": uncertain,
        "kvkk_score": kvkk_score,
        "gdpr_score": gdpr_score,
        "risk_level": risk_level,
    }


def run_checks(pages: list[dict]) -> dict:
    """
    Evaluate all KVKK and GDPR articles against the supplied page data.

    `pages` is a list of dicts produced by `parser.process_page`, each having:
        {url, title, text, is_policy_page, is_js_only}

    Returns:
    {
        "kvkk_sonuclari": list[dict],
        "gdpr_sonuclari": list[dict],
        "uncertain": list[dict],        # BELIRSIZ from both sets
        "kvkk_score": float,
        "gdpr_score": float,
        "risk_level": str,
    }
    """
    if not pages:
        logger.warning("run_checks called with no pages; all articles will be EKSIK/GECERSIZ.")

    kvkk_sonuclari, kvkk_uncertain, kvkk_score = _run_for_set(KVKK_MADDELER, pages)
    gdpr_sonuclari, gdpr_uncertain, gdpr_score = _run_for_set(GDPR_MADDELER, pages)

    uncertain = kvkk_uncertain + gdpr_uncertain
    risk_level = _determine_risk(kvkk_sonuclari, kvkk_score)

    logger.info(
        "Compliance check complete: kvkk=%.1f gdpr=%.1f risk=%s uncertain=%d",
        kvkk_score, gdpr_score, risk_level, len(uncertain),
    )

    return {
        "kvkk_sonuclari": kvkk_sonuclari,
        "gdpr_sonuclari": gdpr_sonuclari,
        "uncertain": uncertain,
        "kvkk_score": kvkk_score,
        "gdpr_score": gdpr_score,
        "risk_level": risk_level,
    }
