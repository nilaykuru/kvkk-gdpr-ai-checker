import logging
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}

# keyword → score points; higher = more likely to be a policy page
_POLICY_SCORES: dict[str, int] = {
    "kvkk": 10,
    "kişisel veri": 10,
    "kisisel veri": 10,
    "aydınlatma": 9,
    "aydinlatma": 9,
    "gizlilik": 9,
    "privacy": 9,
    "gdpr": 8,
    "veri koruma": 8,
    "data protection": 8,
    "çerez politikası": 8,
    "cookie policy": 8,
    "çerez": 6,
    "cookie": 6,
    "technologies/cookies": 7,  # Google's cookie tech page
    "technologies/ads": 6,      # Google's ads/cookie page
    "politika": 5,
    "policy": 5,
    "legal": 4,
    "yasal": 4,
    "terms": 3,
    "kullanım koşulları": 4,
}


# Common policy paths to probe when no links are discovered from the HTML.
# Ordered from most to least specific; higher-scoring keywords come first.
_COMMON_POLICY_PATHS = [
    "/privacy",
    "/privacy-policy",
    "/gizlilik",
    "/gizlilik-politikasi",
    "/kvkk",
    "/legal/privacy",
    "/legal",
    "/terms",
    "/terms-of-service",
    "/policies",
    "/cookie-policy",
    "/cookies",
    "/cerez-politikasi",
    "/privacy/cookies",
    "/technologies/cookies",
    "/hakkimizda/gizlilik",
]


