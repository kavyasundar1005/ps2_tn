from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
import tldextract

from app.core.config import settings
from app.core.logging import logger

# Offline Public Suffix List extractor (no network calls)
_PSL_EXTRACT = tldextract.TLDExtract(suffix_list_urls=())

KNOWN_UPI_HANDLES = {
    "ybl", "okaxis", "okicici", "oksbi", "okhdfcbank", "ibl", "axl",
    "paytm", "upi", "icici", "sbi", "hdfcbank", "apl", "axisbank",
    "fbl", "kotak", "indus", "barodampay", "mahb", "cnrb", "federal",
    "pnb", "uboi", "idbi", "hsbc", "sc", "citi", "pingpay", "airtel",
    "jio", "freecharge", "ikwik", "sliceaxis", "jupiteraxis",
}

PAYMENT_DOMAIN_HINTS = ("rzp.io", "razorpay.com", "paytm.me", "phon.pe", "cashfree.com", "stripe.com")
SOCIAL_DOMAIN_MAP = {
    "instagram.com": "Instagram",
    "facebook.com": "Facebook",
    "fb.com": "Facebook",
    "x.com": "X (Twitter)",
    "twitter.com": "X (Twitter)",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "linkedin.com": "LinkedIn",
}

IGNORED_FILE_SUFFIXES = (
    ".csv", ".xlsx", ".xls", ".pdf", ".png", ".jpg", ".jpeg", ".doc", ".docx", ".txt", ".apk"
)

URL_RE = re.compile(r"https?://[^\s<>\"'\]\)]+", re.IGNORECASE)
UPI_URI_RE = re.compile(r"upi://pay\?[^\s<>\"'\]\)]+", re.IGNORECASE)
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
UPI_RE = re.compile(r"\b([a-zA-Z0-9._-]{2,64})@([a-zA-Z0-9]{2,32})\b")
PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?([6-9]\d{4}[\s-]?\d{5})\b")
DOMAIN_RE = re.compile(r"\b(?:[a-zA-Z0-9-]{1,63}\.)+[a-zA-Z]{2,24}\b")
SCHEMELESS_TG_RE = re.compile(r"(?<![a-zA-Z0-9/])(?:t\.me|telegram\.me)/([a-zA-Z0-9_+]{3,64})", re.IGNORECASE)
SCHEMELESS_WA_RE = re.compile(r"(?<![a-zA-Z0-9/])(?:wa\.me|chat\.whatsapp\.com)/([a-zA-Z0-9_+]{5,64})", re.IGNORECASE)
IPV4_RE = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
IFSC_RE = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
TRC20_RE = re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b")
ERC20_RE = re.compile(r"\b0x[a-fA-F0-9]{40}\b")

# Lightweight pattern-based contextual extraction (not a full grammatical NLP pipeline)
CONTEXT_SOCIAL_HANDLE_RE = re.compile(
    r"\b(?P<platform>instagram|insta|ig|facebook|fb|telegram|tg)\s*(?:id|handle|page|account|channel|group|username)?\s*[:\-]?\s*@?(?P<handle>[a-zA-Z0-9._]{4,32})\b",
    re.IGNORECASE,
)
CONTEXT_WHATSAPP_NUM_RE = re.compile(
    r"\bwhatsapp\s*(?:no\.?|number|num|id)?\s*[:\-]?\s*(?:\+?91[\s-]?)?([6-9]\d{4}[\s-]?\d{5})\b",
    re.IGNORECASE,
)
CONTEXT_QR_REF_RE = re.compile(
    r"\b(?:qr\s*(?:code|link|image|ref|reference)?\s*(?:for|to|:|\-)?\s*([a-zA-Z0-9._-]+@[a-zA-Z0-9]{2,32}|https?://[^\s<>\"']+))\b",
    re.IGNORECASE,
)
CONTEXT_BANK_REF_RE = re.compile(
    r"\b(?:a/c|account\s*(?:no\.?|number)?|utr|imps|neft|rtgs)\s*[:\-#]?\s*([A-Z0-9]{9,22})\b",
    re.IGNORECASE,
)


@dataclass
class ExtractedItem:
    indicator_type: str
    sub_type: str
    raw_value: str
    normalized_value: str
    source_field: str
    source_text_excerpt: str
    extraction_method: str  # "regex_pattern" | "contextual_pattern" | "local_llm"
    validation_status: str
    confidence: float


