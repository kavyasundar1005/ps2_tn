from __future__ import annotations

import re
from typing import Any, Dict, List
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    Complaint,
    ComplaintIndicator,
    ComplaintTransaction,
    PaymentAssessment,
    RiskRuleConfig,
)
from app.services.risk_config import classify_risk_level

PAYMENT_MODE_KEYWORDS = [
    ("upi", re.compile(r"\bupi\b|@[a-z]{2,15}", re.I)),
    ("qr_code", re.compile(r"\bqr\s*(?:code|scan|pay|link)?\b|upi://pay", re.I)),
    ("imps_neft_rtgs", re.compile(r"\b(?:imps|neft|rtgs)\b", re.I)),
    ("bank_transfer", re.compile(r"\b(?:bank\s*transfer|a/c|account\s*no|ifsc|utr)\b", re.I)),
    ("debit_credit_card", re.compile(r"\b(?:credit\s*card|debit\s*card|cvv|card\s*number)\b", re.I)),
    ("net_banking", re.compile(r"\b(?:net\s*banking|internet\s*banking)\b", re.I)),
    ("payment_gateway", re.compile(r"\b(?:razorpay|paytm\s*gateway|cashfree|stripe|payment\s*gateway)\b", re.I)),
    ("digital_wallet", re.compile(r"\b(?:wallet|paytm\s*wallet|amazon\s*pay|mobikwik|freecharge)\b", re.I)),
    ("payment_link", re.compile(r"\bpayment\s*link\b|https?://pay\.", re.I)),
    ("cryptocurrency", re.compile(r"\b(?:usdt|btc|eth|trc-?20|erc-?20|crypto|binance|wallet\s*address)\b", re.I)),
    ("gift_card", re.compile(r"\b(?:gift\s*card|e-?gift|voucher\s*code|redeem\s*code)\b", re.I)),
    ("international_payment", re.compile(r"\b(?:swift|wire\s*transfer|western\s*union|remit|forex)\b", re.I)),
]

PAYMENT_INDICATOR_TYPES = {"upi_id", "payment_link", "qr_code", "ifsc", "crypto_wallet", "bank_ref"}

CONSUMER_UPI_HANDLES = {"ybl", "okaxis", "okicici", "oksbi", "okhdfcbank", "ibl", "axl", "paytm", "upi", "apl"}


def _detect_payment_modes(
    text: str,
    payment_indicators: List[ComplaintIndicator],
    transactions: List[ComplaintTransaction],
) -> List[str]:
    modes: List[str] = []
    for mode, pattern in PAYMENT_MODE_KEYWORDS:
        if pattern.search(text) and mode not in modes:
            modes.append(mode)

    type_to_mode = {
        "upi_id": "upi",
        "qr_code": "qr_code",
        "payment_link": "payment_link",
        "ifsc": "bank_transfer",
        "bank_ref": "bank_transfer",
        "crypto_wallet": "cryptocurrency",
    }
    for link in payment_indicators:
        m = type_to_mode.get(link.indicator.indicator_type)
        if m and m not in modes:
            modes.append(m)

    for tx in transactions:
        if tx.payment_method and tx.payment_method not in modes:
            modes.append(tx.payment_method)

    if not modes and re.search(r"\b(?:paid|payment|transferred|amount|rs\.?|inr|₹)\b", text, re.I):
        modes.append("other_unknown")
    return modes


