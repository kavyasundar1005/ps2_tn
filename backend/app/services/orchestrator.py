from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.core.logging import logger
from app.models.models import (
    AuditLog,
    BlacklistLookup,
    Complaint,
    ComplaintIndicator,
    Domain,
    DomainIntelligence,
    LocalIntelligenceRecord,
    RiskAssessment,
    RiskRuleConfig,
    WebsiteInspection,
)
from app.services.correlation import find_complaint_correlations
from app.services.payment_intel import analyze_complaint_payments
from app.services.risk_config import classify_risk_level, get_active_risk_config

CATEGORY_RULES: List[Tuple[str, re.Pattern[str], str]] = [
    ("fake_government", re.compile(r"\b(?:parivahan|e-?challan|aadhaar|pan\s*card|ministry|govt|government|income\s*tax)\b", re.I), "Government/statutory portal terminology detected"),
    ("fake_banking", re.compile(r"\b(?:kyc|net\s*banking|bank\s*account\s*blocked|rbi|sbi|hdfc|icici|mpin|cvv)\b", re.I), "Banking/KYC credential-harvesting terminology detected"),
    ("fake_investment", re.compile(r"\b(?:trading|ipo|guaranteed\s*return|profit|stock|institutional\s*desk|sebi)\b", re.I), "Investment/trading return terminology detected"),
    ("fake_loan", re.compile(r"\b(?:instant\s*loan|loan\s*approved|processing\s*fee|emi\s*waiver)\b", re.I), "Loan-scam terminology detected"),
    ("fake_job", re.compile(r"\b(?:part-?time\s*job|task\s*scam|prepaid\s*task|recruitment|offer\s*letter)\b", re.I), "Job/prepaid-task terminology detected"),
    ("fake_ecommerce", re.compile(r"\b(?:order\s*tracking|courier\s*parcel|cash\s*on\s*delivery|e-?commerce|refund\s*portal)\b", re.I), "E-commerce/courier terminology detected"),
    ("fake_customer_care", re.compile(r"\b(?:customer\s*care|helpline|toll-?free|support\s*desk|anydesk|teamviewer)\b", re.I), "Customer-care/remote-support terminology detected"),
    ("crypto_scam", re.compile(r"\b(?:usdt|trc-?20|erc-?20|crypto|bitcoin|binance|wallet\s*drain)\b", re.I), "Cryptocurrency terminology detected"),
    ("malware_download", re.compile(r"\b(?:\.apk|install\s*app|malicious\s*app|download\s*apk)\b", re.I), "APK/malware download terminology detected"),
    ("gambling_betting", re.compile(r"\b(?:betting|casino|satta|rummy|gambling)\b", re.I), "Gambling/betting terminology detected"),
    ("phishing", re.compile(r"\b(?:verify\s*now|login|otp|password|click\s*link)\b", re.I), "Phishing/credential-capture cues detected"),
    ("fraudulent_payment", re.compile(r"\b(?:upi|qr\s*code|gift\s*card|payment\s*link)\b", re.I), "Deceptive payment collection cues detected"),
]


def _suggest_fraud_categories(
    complaint: Complaint,
    payment_modes: List[str],
    inspections: List[WebsiteInspection],
    config: RiskRuleConfig,
) -> Tuple[str, List[str], str, str]:
    valid_codes = {c["code"] for c in (config.fraud_categories or [])}
    text_parts = [
        complaint.narrative_text,
        complaint.crime_additional_info or "",
        complaint.suspect_details or "",
        complaint.reported_category or "",
    ]
    for w in inspections:
        if w.visible_text:
            text_parts.append(w.visible_text)
        if w.page_title:
            text_parts.append(w.page_title)
    combined = " ".join(text_parts)

    hits: List[Tuple[str, str]] = []
    for code, pat, reason in CATEGORY_RULES:
        if code in valid_codes and pat.search(combined):
            hits.append((code, reason))

    if not hits and payment_modes:
        hits.append(("fraudulent_payment", "Payment modes detected without specific pretext category"))

    if not hits:
        return (
            "suspicious_undetermined",
            [],
            "Insufficient category-specific indicators; classification remains Suspicious — category undetermined pending officer review.",
            "Low (Insufficient category signals)",
        )

    primary_code, primary_reason = hits[0]
    alts = [code for code, _ in hits[1:4]]
    explanation = f"Preliminary suggestion '{primary_code}' based on: {primary_reason}."
    certainty = "Moderate (Multiple corroborating cues)" if len(hits) >= 2 else "Preliminary (Single rule match)"
    return primary_code, alts, explanation, certainty


