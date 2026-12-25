from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.auth import hash_password
from app.core.config import settings
from app.core.database import get_db
from app.core.migrations import run_safe_migrations
from app.main import app
from app.models.models import Complaint, Role, User
from app.services.orchestrator import run_investigation_orchestrator


def _setup_phase4(tmp_path: Path):
    db_file = tmp_path / "test_phase4.db"
    up_dir = tmp_path / "uploads"
    ev_dir = tmp_path / "evidence"
    up_dir.mkdir(parents=True, exist_ok=True)
    ev_dir.mkdir(parents=True, exist_ok=True)
    settings.UPLOAD_STORAGE_DIR = str(up_dir)
    settings.EVIDENCE_STORAGE_DIR = str(ev_dir)
    settings.LOCAL_LLM_URL = ""
    settings.LOCAL_LLM_MODEL = ""

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    run_safe_migrations(engine)

    db = TestingSession()
    r_adm = Role(name="admin", description="Admin")
    r_off = Role(name="officer", description="Officer")
    r_view = Role(name="viewer", description="Viewer")
    db.add_all([r_adm, r_off, r_view])
    db.flush()
    db.add_all([
        User(email="admin4@test.local", password_hash=hash_password("adm123"), full_name="Admin P4", role_id=r_adm.id),
        User(email="officer4@test.local", password_hash=hash_password("off123"), full_name="Insp. P4", role_id=r_off.id),
        User(email="viewer4@test.local", password_hash=hash_password("view123"), full_name="Viewer P4", role_id=r_view.id),
    ])
    db.commit()
    db.close()

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), TestingSession, engine