def _probe_common_policy_paths(base_url: str) -> list[dict]:
    """
    Try well-known privacy/policy paths on the same origin and, for subdomains,
    also on the parent domain (e.g. music.youtube.com → youtube.com).
    Parent probing catches cases like youtube.com/privacy → policies.google.com/privacy.

    Candidates are interleaved (same-domain, parent-domain, same-domain, …) so that
    parent-domain entries appear early enough to be fetched within max_subpages.
    """
    parsed = urlparse(base_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    # Build per-origin candidate lists
    same_candidates: list[dict] = []
    parent_candidates: list[dict] = []

    seen: set[str] = set()
    for path in _COMMON_POLICY_PATHS:
        score = _score_url_and_text(path, "")
        if score == 0:
            continue
        url = origin + path
        if url not in seen:
            seen.add(url)
            same_candidates.append({"url": url, "link_text": path.strip("/"), "score": score})

    parts = parsed.netloc.split(".")
    if len(parts) > 2:
        parent_origin = f"{parsed.scheme}://{'.'.join(parts[1:])}"
        for path in _COMMON_POLICY_PATHS:
            score = _score_url_and_text(path, "")
            if score == 0:
                continue
            url = parent_origin + path
            if url not in seen:
                seen.add(url)
                parent_candidates.append({"url": url, "link_text": path.strip("/"), "score": score})

    # Interleave so parent-domain entries appear within the first max_subpages slots
    interleaved: list[dict] = []
    for i in range(max(len(same_candidates), len(parent_candidates))):
        if i < len(same_candidates):
            interleaved.append(same_candidates[i])
        if i < len(parent_candidates):
            interleaved.append(parent_candidates[i])
    return interleaved


def fetch_page(url: str, timeout: int = 10) -> dict:
    """
    Fetch a single URL with httpx.

    Returns:
        {url, html, status_code, error}
    """
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            response = client.get(url, headers=_HEADERS)
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type and "text/plain" not in content_type:
                return {
                    "url": url,
                    "html": None,
                    "status_code": response.status_code,
                    "error": f"Desteklenmeyen içerik türü: {content_type.split(';')[0]}",
                }
            return {
                "url": url,
                "html": response.text,
                "status_code": response.status_code,
                "error": None,
            }
    except httpx.TimeoutException:
        return {
            "url": url, "html": None, "status_code": None,
            "error": "Bağlantı zaman aşımına uğradı (timeout).",
        }
    except httpx.ConnectError:
        return {
            "url": url, "html": None, "status_code": None,
            "error": "Siteye bağlanılamadı (connection error).",
        }
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 403:
            msg = "Erişim reddedildi (HTTP 403). Site bot erişimini engelliyor olabilir."
        elif code == 404:
            msg = "Sayfa bulunamadı (HTTP 404)."
        else:
            msg = f"HTTP hatası: {code}."
        return {"url": url, "html": None, "status_code": code, "error": msg}
    except Exception as e:
        return {
            "url": url, "html": None, "status_code": None,
            "error": f"Beklenmeyen hata: {e}",
        }


def _score_url_and_text(href: str, link_text: str) -> int:
    combined = f"{href.lower()} {link_text.lower()}"
    return sum(w for kw, w in _POLICY_SCORES.items() if kw in combined)


def discover_policy_pages(base_url: str, html: str) -> list[dict]:
    """
    Extract all links from `html` and return policy-related candidates
    sorted by confidence score (highest first).

    Each candidate: {url, link_text, score}
    """
    soup = BeautifulSoup(html, "html.parser")
    parsed_base = urlparse(base_url)
    base_origin = f"{parsed_base.scheme}://{parsed_base.netloc}"

    seen: set[str] = set()
    candidates: list[dict] = []

    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        text = tag.get_text(strip=True)

        if href.startswith("//"):
            full_url = f"{parsed_base.scheme}:{href}"
        elif href.startswith("/"):
            full_url = base_origin + href
        elif href.startswith("http"):
            full_url = href
        else:
            full_url = urljoin(base_url, href)

        if not full_url.startswith("http"):
            continue

        normalized = full_url.split("#")[0].rstrip("/")
        # Skip the base URL itself and already-seen URLs
        if normalized in seen or normalized == base_url.rstrip("/"):
            continue
        seen.add(normalized)

        score = _score_url_and_text(href, text)
        if score > 0:
            candidates.append({"url": full_url, "link_text": text, "score": score})

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates


def fetch_page_js(url: str, timeout: int = 30) -> dict:
    """
    Fetch a page with full JavaScript rendering via Playwright (headless Chromium).

    Requires:  pip install playwright && playwright install chromium

    Falls back gracefully with an informative error if Playwright is not installed.
    """
    try:
        from playwright.sync_api import TimeoutError as PWTimeout, sync_playwright
    except ImportError:
        return {
            "url": url, "html": None, "status_code": None,
            "error": (
                "Playwright kurulu değil. "
                "Kurulum: pip install playwright && playwright install chromium"
            ),
        }

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                ctx = browser.new_context(
                    user_agent=_HEADERS["User-Agent"],
                    extra_http_headers={"Accept-Language": _HEADERS["Accept-Language"]},
                )
                page = ctx.new_page()

                # Block only binary media assets (images, video, audio) — NOT CSS/JS,
                # as SPA frameworks need those to render text content.
                def _handle_route(route):
                    if route.request.resource_type in ("image", "media"):
                        route.abort()
                    else:
                        route.continue_()

                page.route("**/*", _handle_route)

                # domcontentloaded fires as soon as the HTML is parsed — much faster
                # than "load" which waits for all resources (fonts, images, scripts).
                # We then wait briefly for JS to execute and scroll to trigger
                # lazy-loaded footer content (e.g. YouTube Music footer links).
                page.goto(url, timeout=timeout * 1000, wait_until="domcontentloaded")
                page.wait_for_timeout(1500)
                page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                page.wait_for_timeout(1000)
                html = page.content()
                return {"url": url, "html": html, "status_code": 200, "error": None}
            finally:
                browser.close()
    except PWTimeout:
        return {"url": url, "html": None, "status_code": None,
                "error": f"Playwright zaman aşımı ({timeout}s): {url}"}
    except Exception as e:
        return {"url": url, "html": None, "status_code": None,
                "error": f"Playwright render hatası: {e}"}


def fetch_policy_content(base_url: str, max_subpages: int = 5) -> dict:
    """
    Fetch the base URL and up to `max_subpages` policy-related subpages.

    Returns:
    {
        "base_html": str | None,
        "pages": [
            {
                "url": str,
                "html": str | None,
                "score": int,
                "error": str | None,
            }
        ],
        "candidates_found": int,
        "error": str | None,
    }
    """
    result: dict = {
        "base_html": None,
        "pages": [],
        "candidates_found": 0,
        "error": None,
    }

    # Step 1: fetch base URL
    main = fetch_page(base_url)
    if main["error"]:
        result["error"] = main["error"]
        logger.error("Base URL fetch failed: %s — %s", base_url, main["error"])
        return result

    result["base_html"] = main["html"]

    # If base URL is itself a policy page, include it
    base_self_score = _score_url_and_text(base_url, "")
    if base_self_score > 0:
        result["pages"].append(
            {"url": base_url, "html": main["html"], "score": base_self_score, "error": None}
        )

    # Step 2: discover candidate subpages
    candidates = discover_policy_pages(base_url, main["html"])

    # If no candidates and the page looks JS-heavy (SPA), try Playwright to render
    # the DOM first and re-discover links from the rendered HTML.
    if not candidates:
        soup_check = BeautifulSoup(main["html"], "html.parser")
        for tag in soup_check(["script", "style"]):
            tag.decompose()
        visible_check = soup_check.get_text(strip=True)
        if len(visible_check) < 250 and len(main["html"]) > 3000:
            logger.info("JS-only page with no candidates; trying Playwright discovery: %s", base_url)
            js_result = fetch_page_js(base_url)
            if js_result["html"]:
                result["base_html"] = js_result["html"]
                candidates = discover_policy_pages(base_url, js_result["html"])
                if candidates:
                    logger.info("Playwright discovery found %d candidate(s)", len(candidates))
                else:
                    logger.warning("Playwright rendered but still no policy candidates: %s", base_url)
            else:
                logger.warning("Playwright failed during discovery: %s", js_result["error"])

    # Final fallback: probe common policy paths on the same domain.
    # Covers sites (e.g. YouTube Music) that hide footer links behind lazy-loading
    # or that redirect /privacy → their actual policy host.
    if not candidates:
        logger.info("Probing common policy paths on: %s", base_url)
        candidates = _probe_common_policy_paths(base_url)
        if candidates:
            logger.info("Common-path probe found %d candidate(s)", len(candidates))

    result["candidates_found"] = len(candidates)

    if not candidates:
        logger.warning("No policy-related links found on %s", base_url)

    # Step 3: fetch top candidates; after each successful fetch also discover
    # second-level links (e.g. Google's /technologies/cookies linked from /privacy).
    fetched = 0
    seen_urls: set[str] = {c["url"].split("#")[0].rstrip("/") for c in candidates}
    seen_urls.add(base_url.rstrip("/"))

    pending = list(candidates)  # mutable queue; second-level entries appended below
    i = 0
    while i < len(pending):
        if fetched >= max_subpages:
            break
        candidate = pending[i]
        i += 1

        page = fetch_page(candidate["url"])
        entry = {
            "url": candidate["url"],
            "html": page["html"],
            "score": candidate["score"],
            "error": page["error"],
        }
        result["pages"].append(entry)

        if page["html"]:
            fetched += 1
            # Second-level discovery: find additional policy links on this page
            # (e.g. technologies/cookies linked from the main privacy page).
            # Only do this for the first two fetched pages to bound total requests.
            if fetched <= 2:
                sub_candidates = discover_policy_pages(candidate["url"], page["html"])
                for sc in sub_candidates:
                    norm = sc["url"].split("#")[0].rstrip("/")
                    if norm not in seen_urls and sc["score"] >= 6:
                        seen_urls.add(norm)
                        pending.append(sc)
                        logger.debug(
                            "Second-level candidate (score=%d): %s", sc["score"], sc["url"]
                        )

        if page["error"]:
            logger.warning("Subpage fetch failed: %s — %s", candidate["url"], page["error"])

    # Step 4: if no policy subpages at all, include base HTML for content analysis
    if not any(p["html"] for p in result["pages"]) and main["html"]:
        logger.info("No dedicated policy pages found; falling back to base page content.")
        result["pages"].append(
            {"url": base_url, "html": main["html"], "score": 0, "error": None}
        )

    return result
