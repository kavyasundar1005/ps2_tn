from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.models import RiskRuleConfig

DEFAULT_FRAUD_CATEGORIES = [
    {"code": "phishing", "label": "Phishing"},
    {"code": "fake_website", "label": "Fake Website"},
    {"code": "brand_impersonation", "label": "Brand or Identity Impersonation"},
    {"code": "fake_government", "label": "Fake Government Website"},
    {"code": "fake_banking", "label": "Fake Banking or Financial Service"},
    {"code": "fake_investment", "label": "Fake Investment or Trading Platform"},
    {"code": "fake_loan", "label": "Fake Loan Service"},
    {"code": "fake_job", "label": "Fake Job or Recruitment Scam"},
    {"code": "fake_ecommerce", "label": "Fake E-Commerce Website"},
    {"code": "fake_customer_care", "label": "Fake Customer-Care Service"},
    {"code": "fake_service_provider", "label": "Fake Service Provider"},
    {"code": "fake_social_login", "label": "Fake Social-Media or Login Page"},
    {"code": "malware_download", "label": "Malware or Malicious Download"},
    {"code": "scam_landing_page", "label": "Scam Landing Page"},
    {"code": "gambling_betting", "label": "Gambling or Betting"},
    {"code": "illegal_content", "label": "Illegal Content"},
    {"code": "fraudulent_payment", "label": "Fraudulent Payment Activity"},
    {"code": "crypto_scam", "label": "Cryptocurrency Scam"},
    {"code": "other_cyber_fraud", "label": "Other Cyber-Fraud"},
    {"code": "suspicious_undetermined", "label": "Suspicious — Category Undetermined"},
    {"code": "benign_legitimate", "label": "Benign or Legitimate"},
]

DEFAULT_PAYMENT_WEIGHTS = {
    "PAY_GIFT_CARD": 35.0,
    "PAY_CRYPTO_ONLY": 30.0,
    "PAY_GATEWAY_DOMAIN_MISMATCH": 25.0,
    "PAY_ANONYMOUS_QR": 20.0,
    "PAY_SHARED_ACROSS_COMPLAINTS": 25.0,
    "PAY_MULTIPLE_UNRELATED_IDS": 15.0,
    "PAY_CONSUMER_UPI_COMMERCIAL": 20.0,
}

DEFAULT_OVERALL_WEIGHTS = {
    "confirmed_blacklist": 30.0,
    "website_inspection_signals": 25.0,
    "domain_age_and_dns": 15.0,
    "ssl_and_https_signals": 10.0,
    "payment_risk_contribution": 20.0,
    "infrastructure_and_repetition": 15.0,
}

DEFAULT_THRESHOLDS = {
    "low_max": 29.0,
    "medium_max": 59.0,
    "high_max": 79.0,
    "critical_min": 80.0,
}


def get_active_risk_config(db: Session) -> RiskRuleConfig:
    cfg = db.scalar(
        select(RiskRuleConfig)
        .where(RiskRuleConfig.is_active == True)  # noqa: E712
        .order_by(RiskRuleConfig.created_at.desc())
    )
    if cfg:
        return cfg

    cfg = RiskRuleConfig(
        version="v1.0-default",
        is_active=True,
        payment_weights=DEFAULT_PAYMENT_WEIGHTS,
        overall_weights=DEFAULT_OVERALL_WEIGHTS,
        thresholds=DEFAULT_THRESHOLDS,
        fraud_categories=DEFAULT_FRAUD_CATEGORIES,
    )
    db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg


def classify_risk_level(score: float | None, thresholds: dict) -> str:
    if score is None:
        return "insufficient_data"
    if score >= float(thresholds.get("critical_min", 80.0)):
        return "critical"
    if score > float(thresholds.get("medium_max", 59.0)):
        return "high"
    if score > float(thresholds.get("low_max", 29.0)):
        return "medium"
    return "low"
