import json
import logging
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

_POLICY_URL_INDICATORS = [
    "privacy", "gizlilik", "kvkk", "gdpr", "cookie", "çerez", "cerez",
    "politika", "policy", "legal", "yasal", "aydinlatma", "aydınlatma",
    "kisisel-veri", "kişisel-veri", "veri-koruma", "data-protection",
    "terms", "kullanim-kosullari",
]

_POLICY_TITLE_INDICATORS = [
    "gizlilik", "kvkk", "gdpr", "çerez", "cookie", "politika", "policy",
    "aydınlatma", "kişisel veri", "yasal", "legal",
]

_FOOD_CONTEXT = ["tarif", "recipe", "yemek", "pasta", "pişirme", "malzeme", "ingredient"]

# Minimum extracted-text length to consider a page non-JS-only
_MIN_TEXT_LEN = 250

# Minimum embedded JSON text length to consider it useful content
_MIN_EMBEDDED_LEN = 400


# ---------------------------------------------------------------------------
# Embedded JSON extraction (Next.js, JSON-LD, generic window.* blobs)
# ---------------------------------------------------------------------------

def _json_to_text(obj, depth: int = 0) -> str:
    """Recursively flatten a JSON structure into a single text string."""
    if depth >= 15:
        return ""
    if isinstance(obj, str):
        s = obj.strip()
        # Skip very short strings and things that look like CSS/code tokens
        if len(s) < 8:
            return ""
        if s.startswith(("{", ".", "#")) and len(s) < 60:
            return ""
        return s
    if isinstance(obj, dict):
        return " ".join(_json_to_text(v, depth + 1) for v in obj.values() if v is not None)
    if isinstance(obj, list):
        return " ".join(_json_to_text(i, depth + 1) for i in obj if i is not None)
    return ""


def _try_parse_json(raw: str) -> str:
    """Attempt to parse a raw string as JSON and extract text. Returns '' on failure."""
    try:
        return _json_to_text(json.loads(raw))
    except (json.JSONDecodeError, ValueError, TypeError):
        return ""


def _extract_embedded_json_text(soup: BeautifulSoup) -> str:
    """
    Extract readable text from JS-framework data structures embedded in the page:
      - Next.js   : <script id="__NEXT_DATA__" type="application/json">
      - Nuxt 3    : <script id="__NUXT_DATA__" type="application/json">
      - JSON-LD   : <script type="application/ld+json">
      - Generic   : large inline <script> blocks that contain JSON objects
    """
    parts: list[str] = []

    # ---- 1. Framework-specific named tags ----
    for tag_id in ("__NEXT_DATA__", "__NUXT_DATA__", "__NUXT__", "__INITIAL_STATE__"):
        tag = soup.find("script", {"id": tag_id})
        if tag and tag.string:
            text = _try_parse_json(tag.string)
            if text:
                parts.append(text)
                logger.debug("Embedded JSON extracted from #%s: %d chars", tag_id, len(text))

    # ---- 2. JSON-LD structured data ----
    for tag in soup.find_all("script", {"type": "application/ld+json"}):
        if tag.string:
            text = _try_parse_json(tag.string)
            if text:
                parts.append(text)

    # ---- 3. Generic large inline scripts: look for JSON-like window.* = {...} ----
    _JSON_ASSIGN = re.compile(
        r"""(?:window|self|globalThis)\.__[A-Z_]+\s*=\s*(\{[\s\S]{200,}\})""",
        re.MULTILINE,
    )
    for tag in soup.find_all("script"):
        raw = tag.string or ""
        if len(raw) < 200:
            continue
        for match in _JSON_ASSIGN.finditer(raw):
            text = _try_parse_json(match.group(1))
            if text:
                parts.append(text)
                break  # one match per script tag is enough

    return " ".join(parts)


# ---------------------------------------------------------------------------
# Core helpers
# ---------------------------------------------------------------------------

def _is_policy_page(url: str, title: str) -> bool:
    url_path = urlparse(url).path.lower().replace("_", "-").replace("%20", "-")
    # Exclude code-review / discussion pages that happen to contain policy keywords in their path
    if re.search(r"/pull/\d+|/issues?/\d+|/commit/[0-9a-f]+|/compare/|/blame/", url_path):
        return False
    title_lower = title.lower()
    return (
        any(ind in url_path for ind in _POLICY_URL_INDICATORS)
        or any(ind in title_lower for ind in _POLICY_TITLE_INDICATORS)
    )