def _call_llm_advisory(
    summary_context: Dict[str, Any],
    llm_caller: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
) -> Tuple[bool, Optional[str], Optional[float], Optional[str], Optional[str], Optional[str]]:
    """
    Optional Local LLM contextual interpretation.
    Returns (llm_available, summary, llm_reported_confidence, model_name, format_name, error_note).
    Never alters deterministic scores or fabricates evidence.
    """
    if llm_caller is not None:
        try:
            out = llm_caller(summary_context)
            if not isinstance(out, dict) or not out.get("summary"):
                return False, None, None, "custom", "custom", "LLM returned invalid or empty JSON."
            conf = out.get("confidence")
            conf_val = float(conf) if isinstance(conf, (int, float)) and 0.0 <= float(conf) <= 1.0 else None
            return True, str(out["summary"]), conf_val, out.get("model"), out.get("format"), None
        except Exception as exc:
            return False, None, None, None, None, f"LLM invocation failed: {exc}"

    url = settings.LOCAL_LLM_URL.strip()
    model = settings.LOCAL_LLM_MODEL.strip()
    fmt = settings.LOCAL_LLM_FORMAT.strip().lower()
    if not url or not model:
        return False, None, None, None, fmt, "Local LLM not configured (LOCAL_LLM_URL / LOCAL_LLM_MODEL unset)."

    prompt = (
        "You are an assistant to a cybercrime police officer. Summarize the preliminary investigative signals below "
        "in 2-3 factual sentences without inventing evidence or making a final legal determination. "
        "Return JSON: {\"summary\": \"...\", \"confidence\": 0.0-1.0}.\n\n"
        f"{json.dumps(summary_context)[:2500]}"
    )
    body = (
        {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0}
        if fmt == "openai"
        else {"model": model, "prompt": prompt, "stream": False}
    )

    try:
        resp = httpx.post(url, json=body, timeout=settings.LOCAL_LLM_TIMEOUT_SECONDS)
        resp.raise_for_status()
        data = resp.json()
        raw_text = (
            (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
            if fmt == "openai"
            else data.get("response", "")
        )
        parsed = json.loads(raw_text) if isinstance(raw_text, str) and raw_text.strip().startswith("{") else None
        if not parsed or not parsed.get("summary"):
            return False, None, None, model, fmt, "Local LLM returned non-JSON or empty summary."
        conf = parsed.get("confidence")
        conf_val = float(conf) if isinstance(conf, (int, float)) and 0.0 <= float(conf) <= 1.0 else None
        return True, str(parsed["summary"]), conf_val, model, fmt, None
    except Exception as exc:
        logger.warning("Local LLM advisory unavailable: %s", exc)
        return False, None, None, model, fmt, f"Local LLM unreachable: {exc}"


def run_investigation_orchestrator(
    db: Session,
    complaint: Complaint,
    actor_name: str,
    llm_caller: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
) -> Tuple[PaymentAssessment, RiskAssessment]:
    """
    Central Investigation Orchestrator (Phase 4):
    Coordinates all collected Phase 2 & Phase 3 signals, runs Payment Intelligence +
    Explainable Risk Assessment, and records immutable assessment history.
    """
    config = get_active_risk_config(db)

    # 1-2. Complaint & extracted indicators
    links = db.scalars(
        select(ComplaintIndicator)
        .options(joinedload(ComplaintIndicator.indicator))
        .where(ComplaintIndicator.complaint_id == complaint.id)
    ).all()
    dom_names = {l.indicator.normalized_value for l in links if l.indicator.indicator_type == "domain"}

    # 3. Website inspections
    inspections = db.scalars(
        select(WebsiteInspection)
        .where(WebsiteInspection.complaint_id == complaint.id)
        .order_by(WebsiteInspection.inspected_at.desc())
    ).all()

    # 4. Domain intelligence
    dom_rows = db.scalars(select(Domain).where(Domain.domain_name.in_(dom_names))).all() if dom_names else []
    dom_ids = [d.id for d in dom_rows]
    dom_intels = (
        db.scalars(select(DomainIntelligence).where(DomainIntelligence.domain_id.in_(dom_ids))).all()
        if dom_ids
        else []
    )

    # 5. Blacklist & Local intelligence
    bl_lookups = db.scalars(
        select(BlacklistLookup).where(
            (BlacklistLookup.complaint_id == complaint.id)
            | (BlacklistLookup.indicator_value.in_(dom_names) if dom_names else False)
        )
    ).all()
    norm_vals = {l.indicator.normalized_value for l in links}
    local_intel = (
        db.scalars(select(LocalIntelligenceRecord).where(LocalIntelligenceRecord.normalized_value.in_(norm_vals))).all()
        if norm_vals
        else []
    )

    # 6. Correlations (computed without double-counting)
    correlations = find_complaint_correlations(db, complaint)

    # 7. Payment intelligence
    payment_assessment = analyze_complaint_payments(db, complaint, config)

    # 8. Fraud category suggestion
    suggested_cat, alt_cats, cat_explanation, rule_certainty = _suggest_fraud_categories(
        complaint, payment_assessment.detected_modes, inspections, config
    )

    # 9. Overall Explainable Risk Assessment
    overall_weights = config.overall_weights or {}
    factors: List[Dict[str, Any]] = []
    positive_indicators: List[str] = []
    negative_indicators: List[str] = []
    missing_info: List[str] = []
    supporting_evidence: List[str] = [f"Complaint {complaint.ncrp_ack_no} ({len(links)} extracted indicators)"]

    # Track data completeness across 4 core evidence pillars
    has_website = any(w.inspection_status == "successfully_inspected" for w in inspections)
    has_domain = any(di.retrieval_status in ("success", "partial") for di in dom_intels)
    has_blacklist = any(b.outcome != "unknown" for b in bl_lookups) or len(local_intel) > 0
    has_payment = payment_assessment.payment_risk_score is not None

    if not has_website:
        missing_info.append("No successful website inspection available.")
    if not has_domain:
        missing_info.append("No domain/WHOIS/DNS/SSL intelligence retrieved.")
    if not any(b.source_scope == "authorised_external" and b.outcome != "unknown" for b in bl_lookups):
        missing_info.append("Authorised external threat-intelligence lookup unavailable or not configured.")
    if not has_payment:
        missing_info.append("Insufficient payment data for payment risk scoring.")

    # Factor A: Confirmed Blacklist / Officer Watchlist (never auto-triggered by complaint repetition)
    w_bl = float(overall_weights.get("confirmed_blacklist", 30.0))
    confirmed_bl = [b for b in bl_lookups if b.outcome == "confirmed_blacklisted"]
    officer_bl = [li for li in local_intel if li.status == "blacklisted"]
    whitelisted = [li for li in local_intel if li.status == "whitelisted_benign"]
    if confirmed_bl or officer_bl:
        pts = w_bl
        negative_indicators.append("Confirmed blacklisted indicator in local/authorised intelligence.")
        supporting_evidence.append(f"Blacklist hits: {len(confirmed_bl) + len(officer_bl)}")
    elif whitelisted:
        pts = 0.0
        positive_indicators.append("Indicator marked Whitelisted / Benign in local intelligence.")
    else:
        pts = 0.0
    factors.append({"factor": "Blacklist & Local Intelligence", "weight": w_bl, "points": pts, "rationale": "Only confirmed blacklist records score points; repeated complaints do not auto-blacklist."})

    # Factor B: Website Inspection Signals
    w_web = float(overall_weights.get("website_inspection_signals", 25.0))
    web_flags: List[str] = []
    for w in inspections:
        if w.suspicious_claims:
            web_flags.extend(w.suspicious_claims)
        if w.login_fields:
            web_flags.append(f"Login/credential fields detected ({len(w.login_fields)})")
    web_flags = list(dict.fromkeys(web_flags))
    web_pts = min(w_web, len(web_flags) * 12.5) if web_flags else 0.0
    if web_flags:
        negative_indicators.extend(web_flags)
        supporting_evidence.append(f"Website inspection signals: {len(web_flags)}")
    factors.append({"factor": "Website Content & Behaviour", "weight": w_web, "points": web_pts, "rationale": "Based on observed forms, login fields, and suspicious claims."})

    # Factor C: Domain Age & DNS
    w_dom = float(overall_weights.get("domain_age_and_dns", 15.0))
    dom_pts = 0.0
    for di in dom_intels:
        if di.domain_age_days is not None:
            if di.domain_age_days < 30:
                dom_pts = w_dom
                negative_indicators.append(f"Newly registered domain ({di.domain_age_days} days old)")
                break
            elif di.domain_age_days > 365:
                positive_indicators.append(f"Established domain age ({di.domain_age_days} days)")
    factors.append({"factor": "Domain Age & DNS", "weight": w_dom, "points": dom_pts, "rationale": "Newly registered domains (<30 days) carry higher phishing risk."})

    # Factor D: SSL / HTTPS
    w_ssl = float(overall_weights.get("ssl_and_https_signals", 10.0))
    ssl_pts = 0.0
    for di in dom_intels:
        if di.ssl_error or di.https_available is False:
            ssl_pts = w_ssl
            negative_indicators.append(f"SSL/HTTPS issue: {di.ssl_error or 'HTTPS unavailable'}")
            break
        elif di.https_available:
            positive_indicators.append(f"Valid HTTPS certificate ({di.ssl_issuer or 'CA'})")
    factors.append({"factor": "SSL/TLS & HTTPS", "weight": w_ssl, "points": ssl_pts, "rationale": "Missing or invalid TLS certificates increase risk."})

    # Factor E: Payment Risk Contribution (scaled without double-counting)
    w_pay = float(overall_weights.get("payment_risk_contribution", 20.0))
    pay_pts = round((payment_assessment.payment_risk_score / 100.0) * w_pay, 1) if has_payment else 0.0
    if has_payment and payment_assessment.red_flags:
        negative_indicators.append(f"Payment risk score {payment_assessment.payment_risk_score}/100 ({len(payment_assessment.red_flags)} flags)")
    factors.append({"factor": "Payment Intelligence", "weight": w_pay, "points": pay_pts, "rationale": payment_assessment.data_availability_note or ""})

    # Factor F: Infrastructure & Repetition (counted ONCE as a single capped factor, no double-counting)
    w_infra = float(overall_weights.get("infrastructure_and_repetition", 15.0))
    unique_corr_targets = {c.target_ack_no for c in correlations}
    infra_pts = min(w_infra, len(unique_corr_targets) * 7.5) if unique_corr_targets else 0.0
    if unique_corr_targets:
        supporting_evidence.append(f"Correlated leads: {len(unique_corr_targets)} unique target(s)")
    factors.append({"factor": "Correlations & Shared Infrastructure", "weight": w_infra, "points": infra_pts, "rationale": "Capped single factor for correlated leads; does not prove common operator."})

    # Insufficient Data check for overall score
    pillars_present = sum([has_website, has_domain, has_blacklist, has_payment])
    if pillars_present == 0 and len(links) == 0:
        overall_score: Optional[float] = None
        overall_level = "insufficient_data"
    else:
        total_pts = sum(f["points"] for f in factors)
        overall_score = round(min(100.0, total_pts), 1)
        overall_level = classify_risk_level(overall_score, config.thresholds or {})

    evidence_completeness = round(pillars_present / 4.0, 2)
    ext_conf = "Verified External + Local" if any(b.source_scope == "authorised_external" and b.outcome != "unknown" for b in bl_lookups) else "Local / Public Sources Only"

    # 10. Optional Local LLM Advisory
    llm_ctx = {
        "ncrp_ack_no": complaint.ncrp_ack_no,
        "suggested_category": suggested_cat,
        "overall_score": overall_score,
        "overall_level": overall_level,
        "negative_indicators": negative_indicators[:6],
        "missing_information": missing_info,
    }
    llm_avail, llm_summary, llm_conf, llm_model, llm_fmt, llm_err = _call_llm_advisory(llm_ctx, llm_caller=llm_caller)
    if not llm_avail and not llm_summary:
        llm_summary = (
            f"Deterministic assessment only (AI contextual summary unavailable: {llm_err}). "
            f"Preliminary category: {suggested_cat}. {cat_explanation}"
        )

    provenance = {
        "confirmed_information": [f"NCRP Ack {complaint.ncrp_ack_no}", f"{len(confirmed_bl) + len(officer_bl)} confirmed blacklist record(s)"],
        "source_reported": [f"Reported category: {complaint.reported_category or 'N/A'}"],
        "pattern_based_findings": negative_indicators,
        "ai_interpretations": [llm_summary] if llm_avail else [],
        "unavailable_or_unverified": missing_info,
    }

    risk_rec = RiskAssessment(
        complaint_id=complaint.id,
        config_version=config.version,
        fraud_type=suggested_cat,
        alternative_categories=alt_cats,
        classification_explanation=cat_explanation,
        payment_red_flags=payment_assessment.red_flags,
        website_red_flags=web_flags,
        red_flag_percentage=overall_score,
        overall_score=overall_score,
        risk_level=overall_level,
        factor_contributions=factors,
        positive_indicators=positive_indicators,
        negative_indicators=negative_indicators,
        missing_information=missing_info,
        supporting_evidence=supporting_evidence,
        rule_certainty=rule_certainty,
        external_source_confidence=ext_conf,
        llm_reported_confidence=llm_conf,
        evidence_completeness=evidence_completeness,
        ai_confidence=llm_conf,
        llm_available=llm_avail,
        llm_model=llm_model,
        llm_format=llm_fmt,
        llm_summary=llm_summary,
        provenance_breakdown=provenance,
        action_recommended="Pending Officer Verification (Phase 5)",
        assessed_at=datetime.now(timezone.utc),
    )
    db.add(risk_rec)
    db.add(
        AuditLog(
            actor_name=actor_name,
            action="investigation_orchestrated",
            entity_type="complaint",
            entity_id=complaint.id,
            details={
                "config_version": config.version,
                "overall_score": overall_score,
                "risk_level": overall_level,
                "payment_score": payment_assessment.payment_risk_score,
                "suggested_category": suggested_cat,
                "llm_available": llm_avail,
            },
        )
    )
    db.commit()
    db.refresh(payment_assessment)
    db.refresh(risk_rec)
    return payment_assessment, risk_rec