def _login(client: TestClient, email: str, pw: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_phase4_orchestration_payment_risk_config_llm_and_history(tmp_path: Path):
    client, SessionLocal, engine = _setup_phase4(tmp_path)
    admin_hdrs = _login(client, "admin4@test.local", "adm123")
    officer_hdrs = _login(client, "officer4@test.local", "off123")
    viewer_hdrs = _login(client, "viewer4@test.local", "view123")

    # Upload 3 complaints:
    # 1) Rich payment + gov impersonation + shared UPI + mismatched gateway
    # 2) Shared UPI + crypto + gift card
    # 3) Minimal complaint with insufficient payment/category data
    csv_data = (
        "Ack_Number,Complaint_Details\n"
        'NCRP-P4-01,"Ministry e-Challan portal https://parivahan-verify.in asked UPI echallan.desk@ybl and echallan2@okaxis via https://pay.swift-settle.top/tx/1 and QR code for echallan.desk@ybl"\n'
        'NCRP-P4-02,"Paid UPI echallan.desk@ybl, USDT TRC20 TQn9Y2khEsLJW1ChVWFMSMeRDow5KcbLSE and gift card voucher"\n'
        'NCRP-P4-03,"Received a suspicious message with no links or payment details"\n'
    ).encode("utf-8")

    up = client.post("/api/v1/uploads", headers=officer_hdrs, files={"file": ("p4.csv", csv_data, "text/csv")})
    assert up.status_code == 201

    complaints = client.get("/api/v1/complaints", headers=officer_hdrs).json()
    c1 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-P4-01")
    c2 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-P4-02")
    c3 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-P4-03")

    # RBAC checks
    assert client.post(f"/api/v1/complaints/{c1['id']}/orchestrate", headers=viewer_hdrs).status_code == 403
    assert client.put(
        "/api/v1/risk-config",
        headers=officer_hdrs,
        json={"version": "v2", "payment_weights": {}, "overall_weights": {}, "thresholds": {}},
    ).status_code == 403

    # 1. Orchestrate C1 (LLM unconfigured -> llm_available=False, deterministic score works)
    o1 = client.post(f"/api/v1/complaints/{c1['id']}/orchestrate", headers=officer_hdrs)
    assert o1.status_code == 201
    data1 = o1.json()
    pay1 = data1["payment_assessment"]
    risk1 = data1["risk_assessment"]

    assert {"upi", "qr_code", "payment_link"}.issubset(set(pay1["detected_modes"]))
    rule_codes1 = [rf["rule_code"] for rf in pay1["red_flags"]]
    assert "PAY_GATEWAY_DOMAIN_MISMATCH" in rule_codes1
    assert "PAY_CONSUMER_UPI_COMMERCIAL" in rule_codes1
    assert "PAY_SHARED_ACROSS_COMPLAINTS" in rule_codes1
    assert len(rule_codes1) == len(set(rule_codes1))  # No duplicate/double-counted rules
    assert pay1["payment_risk_score"] > 0

    assert risk1["fraud_type"] == "fake_government"
    assert risk1["llm_available"] is False
    assert risk1["overall_score"] > 0
    assert len(risk1["missing_information"]) >= 1
    assert risk1["provenance_breakdown"]["confirmed_information"]

    # 2. Orchestrate C2 (crypto + gift card)
    o2 = client.post(f"/api/v1/complaints/{c2['id']}/orchestrate", headers=officer_hdrs)
    assert o2.status_code == 201
    pay2 = o2.json()["payment_assessment"]
    assert {"upi", "cryptocurrency", "gift_card"}.issubset(set(pay2["detected_modes"]))
    assert any(rf["rule_code"] == "PAY_GIFT_CARD" for rf in pay2["red_flags"])
    assert any(rf["rule_code"] == "PAY_CRYPTO_ONLY" for rf in pay2["red_flags"])

    # 3. Orchestrate C3 (Insufficient Data -> payment_risk_score=None, overall_score=None, suspicious_undetermined)
    o3 = client.post(f"/api/v1/complaints/{c3['id']}/orchestrate", headers=officer_hdrs)
    assert o3.status_code == 201
    assert o3.json()["payment_assessment"]["payment_risk_score"] is None
    assert o3.json()["payment_assessment"]["risk_level"] == "insufficient_data"
    assert o3.json()["risk_assessment"]["overall_score"] is None
    assert o3.json()["risk_assessment"]["risk_level"] == "insufficient_data"
    assert o3.json()["risk_assessment"]["fraud_type"] == "suspicious_undetermined"

    # 4. Admin updates configurable weights & thresholds, then re-assesses C1 (history preserved!)
    cfg_res = client.put(
        "/api/v1/risk-config",
        headers=admin_hdrs,
        json={
            "version": "v2.0-strict",
            "payment_weights": {
                "PAY_GIFT_CARD": 40.0,
                "PAY_CRYPTO_ONLY": 35.0,
                "PAY_GATEWAY_DOMAIN_MISMATCH": 30.0,
                "PAY_ANONYMOUS_QR": 25.0,
                "PAY_SHARED_ACROSS_COMPLAINTS": 30.0,
                "PAY_MULTIPLE_UNRELATED_IDS": 20.0,
                "PAY_CONSUMER_UPI_COMMERCIAL": 25.0,
            },
            "overall_weights": {
                "confirmed_blacklist": 30.0,
                "website_inspection_signals": 25.0,
                "domain_age_and_dns": 15.0,
                "ssl_and_https_signals": 10.0,
                "payment_risk_contribution": 20.0,
                "infrastructure_and_repetition": 15.0,
            },
            "thresholds": {"low_max": 20.0, "medium_max": 50.0, "high_max": 75.0, "critical_min": 76.0},
        },
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["version"] == "v2.0-strict"

    o1_re = client.post(f"/api/v1/complaints/{c1['id']}/orchestrate", headers=officer_hdrs)
    assert o1_re.status_code == 201
    assert o1_re.json()["risk_assessment"]["config_version"] == "v2.0-strict"

    detail1 = client.get(f"/api/v1/complaints/{c1['id']}", headers=officer_hdrs).json()
    assert len(detail1["risk_assessment_history"]) == 2

    # 5. Mocked LLM valid response & invalid LLM fallback
    db = SessionLocal()
    cmp1 = db.get(Complaint, c1["id"])
    _, risk_llm_ok = run_investigation_orchestrator(
        db=db,
        complaint=cmp1,
        actor_name="Insp. P4",
        llm_caller=lambda _ctx: {
            "summary": "Contextual summary: spoofed e-Challan site with mismatched payment gateway.",
            "confidence": 0.82,
            "model": "llama3.1",
            "format": "ollama",
        },
    )
    assert risk_llm_ok.llm_available is True
    assert risk_llm_ok.llm_reported_confidence == 0.82

    _, risk_llm_bad = run_investigation_orchestrator(
        db=db,
        complaint=cmp1,
        actor_name="Insp. P4",
        llm_caller=lambda _ctx: {"invalid": "missing_summary"},
    )
    assert risk_llm_bad.llm_available is False
    assert risk_llm_bad.overall_score is not None

    db.close()
    engine.dispose()
    app.dependency_overrides.clear()
