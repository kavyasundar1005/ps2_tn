import base64
import csv
import io
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.auth import hash_password
from app.core.config import settings
from app.core.database import get_db
from app.core.migrations import run_safe_migrations
from app.main import app
from app.models.models import Complaint, MonitoringRecord, Role, User
from app.services.domain_intel import enrich_domain_intelligence
from app.services.inspector import inspect_website_for_complaint
from app.services.monitoring import run_monitoring_check

PNG_1X1_B64 = base64.b64encode(
    base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")
).decode("ascii")


def test_complete_end_to_end_investigation_workflow(tmp_path: Path):
    db_file = tmp_path / "e2e.db"
    for d, attr in [
        ("uploads", "UPLOAD_STORAGE_DIR"),
        ("evidence", "EVIDENCE_STORAGE_DIR"),
        ("reports", "REPORTS_STORAGE_DIR"),
        ("notices", "NOTICES_STORAGE_DIR"),
    ]:
        p = tmp_path / d
        p.mkdir(parents=True, exist_ok=True)
        setattr(settings, attr, str(p))
    settings.INSPECTOR_WORKER_URL = ""

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    run_safe_migrations(engine)

    db = TestingSession()
    r_off = Role(name="officer", description="Officer")
    r_adm = Role(name="admin", description="Admin")
    db.add_all([r_off, r_adm])
    db.flush()
    db.add_all([
        User(
            email="e2e@test.local",
            password_hash=hash_password("pass123"),
            full_name="Insp. E2E",
            role_id=r_off.id,
        ),
        User(
            email="admin_e2e@test.local",
            password_hash=hash_password("adm123"),
            full_name="Admin E2E",
            role_id=r_adm.id,
        ),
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
    client = TestClient(app)

    # Login
    tok = client.post("/api/v1/auth/login", json={"email": "e2e@test.local", "password": "pass123"}).json()["access_token"]
    hdrs = {"Authorization": f"Bearer {tok}"}
    adm_tok = client.post("/api/v1/auth/login", json={"email": "admin_e2e@test.local", "password": "adm123"}).json()["access_token"]
    adm_hdrs = {"Authorization": f"Bearer {adm_tok}"}

    # 1. Upload complaint -> 2. Extract indicators -> 3. Correlate complaints
    csv_data = (
        "Ack_Number,District,Amount_INR,Complaint_Details\n"
        'NCRP-E2E-01,Chennai,75000,"Fake govt portal https://parivahan-e2e-safe.in/pay requested UPI e2e@ybl and IG https://instagram.com/scam_desk_tn"\n'
        'NCRP-E2E-02,Madurai,25000,"Also paid UPI e2e@ybl on https://parivahan-e2e-safe.in/home"\n'
    ).encode("utf-8")
    up = client.post("/api/v1/uploads", headers=hdrs, files={"file": ("e2e.csv", csv_data, "text/csv")})
    assert up.status_code == 201 and up.json()["imported_count"] == 2

    complaints = client.get("/api/v1/complaints", headers=hdrs).json()
    c1 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-E2E-01")
    c2 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-E2E-02")
    assert c1["indicator_count"] >= 3
    assert c1["correlation_count"] >= 1

    # Verify independent Instagram handle extraction & linked-case PDF report
    d1 = client.get(f"/api/v1/complaints/{c1['id']}", headers=hdrs).json()
    sub_types = {i["sub_type"] for i in d1["indicators"]}
    assert "Instagram URL" in sub_types
    assert "Instagram Handle" in sub_types
    match_labels = {c["match_label"] for c in d1["correlations"]}
    assert "Repeated payment identifier" in match_labels
    linked_pdf = client.get(
        f"/api/v1/complaints/{c2['id']}/linked-case-report?indicator=e2e@ybl&match_type=Repeated+payment+identifier",
        headers=hdrs,
    )
    assert linked_pdf.status_code == 200
    assert linked_pdf.content.startswith(b"%PDF")

    # 4. Inspect website (safe fixture) & 5. Enrich domain (safe fixture)
    db = TestingSession()
    cmp1 = db.get(Complaint, c1["id"])
    insp = inspect_website_for_complaint(
        db=db,
        complaint=cmp1,
        url="https://parivahan-e2e-safe.in/pay",
        actor_name="Insp. E2E",
        dns_resolver=lambda _h: ["93.184.216.34"],
        worker_runner=lambda _u, _ips: {
            "final_url": "https://parivahan-e2e-safe.in/verify",
            "http_status": 200,
            "page_title": "e-Challan Pay",
            "visible_text": "Urgent KYC update: vehicle RC will be suspended.",
            "login_fields": ["otp"],
            "screenshot_base64": PNG_1X1_B64,
        },
    )
    assert insp.inspection_status == "successfully_inspected"

    di = enrich_domain_intelligence(
        db=db,
        domain_name="parivahan-e2e-safe.in",
        actor_name="Insp. E2E",
        dns_fn=lambda _d: {"A": ["198.51.100.55"], "AAAA": [], "MX": [], "NS": ["ns1.e2e.net"], "CNAME": []},
        ssl_fn=lambda _d: {"https_available": True, "ssl_issuer": "Test CA", "ssl_fingerprint_sha256": "ee" * 32, "ssl_error": None},
        rdap_fn=lambda _d: {"registrar": "TestReg", "domain_age_days": 3},
        ip_asn_fn=lambda _ip: {"hosting_provider": "TestHost", "asn": "AS64512"},
    )
    assert di.retrieval_status == "success"
    db.close()

    # 6. Record manual verified transaction -> 7. Run orchestrator -> 8. Risk assessment
    tx_res = client.post(
        f"/api/v1/complaints/{c1['id']}/transactions",
        headers=hdrs,
        json={
            "payment_method": "upi",
            "payment_gateway": "PhonePe Consumer",
            "identifier_value": "e2e@ybl",
            "amount_inr": 75000,
            "transaction_ref": "UTR99887766",
            "is_anonymous_transfer": False,
            "is_suspicious_payment": True,
        },
    )
    assert tx_res.status_code == 201

    orch = client.post(f"/api/v1/complaints/{c1['id']}/orchestrate", headers=hdrs)
    assert orch.status_code == 201
    assert orch.json()["risk_assessment"]["overall_score"] > 0

    # 9. Officer verification -> 10. Generate notice draft -> 11. Approve notice
    ver = client.post(
        f"/api/v1/complaints/{c1['id']}/verify",
        headers=hdrs,
        json={
            "action_type": "accept_ai",
            "decision": "confirmed_fraud",
            "final_category": "fake_government",
            "recommended_action": "Issue Section 79(3)(b) takedown notice",
            "remarks": "E2E verified",
        },
    )
    assert ver.status_code == 201

    nd = client.post(
        f"/api/v1/complaints/{c1['id']}/notices/draft",
        headers=hdrs,
        json={"recipient_type": "domain_registrar", "recipient_name": "NIXI", "target_indicators": ["parivahan-e2e-safe.in"]},
    )
    assert nd.status_code == 201
    # Officer cannot approve notice or make admin decision
    assert client.post(f"/api/v1/notices/{nd.json()['id']}/approve", headers=hdrs).status_code == 403
    assert client.post(
        f"/api/v1/complaints/{c1['id']}/admin-decision",
        headers=hdrs,
        json={"decision": "approve_release"},
    ).status_code == 403

    # Step 1 & Step 5 redesign endpoints: indicator confirm/add, risk flag agreement, send-back & admin approval
    first_link = d1["indicators"][0]["link_id"]
    assert client.patch(
        f"/api/v1/complaints/{c1['id']}/indicators/{first_link}",
        headers=hdrs,
        json={"officer_status": "confirmed"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/complaints/{c1['id']}/indicators",
        headers=hdrs,
        json={"indicator_type": "domain", "value": "manual-added-scam.in"},
    ).status_code == 201
    assert client.patch(
        f"/api/v1/complaints/{c1['id']}/risk-flags",
        headers=hdrs,
        json={"decisions": {"Payment Signals": True}},
    ).status_code == 200

    # Send back requires comment and must NOT generate a notice
    assert client.post(
        f"/api/v1/complaints/{c1['id']}/admin-decision",
        headers=adm_hdrs,
        json={"decision": "send_back", "comment": ""},
    ).status_code == 400
    assert client.post(
        f"/api/v1/complaints/{c1['id']}/admin-decision",
        headers=adm_hdrs,
        json={"decision": "send_back", "comment": "Please attach WHOIS screenshot."},
    ).status_code == 200
    assert len(client.get(f"/api/v1/complaints/{c1['id']}", headers=hdrs).json()["notices"]) == 1

    # Approve and verify auto-generation on a fresh verified case (c2)
    assert client.post(
        f"/api/v1/complaints/{c2['id']}/verify",
        headers=hdrs,
        json={
            "action_type": "accept_ai",
            "decision": "confirmed_fraud",
            "final_category": "fake_government",
            "remarks": "Verified duplicate scam site.",
            "submit_to_admin": True,
        },
    ).status_code == 201
    auto_app = client.post(
        f"/api/v1/complaints/{c2['id']}/admin-decision",
        headers=adm_hdrs,
        json={"decision": "approve_release", "comment": "Approved for draft."},
    )
    assert auto_app.status_code == 200
    auto_nid = auto_app.json()["generated_notice_id"]
    assert auto_nid is not None
    # Duplicate approval must not create a second initial notice
    client.post(
        f"/api/v1/complaints/{c2['id']}/admin-decision",
        headers=adm_hdrs,
        json={"decision": "approve_release"},
    )
    c2_detail_adm = client.get(f"/api/v1/complaints/{c2['id']}", headers=adm_hdrs).json()
    assert len(c2_detail_adm["notices"]) == 1
    assert c2_detail_adm["notices"][0]["status"] == "draft"
    draft_txt = c2_detail_adm["notices"][0]["draft_text"]
    assert "Intimation under Section 79(3)(b) of the IT Act, 2000" in draft_txt
    assert "Insp. E2E" in draft_txt
    assert "https://parivahan-e2e-safe.in/home" in draft_txt
    assert "[Requires manual completion:" in draft_txt

    # Admin edits draft -> Inspector sees updated draft -> Both can download DOCX & PDF
    edited = client.put(
        f"/api/v1/notices/{auto_nid}",
        headers=adm_hdrs,
        json={"draft_text": c2_detail_adm["notices"][0]["draft_text"] + "\n[Reviewed by Admin]"},
    )
    assert edited.status_code == 200 and edited.json()["status"] == "under_review"
    c2_detail_insp = client.get(f"/api/v1/complaints/{c2['id']}", headers=hdrs).json()
    assert "[Reviewed by Admin]" in c2_detail_insp["notices"][0]["draft_text"]
    assert client.get(f"/api/v1/notices/{auto_nid}/download?fmt=docx", headers=adm_hdrs).content.startswith(b"PK")
    assert client.get(f"/api/v1/notices/{auto_nid}/download?fmt=pdf", headers=adm_hdrs).content.startswith(b"%PDF")
    assert client.get(f"/api/v1/notices/{auto_nid}/download?fmt=docx", headers=hdrs).content.startswith(b"PK")
    assert client.get(f"/api/v1/notices/{auto_nid}/download?fmt=pdf", headers=hdrs).content.startswith(b"%PDF")

    # Approve c1 via Admin
    app_adm = client.post(
        f"/api/v1/complaints/{c1['id']}/admin-decision",
        headers=adm_hdrs,
        json={"decision": "approve_release", "comment": "Verified and approved."},
    )
    assert app_adm.status_code == 200 and app_adm.json()["admin_review_status"] == "approved"

    # Dashboard, Admin settings, and Watch list export
    dash = client.get("/api/v1/dashboard", headers=hdrs)
    assert dash.status_code == 200 and "open_cases_by_risk" in dash.json()
    assert client.post(
        "/api/v1/blacklist-sources",
        headers=adm_hdrs,
        json={"name": "CERT-In Feed", "source_type": "domain"},
    ).status_code == 201
    assert client.get("/api/v1/users", headers=adm_hdrs).status_code == 200
    assert client.get("/api/v1/audit-logs", headers=adm_hdrs).status_code == 200
    assert client.get("/api/v1/monitoring/export?fmt=csv", headers=hdrs).status_code == 200

    # 12. Generate 24-field report
    rep = client.post(
        "/api/v1/reports",
        headers=hdrs,
        json={"complaint_ids": [c1["id"]], "report_format": "csv"},
    )
    assert rep.status_code == 201
    csv_dl = client.get(f"/api/v1/reports/{rep.json()['id']}/download", headers=hdrs)
    rows = list(csv.DictReader(io.StringIO(csv_dl.content.decode("utf-8"))))
    assert rows[0]["Payment Gateway"] == "PhonePe Consumer"
    assert rows[0]["Suspicious Payment"] == "Yes"
    assert rows[0]["Fraud Type"] == "Verified: fake_government"

    # 13. Enable monitoring -> 14. Detect change -> 15. Generate alert -> 16. Acknowledge alert
    mon = client.post(
        "/api/v1/monitoring",
        headers=hdrs,
        json={"complaint_id": c1["id"], "domain_name": "parivahan-e2e-safe.in", "frequency_hours": 12},
    )
    assert mon.status_code == 201
    db = TestingSession()
    rec = db.get(MonitoringRecord, mon.json()["id"])
    ip_box = {"ip": "198.51.100.55"}
    fake_di = lambda _db, _d, _a: SimpleNamespace(hosting_ip=ip_box["ip"], asn="AS64512", ssl_fingerprint_sha256="ee" * 32, ssl_error=None, registrar="TestReg")
    fake_bl = lambda _db, _d, _a, _c: []
    run_monitoring_check(db, rec, "Insp. E2E", fake_di, fake_bl, None)
    ip_box["ip"] = "203.0.113.77"
    _, alerts = run_monitoring_check(db, rec, "Insp. E2E", fake_di, fake_bl, None)
    assert len(alerts) == 1
    al_id = alerts[0].id
    db.close()

    ack = client.post(f"/api/v1/monitoring/alerts/{al_id}/acknowledge", headers=hdrs)
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"

    engine.dispose()
    app.dependency_overrides.clear()