# Core policy keywords used to assess content quality on policy pages.
# Covers standard KVKK/GDPR terminology AND alternative phrasings used by
# major providers (e.g. Google uses "kişisel bilgi" instead of "kişisel veri").
_POLICY_QUALITY_KEYWORDS = [
    # KVKK/GDPR specific (Turkish)
    "veri sorumlusu", "kişisel veri", "veri kategorisi", "işleme amacı",
    "saklama süresi", "ilgili kişi", "hukuki dayanak", "açık rıza",
    # KVKK/GDPR specific (English)
    "data controller", "personal data", "retention period", "legal basis",
    "data subject rights", "processing purpose", "privacy policy",
    # Alternative Turkish phrasing (used by Google and others)
    "kişisel bilgi", "gizlilik politikası", "bilgi toplar",
    "bilgilerinizi saklama", "veri denetleyicisi",
    # Terms of Service vocabulary (ensures ToS pages pass the quality filter)
    "terms of service", "terms and conditions", "terms of use",
    "hizmet şartları", "kullanım koşulları", "kullanıcı sözleşmesi",
    "acceptable use policy",
]


def _detect_js_only(html: str, visible_text: str) -> bool:
    return len(visible_text.strip()) < _MIN_TEXT_LEN and len(html) > 3000


def is_genuine_policy_content(text: str) -> bool:
    """
    Return True if the text contains enough privacy/policy vocabulary to be
    a real policy page rather than an app shell serving at a policy-looking URL.
    At least 1 hit from the quality keyword list is required.
    """
    return any(kw in text for kw in _POLICY_QUALITY_KEYWORDS)


def needs_js_rendering(page_info: dict) -> bool:
    """
    Return True if the page likely needs Playwright to get full content.

    Two cases trigger this:
    1. Classic JS-only: very little visible text despite large HTML.
    2. Sparse policy page: page URL/title says it's a policy page, but the
       text contains fewer than 2 quality policy keywords — meaning the actual
       policy content is rendered dynamically after page load.
    """
    if page_info.get("is_js_only"):
        return True
    if not page_info.get("is_policy_page"):
        return False
    text = page_info.get("text", "")
    hits = sum(1 for kw in _POLICY_QUALITY_KEYWORDS if kw in text)
    return hits < 3


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def process_page(html: str, url: str) -> dict:
    """
    Extract structured information from a fetched HTML page.

    Automatically falls back to embedded JSON extraction when visible text is
    too short (JS-rendered page). The `is_js_only` flag is set to True only
    when BOTH visible text AND embedded JSON fail to produce useful content.

    Returns:
        {url, title, text, is_policy_page, is_js_only}
    """
    soup = BeautifulSoup(html, "html.parser")

    title_tag = soup.find("title")
    title = title_tag.get_text(strip=True) if title_tag else ""

    # Attempt 1: embedded JSON (before script tags are removed)
    embedded_text = _extract_embedded_json_text(soup)

    # Remove scripts/styles, get visible text
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    visible_text = soup.get_text(separator=" ", strip=True)

    js_only = _detect_js_only(html, visible_text)

    if js_only:
        if len(embedded_text.strip()) >= _MIN_EMBEDDED_LEN:
            logger.info(
                "JS-only page rescued via embedded JSON (%d chars): %s",
                len(embedded_text), url,
            )
            # Combine visible navigation text + embedded policy text
            final_text = (visible_text + " " + embedded_text).lower()
            js_only = False
        else:
            logger.warning(
                "JS-only page, embedded JSON insufficient (%d chars): %s",
                len(embedded_text.strip()), url,
            )
            # Keep what little we have; Playwright fallback must be triggered by caller
            final_text = (visible_text + " " + embedded_text).lower()
    else:
        final_text = visible_text.lower()

    return {
        "url": url,
        "title": title,
        "text": final_text,
        "is_policy_page": _is_policy_page(url, title),
        "is_js_only": js_only,
    }


def get_confidence(keyword_found: bool, in_policy_page: bool, snippet: str,
                   context_keywords: list[str]) -> str:
    if not keyword_found:
        return "LOW"
    if in_policy_page:
        return "HIGH"
    snippet_lower = snippet.lower()
    if any(w in snippet_lower for w in _FOOD_CONTEXT):
        return "LOW"
    if any(kw.lower() in snippet_lower for kw in context_keywords):
        return "MEDIUM"
    return "LOW"


def extract_relevant_text(pages: list[dict], max_chars: int = 3000) -> str:
    parts: list[str] = []
    ordered = sorted(pages, key=lambda p: p.get("is_policy_page", False), reverse=True)
    for page in ordered:
        text = page.get("text", "")
        if not text:
            continue
        parts.append(f"[{page['url']}]\n{text[:1500]}")
        if sum(len(p) for p in parts) >= max_chars:
            break
    return "\n\n---\n\n".join(parts)[:max_chars]