def _excerpt(text: str, start: int, end: int, pad: int = 45) -> str:
    lo = max(0, start - pad)
    hi = min(len(text), end + pad)
    snippet = text[lo:hi].replace("\n", " ").strip()
    if lo > 0:
        snippet = "..." + snippet
    if hi < len(text):
        snippet = snippet + "..."
    return snippet


def _is_valid_psl_domain(host: str) -> bool:
    if not host or host.endswith(IGNORED_FILE_SUFFIXES):
        return False
    ext = _PSL_EXTRACT(host)
    return bool(ext.domain and ext.suffix)


def _call_local_llm(fields: Dict[str, Optional[str]]) -> Tuple[List[ExtractedItem], str]:
    if not settings.LOCAL_LLM_URL.strip() or not settings.LOCAL_LLM_MODEL.strip():
        return [], "unavailable_not_configured"

    combined = "\n".join(f"{k}: {v}" for k, v in fields.items() if v and str(v).strip())
    if not combined:
        return [], "available_no_input"

    prompt = (
        "Extract any digital cybercrime indicators (URLs, domains, UPI IDs, social handles, "
        "Telegram/WhatsApp, phone numbers, payment links) from the complaint text below. "
        "Return a JSON array of objects with keys: indicator_type, value, source_field.\n\n"
        f"{combined[:2500]}"
    )
    fmt = settings.LOCAL_LLM_FORMAT.strip().lower()
    if fmt == "openai":
        req_body = {
            "model": settings.LOCAL_LLM_MODEL.strip(),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }
    else:
        req_body = {
            "model": settings.LOCAL_LLM_MODEL.strip(),
            "prompt": prompt,
            "stream": False,
        }

    try:
        resp = httpx.post(
            settings.LOCAL_LLM_URL.strip(),
            json=req_body,
            timeout=settings.LOCAL_LLM_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        data = resp.json()
        if fmt == "openai" and isinstance(data, dict):
            choices = data.get("choices") or []
            raw_text = (
                choices[0].get("message", {}).get("content", "")
                if choices and isinstance(choices[0], dict)
                else ""
            )
        else:
            raw_text = data.get("response", "") if isinstance(data, dict) else ""

        parsed = json.loads(raw_text) if isinstance(raw_text, str) and raw_text.strip().startswith("[") else []
        items: List[ExtractedItem] = []
        for entry in parsed:
            if not isinstance(entry, dict):
                continue
            val = str(entry.get("value", "")).strip()
            itype = str(entry.get("indicator_type", "other")).strip().lower()
            if len(val) < 4:
                continue
            items.append(
                ExtractedItem(
                    indicator_type=itype,
                    sub_type=f"LLM Contextual ({itype})",
                    raw_value=val,
                    normalized_value=val.lower(),
                    source_field=str(entry.get("source_field", "narrative_text")),
                    source_text_excerpt=val,
                    extraction_method="local_llm",
                    validation_status="needs_review",
                    confidence=0.75,
                )
            )
        return items, f"available_{fmt}"
    except Exception as exc:
        logger.warning("Local LLM extraction unavailable/unreachable (%s): %s", fmt, exc)
        return [], "unavailable_unreachable"


def extract_indicators_layered(
    fields: Dict[str, Optional[str]]
) -> Tuple[List[ExtractedItem], str]:
    results: List[ExtractedItem] = []
    seen_per_field: set[Tuple[str, str, str]] = set()

    def add_item(
        indicator_type: str,
        sub_type: str,
        raw_value: str,
        normalized_value: str,
        source_field: str,
        text: str,
        start: int,
        end: int,
        extraction_method: str = "regex_pattern",
        confidence: float = 0.95,
        validation_status: str = "valid",
    ) -> None:
        key = (indicator_type, normalized_value, source_field)
        if key in seen_per_field:
            return
        seen_per_field.add(key)
        results.append(
            ExtractedItem(
                indicator_type=indicator_type,
                sub_type=sub_type,
                raw_value=raw_value,
                normalized_value=normalized_value,
                source_field=source_field,
                source_text_excerpt=_excerpt(text, start, end),
                extraction_method=extraction_method,
                validation_status=validation_status,
                confidence=confidence,
            )
        )

    for field_name, raw_text in fields.items():
        if not raw_text or not str(raw_text).strip():
            continue
        text = str(raw_text)
        refanged = text.replace("[.]", ".")

        # --- LAYER 1: Deterministic Regex & Pattern Matching ---
        for m in UPI_URI_RE.finditer(refanged):
            uri = m.group(0).rstrip(".,;:")
            add_item("qr_code", "UPI Intent / QR URI", uri, uri.lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.98)

        url_spans: List[Tuple[int, int]] = []
        for m in URL_RE.finditer(refanged):
            url_spans.append((m.start(), m.end()))
            url = m.group(0).rstrip(".,;:")
            parsed = urlparse(url)
            host = (parsed.hostname or "").lower()
            if not host or host.endswith(IGNORED_FILE_SUFFIXES):
                continue

            if host in ("t.me", "telegram.me"):
                add_item("telegram", "Telegram Link", url, url.lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.98)
            elif host in ("wa.me", "chat.whatsapp.com"):
                add_item("whatsapp", "WhatsApp Link", url, url.lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.98)
            elif any(host == sd or host.endswith("." + sd) for sd in SOCIAL_DOMAIN_MAP):
                matched_dom = next(sd for sd in SOCIAL_DOMAIN_MAP if host == sd or host.endswith("." + sd))
                add_item("social_media", f"{SOCIAL_DOMAIN_MAP[matched_dom]} URL", url, url.lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.96)
                # Extract Instagram handle independently of Instagram profile URL
                if matched_dom == "instagram.com":
                    ig_parts = [p for p in parsed.path.strip("/").split("/") if p]
                    if ig_parts and ig_parts[0].lower() not in ("p", "reel", "reels", "stories", "explore", "accounts"):
                        ig_handle = ig_parts[0].lstrip("@")
                        add_item("social_media", "Instagram Handle", f"@{ig_handle}", f"instagram:@{ig_handle.lower()}", field_name, refanged, m.start(), m.end(), "regex_pattern", 0.95)
            elif host.startswith("pay.") or any(pd in host for pd in PAYMENT_DOMAIN_HINTS) or "/pay" in parsed.path.lower():
                add_item("payment_link", "Payment Link", url, url.lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.94)
            else:
                add_item("url", "Website URL", url, url.lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.98)

            if _is_valid_psl_domain(host):
                norm_dom = host[4:] if host.startswith("www.") else host
                add_item("domain", "Domain", host, norm_dom, field_name, refanged, m.start(), m.end(), "regex_pattern", 0.98)

        # Scheme-less Telegram & WhatsApp links (e.g. t.me/ScamChannel, wa.me/919840122319)
        for m in SCHEMELESS_TG_RE.finditer(refanged):
            if any(us <= m.start() and m.end() <= ue for us, ue in url_spans):
                continue
            raw_tg = m.group(0).rstrip(".,;:")
            add_item("telegram", "Telegram Link", raw_tg, f"https://{raw_tg.lower()}", field_name, refanged, m.start(), m.end(), "regex_pattern", 0.96)

        for m in SCHEMELESS_WA_RE.finditer(refanged):
            if any(us <= m.start() and m.end() <= ue for us, ue in url_spans):
                continue
            raw_wa = m.group(0).rstrip(".,;:")
            add_item("whatsapp", "WhatsApp Link", raw_wa, f"https://{raw_wa.lower()}", field_name, refanged, m.start(), m.end(), "regex_pattern", 0.96)

        # Emails (computed BEFORE standalone DOMAIN_RE so email domains are not duplicated as standalone domains)
        email_spans: List[Tuple[int, int]] = []
        for m in EMAIL_RE.finditer(refanged):
            email = m.group(0)
            email_spans.append((m.start(), m.end()))
            add_item("email", "Email Address", email, email.lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.97)

        for m in DOMAIN_RE.finditer(refanged):
            if any(es <= m.start() and m.end() <= ee for es, ee in email_spans):
                continue
            dom = m.group(0).lower()
            if dom in ("t.me", "wa.me"):
                continue
            if _is_valid_psl_domain(dom):
                norm_dom = dom[4:] if dom.startswith("www.") else dom
                add_item("domain", "Domain", m.group(0), norm_dom, field_name, refanged, m.start(), m.end(), "regex_pattern", 0.90)

        has_upi_context = "upi" in refanged.lower() or "vpa" in refanged.lower()
        for m in UPI_RE.finditer(refanged):
            if any(es <= m.start() and m.end() <= ee for es, ee in email_spans):
                continue
            psp = m.group(2).lower()
            if psp in KNOWN_UPI_HANDLES or has_upi_context:
                conf = 0.98 if psp in KNOWN_UPI_HANDLES else 0.80
                status = "valid" if psp in KNOWN_UPI_HANDLES else "unverified_format"
                add_item("upi_id", "UPI ID", m.group(0), m.group(0).lower(), field_name, refanged, m.start(), m.end(), "regex_pattern", conf, status)

        for m in PHONE_RE.finditer(refanged):
            digits = re.sub(r"\D", "", m.group(1))
            if len(digits) == 10:
                add_item("phone", "Phone / Mobile", m.group(0).strip(), f"+91{digits}", field_name, refanged, m.start(), m.end(), "regex_pattern", 0.94)

        for m in IPV4_RE.finditer(refanged):
            add_item("ip_address", "IPv4 Address", m.group(0), m.group(0), field_name, refanged, m.start(), m.end(), "regex_pattern", 0.92)
        for m in IFSC_RE.finditer(text):
            add_item("ifsc", "IFSC Code", m.group(0), m.group(0).upper(), field_name, text, m.start(), m.end(), "regex_pattern", 0.96)
        for m in TRC20_RE.finditer(text):
            add_item("crypto_wallet", "USDT TRC-20 Wallet", m.group(0), m.group(0), field_name, text, m.start(), m.end(), "regex_pattern", 0.93)
        for m in ERC20_RE.finditer(text):
            add_item("crypto_wallet", "ERC-20 Wallet", m.group(0), m.group(0).lower(), field_name, text, m.start(), m.end(), "regex_pattern", 0.93)

        # --- LAYER 2: Lightweight Pattern-Based Contextual Extraction ---
        for m in CONTEXT_SOCIAL_HANDLE_RE.finditer(refanged):
            plat = m.group("platform").lower()
            handle = m.group("handle").strip(".")
            if plat in ("telegram", "tg"):
                add_item("telegram", "Telegram Handle", f"@{handle}", f"telegram:@{handle.lower()}", field_name, refanged, m.start(), m.end(), "contextual_pattern", 0.91)
            elif plat in ("instagram", "insta", "ig"):
                add_item("social_media", "Instagram Handle", f"@{handle}", f"instagram:@{handle.lower()}", field_name, refanged, m.start(), m.end(), "contextual_pattern", 0.89)
            elif plat in ("facebook", "fb"):
                add_item("social_media", "Facebook Handle", handle, f"facebook:{handle.lower()}", field_name, refanged, m.start(), m.end(), "contextual_pattern", 0.87)

        for m in CONTEXT_WHATSAPP_NUM_RE.finditer(refanged):
            digits = re.sub(r"\D", "", m.group(1))
            if len(digits) == 10:
                add_item("whatsapp", "WhatsApp Number", m.group(0).strip(), f"whatsapp:+91{digits}", field_name, refanged, m.start(), m.end(), "contextual_pattern", 0.93)

        for m in CONTEXT_QR_REF_RE.finditer(refanged):
            ref_val = m.group(1).rstrip(".,;:")
            add_item("qr_code", "QR Payment Reference", ref_val, ref_val.lower(), field_name, refanged, m.start(), m.end(), "contextual_pattern", 0.86)

        for m in CONTEXT_BANK_REF_RE.finditer(text):
            acct_ref = m.group(1).strip()
            if any(ch.isdigit() for ch in acct_ref):
                add_item("bank_ref", "Bank Account / Tx Ref", acct_ref, acct_ref.upper(), field_name, text, m.start(), m.end(), "contextual_pattern", 0.85)

    # --- LAYER 3: Configurable Local AI / LLM Contextual Extraction ---
    llm_items, ai_status = _call_local_llm(fields)
    for item in llm_items:
        key = (item.indicator_type, item.normalized_value, item.source_field)
        if key not in seen_per_field:
            seen_per_field.add(key)
            results.append(item)

    return results, ai_status