def analyze_complaint_payments(
    db: Session,
    complaint: Complaint,
    config: RiskRuleConfig,
) -> PaymentAssessment:
    links = db.scalars(
        select(ComplaintIndicator)
        .options(joinedload(ComplaintIndicator.indicator))
        .where(ComplaintIndicator.complaint_id == complaint.id)
    ).all()
    transactions = db.scalars(
        select(ComplaintTransaction).where(ComplaintTransaction.complaint_id == complaint.id)
    ).all()

    combined_text = " ".join(
        filter(
            None,
            [
                complaint.narrative_text,
                complaint.crime_additional_info,
                complaint.suspect_details,
            ],
        )
    )

    payment_links = [l for l in links if l.indicator.indicator_type in PAYMENT_INDICATOR_TYPES]
    detected_modes = _detect_payment_modes(combined_text, payment_links, transactions)

    # Deduplicate extracted payment identifiers by normalized_value
    seen_ids: set[str] = set()
    extracted_identifiers: List[Dict[str, Any]] = []
    for l in payment_links:
        norm = l.indicator.normalized_value
        if norm in seen_ids:
            continue
        seen_ids.add(norm)
        extracted_identifiers.append(
            {
                "indicator_type": l.indicator.indicator_type,
                "sub_type": l.indicator.sub_type,
                "raw_value": l.raw_matched_value,
                "normalized_value": norm,
                "source_field": l.source_field,
                "record_kind": "extracted_reference_unverified",
            }
        )

    verified_txs = [
        {
            "id": tx.id,
            "payment_method": tx.payment_method,
            "payment_gateway": tx.payment_gateway,
            "identifier_value": tx.identifier_value,
            "amount_inr": float(tx.amount_inr) if tx.amount_inr is not None else None,
            "transaction_ref": tx.transaction_ref,
            "transaction_date": tx.transaction_date,
            "record_kind": "verified_transaction_record",
        }
        for tx in transactions
    ]

    # Insufficient data check: do NOT manufacture a score when no concrete payment identifiers/modes/transactions exist
    if (not detected_modes or detected_modes == ["other_unknown"]) and not extracted_identifiers and not verified_txs:
        assessment = PaymentAssessment(
            complaint_id=complaint.id,
            config_version=config.version,
            detected_modes=[],
            extracted_identifiers=[],
            verified_transactions=[],
            red_flags=[],
            payment_risk_score=None,
            risk_level="insufficient_data",
            data_availability_note="Insufficient Data: No payment modes, payment identifiers, or transaction records found in this complaint.",
        )
        db.add(assessment)
        db.flush()
        return assessment

    weights = config.payment_weights or {}
    red_flags: List[Dict[str, Any]] = []
    triggered_rules: set[str] = set()

    def add_flag(rule_code: str, title: str, explanation: str, evidence: List[str]) -> None:
        if rule_code in triggered_rules:
            return  # Prevent double-counting the same rule
        triggered_rules.add(rule_code)
        w = float(weights.get(rule_code, 15.0))
        red_flags.append(
            {
                "rule_code": rule_code,
                "title": title,
                "weight": w,
                "explanation": explanation,
                "supporting_evidence": evidence,
            }
        )

    # Rule 1: Gift-card payment request
    if "gift_card" in detected_modes:
        add_flag(
            "PAY_GIFT_CARD",
            "Gift-card payment requested",
            "Non-reversible prepaid gift card codes are commonly used to obscure fund trails.",
            ["Narrative/payment mode: gift_card"],
        )

    # Rule 2: Cryptocurrency payment request
    crypto_ids = [i["normalized_value"] for i in extracted_identifiers if i["indicator_type"] == "crypto_wallet"]
    if "cryptocurrency" in detected_modes or crypto_ids:
        add_flag(
            "PAY_CRYPTO_ONLY",
            "Cryptocurrency payment identifier detected",
            "Self-custody or pseudonymous cryptocurrency transfers limit domestic traceability.",
            crypto_ids or ["Narrative mode: cryptocurrency"],
        )

    # Rule 3: Anonymous / unknown QR beneficiary
    qr_ids = [i["normalized_value"] for i in extracted_identifiers if i["indicator_type"] == "qr_code"]
    if "qr_code" in detected_modes or qr_ids:
        add_flag(
            "PAY_ANONYMOUS_QR",
            "QR-code payment with unverified beneficiary",
            "QR payment reference lacks verified merchant KYC/beneficiary confirmation.",
            qr_ids or ["Narrative mode: qr_code"],
        )

    # Rule 4: Payment gateway / domain mismatch (compare payment_link hosts against actual website URLs)
    website_domains = {
        (urlparse(l.indicator.normalized_value).hostname or "").lower()
        for l in links
        if l.indicator.indicator_type == "url"
    }
    website_domains.discard("")
    pay_link_vals = [i["normalized_value"] for i in extracted_identifiers if i["indicator_type"] == "payment_link"]
    mismatched_links = []
    for pl in pay_link_vals:
        host = (urlparse(pl).hostname or "").lower()
        if host and website_domains and not any(host == d or host.endswith("." + d) for d in website_domains):
            mismatched_links.append(f"{pl} (host '{host}' differs from {sorted(website_domains)[0]})")
    if mismatched_links:
        add_flag(
            "PAY_GATEWAY_DOMAIN_MISMATCH",
            "Payment link domain mismatch",
            "Payment link routes to a domain unrelated to the primary website domain.",
            mismatched_links,
        )

    # Rule 5: Multiple distinct UPI IDs or unrelated payment identifiers
    upi_ids = [i["normalized_value"] for i in extracted_identifiers if i["indicator_type"] == "upi_id"]
    if len(upi_ids) >= 2 or len(extracted_identifiers) >= 3:
        add_flag(
            "PAY_MULTIPLE_UNRELATED_IDS",
            "Multiple payment identifiers in single complaint",
            "Multiple distinct payment handles/identifiers increase risk of mule-account rotation.",
            [i["normalized_value"] for i in extracted_identifiers],
        )

    # Rule 6: Consumer UPI handle used for purported official/commercial entity
    official_cues = bool(re.search(r"\b(?:government|ministry|parivahan|challan|bank|kyc|electricity|bescom|tangedco|official|support)\b", combined_text, re.I))
    consumer_upis = [u for u in upi_ids if u.split("@")[-1] in CONSUMER_UPI_HANDLES]
    if official_cues and consumer_upis:
        add_flag(
            "PAY_CONSUMER_UPI_COMMERCIAL",
            "Consumer PSP UPI handle used for purported official/commercial service",
            "Official institutions do not collect fees via personal consumer UPI handles.",
            consumer_upis,
        )

    # Rule 7: Payment identifier shared across multiple complaints (count once, no double-counting)
    shared_ids: List[str] = []
    for item in extracted_identifiers:
        norm = item["normalized_value"]
        cnt = db.scalar(
            select(func.count(func.distinct(ComplaintIndicator.complaint_id)))
            .join(ComplaintIndicator.indicator)
            .where(ComplaintIndicator.indicator.has(normalized_value=norm))
        ) or 0
        if cnt > 1:
            shared_ids.append(f"{norm} ({cnt} complaints)")
    if shared_ids:
        add_flag(
            "PAY_SHARED_ACROSS_COMPLAINTS",
            "Payment identifier repeated across multiple complaints",
            "Same payment identifier appears in multiple NCRP complaints (lead indicator).",
            shared_ids,
        )

    raw_score = sum(f["weight"] for f in red_flags)
    score = round(min(100.0, raw_score), 1)
    risk_level = classify_risk_level(score, config.thresholds or {})

    note = (
        f"Evaluated {len(extracted_identifiers)} extracted payment reference(s) and "
        f"{len(verified_txs)} verified transaction(s). Extracted references are unverified leads."
    )

    assessment = PaymentAssessment(
        complaint_id=complaint.id,
        config_version=config.version,
        detected_modes=detected_modes,
        extracted_identifiers=extracted_identifiers,
        verified_transactions=verified_txs,
        red_flags=red_flags,
        payment_risk_score=score,
        risk_level=risk_level,
        data_availability_note=note,
    )
    db.add(assessment)
    db.flush()
    return assessment
