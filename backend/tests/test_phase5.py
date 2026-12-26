import csv
import io
from pathlib import Path
from types import SimpleNamespace
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.auth import hash_password
from app.core.config import settings
from app.core.database import get_db
from app.core.migrations import run_safe_migrations
from app.main import app
from app.models.models import MonitoringRecord, Role, User
from app.services.monitoring import run_monitoring_check
from app.services.reports import REPORT_24_FIELDS


def _setup_phase5(tmp_path: Path):
    db_file = tmp_path / "test_phase5.db"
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
    r_view = Role(name="viewer", description="Viewer")
    db.add_all([r_off, r_adm, r_view])
    db.flush()
    db.add_all([
        User(email="officer5@test.local", password_hash=hash_password("off123"), full_name="Insp. Phase5", role_id=r_off.id),
        User(email="admin5@test.local", password_hash=hash_password("adm123"), full_name="Admin Phase5", role_id=r_adm.id),
        User(email="viewer5@test.local", password_hash=hash_password("view123"), full_name="Viewer Phase5", role_id=r_view.id),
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


def test_phase5_verification_notices_reports_and_monitoring(tmp_path: Path):
    client, SessionLocal, engine = _setup_phase5(tmp_path)
    officer_hdrs = _login(client, "officer5@test.local", "off123")
    admin_hdrs = _login(client, "admin5@test.local", "adm123")
    viewer_hdrs = _login(client, "viewer5@test.local", "view123")

    csv_data = (
        "Ack_Number,Complaint_Details\n"
        'NCRP-P5-01,"Govt e-Challan phishing https://parivahan-verify-safe.in/pay using UPI echallan@ybl"\n'
        'NCRP-P5-02,"Benign inquiry with no malicious indicators"\n'
    ).encode("utf-8")
    up = client.post("/api/v1/uploads", headers=officer_hdrs, files={"file": ("p5.csv", csv_data, "text/csv")})
    assert up.status_code == 201

    complaints = client.get("/api/v1/complaints", headers=officer_hdrs).json()
    c1 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-P5-01")
    c2 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-P5-02")

    # Run Phase 4 orchestrator on C1
    assert client.post(f"/api/v1/complaints/{c1['id']}/orchestrate", headers=officer_hdrs).status_code == 201

    # 1. Notice generation MUST fail before human verification
    pre_notice = client.post(
        f"/api/v1/complaints/{c1['id']}/notices/draft",
        headers=officer_hdrs,
        json={"recipient_type": "domain_registrar", "recipient_name": "NIXI"},
    )
    assert pre_notice.status_code == 400

    # 2. Human verification: Further examination first, then Confirmed Fraud (history preserved)
    assert client.post(
        f"/api/v1/complaints/{c1['id']}/verify",
        headers=viewer_hdrs,
        json={"action_type": "accept_ai", "decision": "confirmed_fraud", "final_category": "fake_government", "remarks": "No perms"},
    ).status_code == 403

    v1 = client.post(
        f"/api/v1/complaints/{c1['id']}/verify",
        headers=officer_hdrs,
        json={
            "action_type": "further_examination",
            "decision": "needs_more_info",
            "final_category": "suspicious_undetermined",
            "decision_reason": "Awaiting registrar confirmation",
            "remarks": "Initial review",
        },
    )
    assert v1.status_code == 201

    v2 = client.post(
        f"/api/v1/complaints/{c1['id']}/verify",
        headers=officer_hdrs,
        json={
            "action_type": "modify_classification",
            "decision": "confirmed_fraud",
            "final_category": "fake_government",
            "decision_reason": "Confirmed spoofed government portal",
            "recommended_action": "Issue Section 79(3)(b) takedown draft to registrar",
            "confirmed_red_flags": ["PAY_CONSUMER_UPI_COMMERCIAL"],
            "rejected_red_flags": ["PAY_ANONYMOUS_QR"],
            "remarks": "Verified government impersonation.",
        },
    )
    assert v2.status_code == 201
    assert v2.json()["confirmed_red_flags"] == ["PAY_CONSUMER_UPI_COMMERCIAL"]

    # Mark C2 as false positive -> notice generation must be blocked
    assert client.post(
        f"/api/v1/complaints/{c2['id']}/verify",
        headers=officer_hdrs,
        json={"action_type": "benign_false_positive", "decision": "false_positive", "final_category": "benign", "remarks": "Benign report"},
    ).status_code == 201
    assert client.post(
        f"/api/v1/complaints/{c2['id']}/notices/draft",
        headers=officer_hdrs,
        json={"recipient_type": "domain_registrar", "recipient_name": "NIXI"},
    ).status_code == 400

    # 3. Section 79(3)(b) Notice Draft v1 -> Edit v2 -> Approve -> Download PDF & DOCX
    n1 = client.post(
        f"/api/v1/complaints/{c1['id']}/notices/draft",
        headers=officer_hdrs,
        json={
            "recipient_type": "domain_registrar",
            "recipient_name": "",
            "target_indicators": ["parivahan-verify-safe.in"],
        },
    )
    assert n1.status_code == 201
    assert n1.json()["version_number"] == 1
    assert n1.json()["status"] == "draft"
    assert "[Requires manual completion:" in n1.json()["draft_text"]
    assert "Intimation under Section 79(3)(b) of the IT Act, 2000" in n1.json()["draft_text"]

    n2 = client.post(
        f"/api/v1/complaints/{c1['id']}/notices/draft",
        headers=officer_hdrs,
        json={
            "recipient_type": "domain_registrar",
            "recipient_name": "NIXI Grievance Officer",
            "target_indicators": ["parivahan-verify-safe.in"],
            "custom_text": n1.json()["draft_text"] + "\nEdited by officer.",
        },
    )
    assert n2.status_code == 201
    assert n2.json()["version_number"] == 2

    # Approve v2 (Officer blocked -> 403; Admin allowed -> 200)
    assert client.post(f"/api/v1/notices/{n2.json()['id']}/approve", headers=officer_hdrs).status_code == 403
    app_res = client.post(f"/api/v1/notices/{n2.json()['id']}/approve", headers=admin_hdrs)
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "officer_approved"

    # Download PDF & DOCX (viewer blocked)
    assert client.get(f"/api/v1/notices/{n2.json()['id']}/download?fmt=pdf", headers=viewer_hdrs).status_code == 403
    pdf_dl = client.get(f"/api/v1/notices/{n2.json()['id']}/download?fmt=pdf", headers=officer_hdrs)
    assert pdf_dl.status_code == 200
    assert pdf_dl.content.startswith(b"%PDF")
    docx_dl = client.get(f"/api/v1/notices/{n2.json()['id']}/download?fmt=docx", headers=officer_hdrs)
    assert docx_dl.status_code == 200
    assert docx_dl.content.startswith(b"PK")

    # 4. Final 24-field Consolidated Reports (PDF, DOCX, CSV, XLSX)
    for fmt in ("pdf", "docx", "csv", "xlsx"):
        rep = client.post(
            "/api/v1/reports",
            headers=officer_hdrs,
            json={"complaint_ids": [c1["id"], c2["id"]], "report_format": fmt, "report_type": "consolidated"},
        )
        assert rep.status_code == 201
        dl = client.get(f"/api/v1/reports/{rep.json()['id']}/download", headers=officer_hdrs)
        assert dl.status_code == 200
        if fmt == "csv":
            rows = list(csv.DictReader(io.StringIO(dl.content.decode("utf-8"))))
            assert len(rows) == 2
            assert list(rows[0].keys()) == REPORT_24_FIELDS
            r1 = next(r for r in rows if r["Complaint ID"] == "NCRP-P5-01")
            assert r1["Fraud Type"] == "Verified: fake_government"
            assert "confirmed_fraud" in r1["Human Verification"]
        elif fmt == "xlsx":
            wb = load_workbook(io.BytesIO(dl.content))
            ws = wb.active
            headers = [c.value for c in next(ws.iter_rows(min_row=1, max_row=1))]
            assert headers == REPORT_24_FIELDS

    # 5. Periodic Monitoring, Change Detection, Deduplication & Alert Resolution
    mon = client.post(
        "/api/v1/monitoring",
        headers=officer_hdrs,
        json={
            "complaint_id": c1["id"],
            "domain_name": "parivahan-verify-safe.in",
            "target_url": "https://parivahan-verify-safe.in/pay",
            "frequency_hours": 12,
        },
    )
    assert mon.status_code == 201
    mon_id = mon.json()["id"]

    assert client.patch(f"/api/v1/monitoring/{mon_id}", headers=officer_hdrs, json={"is_active": False}).json()["is_active"] is False
    assert client.patch(f"/api/v1/monitoring/{mon_id}", headers=officer_hdrs, json={"is_active": True}).json()["is_active"] is True

    # Simulate 3 monitoring checks with safe fixtures: baseline -> unchanged (0 alerts) -> IP & content change (2 alerts) -> repeat unchanged (0 duplicate alerts)
    db = SessionLocal()
    rec = db.get(MonitoringRecord, mon_id)

    state = {"ip": "198.51.100.10", "text": "Initial page text"}
    fake_di = lambda _db, _d, _a: SimpleNamespace(hosting_ip=state["ip"], asn="AS64500", ssl_fingerprint_sha256="fp1", ssl_error=None, registrar="RegA")
    fake_bl = lambda _db, _d, _a, _c: [SimpleNamespace(source_name="Local", outcome="not_found")]
    fake_web = lambda _db, _c, _u, _a: SimpleNamespace(inspection_status="successfully_inspected", visible_text=state["text"])

    run1, al1 = run_monitoring_check(db, rec, "Insp. Phase5", fake_di, fake_bl, fake_web)
    assert run1.status == "completed" and len(al1) == 0

    run2, al2 = run_monitoring_check(db, rec, "Insp. Phase5", fake_di, fake_bl, fake_web)
    assert run2.changes_detected is False and len(al2) == 0

    # Change IP and website content
    state["ip"] = "203.0.113.99"
    state["text"] = "Updated phishing form text"
    run3, al3 = run_monitoring_check(db, rec, "Insp. Phase5", fake_di, fake_bl, fake_web)
    assert run3.changes_detected is True
    assert {a.alert_type for a in al3} == {"ip_changed", "website_content_changed"}

    # Duplicate alert prevention if run again with same changed values
    run4, al4 = run_monitoring_check(db, rec, "Insp. Phase5", fake_di, fake_bl, fake_web)
    assert len(al4) == 0

    # Failure handling
    def boom_di(_db, _d, _a):
        raise RuntimeError("Upstream timeout")

    run_fail, al_fail = run_monitoring_check(db, rec, "Insp. Phase5", boom_di, fake_bl, fake_web)
    assert run_fail.status == "failed" and len(al_fail) == 0
    db.close()

    # Acknowledge & Resolve alert via API
    alerts = client.get("/api/v1/monitoring/alerts", headers=officer_hdrs).json()
    assert len(alerts) == 2
    al_id = alerts[0]["id"]
    ack = client.post(f"/api/v1/monitoring/alerts/{al_id}/acknowledge", headers=officer_hdrs)
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"
    res = client.post(
        f"/api/v1/monitoring/alerts/{al_id}/resolve",
        headers=officer_hdrs,
        json={"resolution_note": "Investigated IP migration."},
    )
    assert res.status_code == 200 and res.json()["status"] == "resolved"

    engine.dispose()
    app.dependency_overrides.clear()
