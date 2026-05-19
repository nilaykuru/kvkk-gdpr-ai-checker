import json
import logging
import re

import requests

from app.config import Config

logger = logging.getLogger(__name__)

# ── Internal LLM call ─────────────────────────────────────────────────────────

def _call_llm(prompt: str, num_predict: int = 200) -> str | None:
    url = f"{Config.OLLAMA_BASE_URL}/api/generate"
    payload = {
        "model": Config.OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": num_predict, "temperature": 0.1},
    }
    try:
        response = requests.post(url, json=payload, timeout=30)
        response.raise_for_status()
        return response.json().get("response", "").strip()
    except requests.exceptions.ConnectionError:
        logger.warning("Ollama bağlantı hatası.")
        return None
    except requests.exceptions.Timeout:
        logger.warning("Ollama zaman aşımı.")
        return None
    except Exception as e:
        logger.warning("Ollama hata: %s", e)
        return None


# ── Single-article LLM clarification ─────────────────────────────────────────

def _extract_snippet(policy_text: str, keywords: list[str], window: int = 600) -> str:
    """Find the most keyword-dense window in policy_text for this article."""
    text_lower = policy_text.lower()
    best_idx, best_hits = 0, 0
    for kw in keywords:
        idx = text_lower.find(kw.lower())
        if idx == -1:
            continue
        start = max(0, idx - window // 2)
        snippet = policy_text[start: start + window]
        hits = sum(1 for k in keywords if k.lower() in snippet.lower())
        if hits > best_hits:
            best_hits, best_idx = hits, start
    return policy_text[best_idx: best_idx + window] if best_hits else policy_text[:window]


def clarify_article(madde: dict, policy_text: str) -> dict | None:
    """
    Ask the LLM whether a single BELIRSIZ article is TAM, KISMI or EKSIK.

    Returns a dict {durum, kanit, notlar} or None if LLM is unavailable.
    The prompt is minimal so even a 3B model can follow it reliably.
    """
    snippet = _extract_snippet(policy_text, madde.get("anahtar_kelimeler", []))

    prompt = (
        f"Aşağıdaki gizlilik politikası metnini oku.\n\n"
        f"METİN:\n{snippet}\n\n"
        f"SORU: {madde['kontrol_sorusu']}\n\n"
        f"Bu soru metinde ele alınmış mı?\n"
        f"- TAM: evet, açıkça ve yeterince\n"
        f"- KISMI: kısmen, ama eksik\n"
        f"- EKSIK: hayır, hiç bahsedilmiyor\n\n"
        f"Sadece JSON yaz, başka hiçbir şey yazma:\n"
        f'{{ "durum": "TAM veya KISMI veya EKSIK", "kanit": "metinden kısa alıntı", "notlar": "1 cümle" }}'
    )

    raw = _call_llm(prompt, num_predict=120)
    if not raw:
        return None

    # Strip markdown fences
    raw = re.sub(r"^```(?:json)?\s*", "", raw.strip(), flags=re.IGNORECASE)
    raw = re.sub(r"\s*```\s*$", "", raw)

    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        m = re.search(r"\{[\s\S]+\}", raw)
        if not m:
            return None
        try:
            data = json.loads(m.group())
        except (json.JSONDecodeError, ValueError):
            return None

    valid = {"TAM", "KISMI", "EKSIK"}
    durum = str(data.get("durum", "")).upper().strip()
    if durum not in valid:
        return None

    guvenskor = {"TAM": 1.0, "KISMI": 0.5, "EKSIK": 0.0}[durum]
    return {
        "durum": durum,
        "kanit": str(data.get("kanit", ""))[:400],
        "guvenskor": guvenskor,
        "notlar": str(data.get("notlar", ""))[:300],
    }


# ── Suggestions ───────────────────────────────────────────────────────────────

def _build_suggestions_prompt(compliance: dict, policy_text: str) -> str:
    all_s = compliance.get("kvkk_sonuclari", []) + compliance.get("gdpr_sonuclari", [])
    eksik = [s for s in all_s if s["durum"] == "EKSIK"]
    kismi = [s for s in all_s if s["durum"] == "KISMI"]

    lines = [
        "Sen bir KVKK ve GDPR uyumluluk uzmanısın.",
        f"KVKK: {compliance.get('kvkk_score', 0)}/100  |  "
        f"GDPR: {compliance.get('gdpr_score', 0)}/100  |  "
        f"Risk: {compliance.get('risk_level', '?')}",
        "",
    ]
    if eksik:
        lines.append("EKSİK maddeler:")
        for s in eksik[:8]:
            lines.append(f"• {s['baslik']}")
        lines.append("")
    if kismi:
        lines.append("KISMİ maddeler:")
        for s in kismi[:5]:
            lines.append(f"• {s['baslik']}: {s['notlar'][:80]}")
        lines.append("")

    lines += [
        f"Site metni (özet):\n{policy_text[:600]}",
        "",
        "EKSİK ve KISMİ maddeler için kısa, uygulanabilir Türkçe öneriler yaz. "
        "Her madde için 1-2 cümle. SADECE TÜRKÇE.",
    ]
    return "\n".join(lines)


def generate_suggestions(compliance: dict, policy_text: str) -> str:
    prompt = _build_suggestions_prompt(compliance, policy_text)
    raw = _call_llm(prompt, num_predict=400)
    if raw is None:
        return (
            "Bağlantı hatası: Ollama servisine ulaşılamıyor. "
            "Lütfen 'ollama serve' komutunun çalıştığından emin olun."
        )
    return raw or "Yapay zekâdan anlamlı bir yanıt alınamadı."
