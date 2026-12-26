from __future__ import annotations

from sqlalchemy import Engine, inspect, text
from app.core.database import Base
from app.core.logging import logger

# Ordered additive column migrations to safely upgrade existing SQLite/PostgreSQL DBs
_COLUMN_MIGRATIONS: list[tuple[str, str, str, str]] = [
    ("2026_12_26_001_users_password_hash", "users", "password_hash", "VARCHAR(255)"),
    ("2026_12_26_002_complaints_evidence_ref", "complaints", "evidence_references", "TEXT"),
    ("2026_12_26_003_complaints_ai_status", "complaints", "ai_extraction_status", "VARCHAR(64) DEFAULT 'unavailable_not_configured' NOT NULL"),
    ("2026_12_26_004_ci_extraction_method", "complaint_indicators", "extraction_method", "VARCHAR(32) DEFAULT 'regex_pattern' NOT NULL"),
    ("2026_12_26_005_di_registrar", "domain_intelligence", "registrar", "VARCHAR(255)"),
    ("2026_12_26_006_di_creation", "domain_intelligence", "creation_date", "VARCHAR(64)"),
    ("2026_12_26_007_di_expiry", "domain_intelligence", "expiry_date", "VARCHAR(64)"),
    ("2026_12_26_008_di_status", "domain_intelligence", "domain_status", "JSON"),
    ("2026_12_26_009_di_abuse", "domain_intelligence", "abuse_contact", "VARCHAR(255)"),
    ("2026_12_26_010_di_reg_contact", "domain_intelligence", "registrar_contact", "VARCHAR(255)"),
    ("2026_12_26_011_di_dns", "domain_intelligence", "dns_records", "JSON"),
    ("2026_12_26_012_di_ips", "domain_intelligence", "resolved_ips", "JSON"),
    ("2026_12_26_013_di_provider", "domain_intelligence", "hosting_provider", "VARCHAR(255)"),
    ("2026_12_26_014_di_cdn", "domain_intelligence", "cdn_proxy_indicators", "JSON"),
    ("2026_12_26_015_di_ssl_issuer", "domain_intelligence", "ssl_issuer", "VARCHAR(255)"),
    ("2026_12_26_016_di_ssl_from", "domain_intelligence", "ssl_valid_from", "VARCHAR(64)"),
    ("2026_12_26_017_di_ssl_to", "domain_intelligence", "ssl_valid_to", "VARCHAR(64)"),
    ("2026_12_26_018_di_ssl_err", "domain_intelligence", "ssl_error", "TEXT"),
    ("2026_12_26_019_di_https", "domain_intelligence", "https_available", "BOOLEAN"),
    ("2026_12_26_020_di_ssl_fp", "domain_intelligence", "ssl_fingerprint_sha256", "VARCHAR(64)"),
    ("2026_12_26_021_di_source", "domain_intelligence", "source", "VARCHAR(255)"),
    ("2026_12_26_022_di_ret_status", "domain_intelligence", "retrieval_status", "VARCHAR(64)"),
    ("2026_12_26_023_ra_config_ver", "risk_assessments", "config_version", "VARCHAR(64)"),
    ("2026_12_26_024_ra_alt_cats", "risk_assessments", "alternative_categories", "JSON"),
    ("2026_12_26_025_ra_cls_exp", "risk_assessments", "classification_explanation", "TEXT"),
    ("2026_12_26_026_ra_overall_score", "risk_assessments", "overall_score", "FLOAT"),
    ("2026_12_26_027_ra_factors", "risk_assessments", "factor_contributions", "JSON"),
    ("2026_12_26_028_ra_pos_ind", "risk_assessments", "positive_indicators", "JSON"),
    ("2026_12_26_029_ra_neg_ind", "risk_assessments", "negative_indicators", "JSON"),
    ("2026_12_26_030_ra_missing", "risk_assessments", "missing_information", "JSON"),
    ("2026_12_26_031_ra_support", "risk_assessments", "supporting_evidence", "JSON"),
    ("2026_12_26_032_ra_rule_cert", "risk_assessments", "rule_certainty", "VARCHAR(64)"),
    ("2026_12_26_033_ra_ext_conf", "risk_assessments", "external_source_confidence", "VARCHAR(64)"),
    ("2026_12_26_034_ra_llm_conf", "risk_assessments", "llm_reported_confidence", "FLOAT"),
    ("2026_12_26_035_ra_ev_comp", "risk_assessments", "evidence_completeness", "FLOAT"),
    ("2026_12_26_036_ra_llm_avail", "risk_assessments", "llm_available", "BOOLEAN DEFAULT 0 NOT NULL"),
    ("2026_12_26_037_ra_llm_model", "risk_assessments", "llm_model", "VARCHAR(128)"),
    ("2026_12_26_038_ra_llm_fmt", "risk_assessments", "llm_format", "VARCHAR(32)"),
    ("2026_12_26_039_ra_llm_sum", "risk_assessments", "llm_summary", "TEXT"),
    ("2026_12_26_040_ra_prov", "risk_assessments", "provenance_breakdown", "JSON"),
    ("2026_12_26_041_vd_action_type", "verification_decisions", "action_type", "VARCHAR(64) DEFAULT 'accept_ai' NOT NULL"),
    ("2026_12_26_042_vd_orig_ai", "verification_decisions", "original_ai_category", "VARCHAR(64)"),
    ("2026_12_26_043_vd_reason", "verification_decisions", "decision_reason", "TEXT"),
    ("2026_12_26_044_vd_rec_action", "verification_decisions", "recommended_action", "TEXT"),
    ("2026_12_26_045_vd_conf_rf", "verification_decisions", "confirmed_red_flags", "JSON DEFAULT '[]' NOT NULL"),
    ("2026_12_26_046_vd_rej_rf", "verification_decisions", "rejected_red_flags", "JSON DEFAULT '[]' NOT NULL"),
    ("2026_12_26_047_vd_ev_refs", "verification_decisions", "evidence_references", "JSON DEFAULT '[]' NOT NULL"),
    ("2026_12_26_048_mr_domain", "monitoring_records", "domain_name", "VARCHAR(255)"),
    ("2026_12_26_049_mr_freq", "monitoring_records", "frequency_hours", "INTEGER DEFAULT 24 NOT NULL"),
    ("2026_12_26_050_mr_snap", "monitoring_records", "last_snapshot", "JSON"),
    ("2026_12_26_051_mr_status", "monitoring_records", "last_status", "VARCHAR(64)"),
    ("2026_12_26_052_mr_err", "monitoring_records", "last_error", "TEXT"),
    ("2026_12_26_053_mr_creator", "monitoring_records", "created_by_name", "VARCHAR(255)"),
    ("2026_12_26_054_mr_created", "monitoring_records", "created_at", "TIMESTAMP"),
    ("2026_12_26_055_ma_prev", "monitoring_alerts", "previous_value", "TEXT"),
    ("2026_12_26_056_ma_curr", "monitoring_alerts", "current_value", "TEXT"),
    ("2026_12_26_057_ma_read", "monitoring_alerts", "is_read", "BOOLEAN DEFAULT 0 NOT NULL"),
    ("2026_12_26_058_ma_status", "monitoring_alerts", "status", "VARCHAR(32) DEFAULT 'open' NOT NULL"),
    ("2026_12_26_059_ma_ack_by", "monitoring_alerts", "acknowledged_by_name", "VARCHAR(255)"),
    ("2026_12_26_060_ma_ack_at", "monitoring_alerts", "acknowledged_at", "TIMESTAMP"),
    ("2026_12_26_061_ma_res_by", "monitoring_alerts", "resolved_by_name", "VARCHAR(255)"),
    ("2026_12_26_062_ma_res_at", "monitoring_alerts", "resolved_at", "TIMESTAMP"),
    ("2026_12_26_063_ma_res_note", "monitoring_alerts", "resolution_note", "TEXT"),
    ("2026_12_26_064_gr_title", "generated_reports", "title", "VARCHAR(255)"),
    ("2026_12_26_065_gr_count", "generated_reports", "complaint_count", "INTEGER DEFAULT 1 NOT NULL"),
    ("2026_12_26_066_gr_creator", "generated_reports", "created_by_name", "VARCHAR(255)"),
    ("2026_12_26_067_ub_headers", "upload_batches", "detected_headers", "JSON"),
    ("2026_12_26_068_ub_mapped", "upload_batches", "mapped_columns", "JSON"),
    ("2026_12_26_069_cmp_admin_status", "complaints", "admin_review_status", "VARCHAR(32)"),
    ("2026_12_26_070_cmp_admin_comment", "complaints", "admin_comment", "TEXT"),
    ("2026_12_26_071_cmp_admin_by", "complaints", "admin_reviewed_by", "VARCHAR(255)"),
    ("2026_12_26_072_cmp_admin_at", "complaints", "admin_reviewed_at", "TIMESTAMP"),
    ("2026_12_26_073_ci_officer_status", "complaint_indicators", "officer_status", "VARCHAR(32) DEFAULT 'unreviewed' NOT NULL"),
    ("2026_12_26_074_rc_warn_pts", "risk_rule_configs", "warning_sign_points", "JSON"),
    ("2026_12_26_075_rc_pay_ind", "risk_rule_configs", "payment_indicators", "JSON"),
    ("2026_12_26_076_ra_officer_flags", "risk_assessments", "officer_flag_decisions", "JSON"),
]


def run_safe_migrations(engine: Engine) -> None:
    """Create missing tables and safely add new nullable/defaulted columns without dropping data."""
    Base.metadata.create_all(bind=engine)

    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                "version VARCHAR(128) PRIMARY KEY, "
                "applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP NOT NULL)"
            )
        )
        applied = {
            row[0]
            for row in conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        }

        inspector = inspect(conn)
        existing_tables = set(inspector.get_table_names())

        for version, table_name, col_name, col_ddl in _COLUMN_MIGRATIONS:
            if version in applied:
                continue
            if table_name in existing_tables:
                existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
                if col_name not in existing_cols:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}"))
                    logger.info("Applied migration %s: added %s.%s", version, table_name, col_name)
            conn.execute(
                text("INSERT INTO schema_migrations (version) VALUES (:v)"),
                {"v": version},
            )
