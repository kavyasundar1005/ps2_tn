import io
from pathlib import Path
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.core.auth import hash_password
from app.core.config import settings
from app.core.database import get_db
from app.core.migrations import run_safe_migrations
from app.main import app
from app.models.models import Role, User


def _make_test_client(tmp_path: Path):
    db_file = tmp_path / "test_phase21.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    settings.UPLOAD_STORAGE_DIR = str(upload_dir)

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    run_safe_migrations(engine)

    # Seed roles and users
    db = TestingSession()
    r_off = Role(name="officer", description="Officer")
    r_view = Role(name="viewer", description="Viewer")
    db.add_all([r_off, r_view])
    db.flush()
    db.add_all([
        User(
            email="officer@test.local",
            password_hash=hash_password("officerpass"),
            full_name="Insp. Test Officer",
            role_id=r_off.id,
        ),
        User(
            email="viewer@test.local",
            password_hash=hash_password("viewerpass"),
            full_name="Test Viewer",
            role_id=r_view.id,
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
    return TestClient(app), db_file, upload_dir, engine


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_auth_rbac_and_invalid_upload_cleanup(tmp_path: Path):
    client, _, upload_dir, _ = _make_test_client(tmp_path)

    # Health is public
    assert client.get("/health").status_code == 200

    # Protected endpoints reject unauthenticated requests
    assert client.get("/api/v1/complaints").status_code == 401
    assert client.post("/api/v1/intelligence", json={}).status_code == 401

    viewer_hdrs = _login_headers(client, "viewer@test.local", "viewerpass")
    officer_hdrs = _login_headers(client, "officer@test.local", "officerpass")

    # Viewer can read, but cannot upload, verify, or write intelligence
    assert client.get("/api/v1/complaints", headers=viewer_hdrs).status_code == 200
    assert (
        client.post(
            "/api/v1/intelligence",
            headers=viewer_hdrs,
            json={
                "indicator_type": "domain",
                "normalized_value": "bad.in",
                "status": "blacklisted",
                "source": "Test",
            },
        ).status_code
        == 403
    )

    # Invalid upload (missing mandatory columns) must NOT leave orphaned files on disk
    bad_csv = b"District,Amount\nChennai,500\n"
    bad_res = client.post(
        "/api/v1/uploads",
        headers=officer_hdrs,
        files={"file": ("bad_headers.csv", bad_csv, "text/csv")},
    )
    assert bad_res.status_code == 400
    assert list(upload_dir.iterdir()) == []

    # Invalid file format cleanup
    bad_fmt = client.post(
        "/api/v1/uploads",
        headers=officer_hdrs,
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_fmt.status_code == 400
    assert list(upload_dir.iterdir()) == []

    app.dependency_overrides.clear()


def test_extraction_correlation_intel_links_and_evidence(tmp_path: Path):
    client, db_file, _, engine = _make_test_client(tmp_path)
    officer_hdrs = _login_headers(client, "officer@test.local", "officerpass")

    # 1. Create and retrieve LocalIntelligenceRecord
    r1 = client.post(
        "/api/v1/intelligence",
        headers=officer_hdrs,
        json={
            "indicator_type": "domain",
            "normalized_value": "parivahan.gov.in",
            "status": "whitelisted_benign",
            "source": "Gov Registry",
            "reference": "GOV-01",
            "reason": "Official portal",
        },
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/v1/intelligence",
        headers=officer_hdrs,
        json={
            "indicator_type": "domain",
            "normalized_value": "alphaquant.vip",
            "status": "blacklisted",
            "source": "TN Watchlist",
            "reference": "WL-09",
            "reason": "Confirmed scam",
        },
    )
    assert r2.status_code == 201
    assert len(client.get("/api/v1/intelligence", headers=officer_hdrs).json()) == 2

    # 2. Upload CSV testing scheme-less TG/WA, email/domain dedup, unrelated domains, and evidence refs
    csv_data = (
        "Ack_Number,District,Amount_INR,Complaint_Details,Suspect_Details,Suspect_Website,Evidence_Ref\n"
        'NCRP-101,Chennai,50000,"Visited https://parivahan-echallan-verify.in/pay, paid UPI echallan.desk@ybl, TG t.me/ParivahanScam","WA wa.me/919840122319 email help@scammail.in",https://alphaquant.vip,EVD-101\n'
        'NCRP-102,Coimbatore,12000,"Paid UPI echallan.desk@ybl on https://alphaquant.top","Domain india-post.in",,EVD-102\n'
        'NCRP-103,Madurai,8000,"Visited https://indianews.com/news",,,\n'
    ).encode("utf-8")

    up_res = client.post(
        "/api/v1/uploads",
        headers=officer_hdrs,
        files={"file": ("phase21.csv", csv_data, "text/csv")},
    )
    assert up_res.status_code == 201
    batch = up_res.json()
    assert batch["imported_count"] == 3

    # Verify chunked integrity check
    integ = client.get(f"/api/v1/uploads/{batch['id']}/verify-integrity", headers=officer_hdrs)
    assert integ.status_code == 200
    assert integ.json()["integrity_valid"] is True

    complaints = client.get("/api/v1/complaints", headers=officer_hdrs).json()
    c1 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-101")
    c2 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-102")
    c3 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-103")

    detail1 = client.get(f"/api/v1/complaints/{c1['id']}", headers=officer_hdrs).json()
    assert detail1["evidence_references"] == "EVD-101"

    # Email domain 'scammail.in' must NOT be duplicated as standalone domain
    domains_1 = {i["normalized_value"] for i in detail1["indicators"] if i["indicator_type"] == "domain"}
    emails_1 = {i["normalized_value"] for i in detail1["indicators"] if i["indicator_type"] == "email"}
    assert "help@scammail.in" in emails_1
    assert "scammail.in" not in domains_1

    # Scheme-less Telegram and WhatsApp links extracted
    tg_vals = {i["normalized_value"] for i in detail1["indicators"] if i["indicator_type"] == "telegram"}
    wa_vals = {i["normalized_value"] for i in detail1["indicators"] if i["indicator_type"] == "whatsapp"}
    assert "https://t.me/parivahanscam" in tg_vals
    assert "https://wa.me/919840122319" in wa_vals

    # Intelligence link vs Complaint link separation
    intel_links = [c for c in detail1["correlations"] if c["link_kind"] == "intelligence_record"]
    cmp_links = [c for c in detail1["correlations"] if c["link_kind"] == "complaint"]
    assert len(intel_links) >= 1
    assert all(il["target_complaint_id"] is None for il in intel_links)
    assert any(cl["target_complaint_id"] == c2["id"] for cl in cmp_links)

    # Unrelated domains 'india-post.in' and 'indianews.com' must NOT be correlated
    detail3 = client.get(f"/api/v1/complaints/{c3['id']}", headers=officer_hdrs).json()
    assert detail3["correlations"] == []

    # Officer verification works
    ver = client.post(
        f"/api/v1/complaints/{c1['id']}/verify",
        headers=officer_hdrs,
        json={
            "decision": "confirmed_fraud",
            "final_category": "fake_government",
            "remarks": "Verified government impersonation.",
        },
    )
    assert ver.status_code == 201

    engine.dispose()
    app.dependency_overrides.clear()


def test_existing_database_migration_preserves_data(tmp_path: Path):
    db_file = tmp_path / "legacy.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})

    # Simulate an older Phase 2 database missing new columns
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE roles (id VARCHAR(36) PRIMARY KEY, name VARCHAR(50) UNIQUE NOT NULL, description VARCHAR(255))"))
        conn.execute(text("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY, email VARCHAR(255) UNIQUE NOT NULL, full_name VARCHAR(255) NOT NULL, designation VARCHAR(120), role_id VARCHAR(36) NOT NULL, is_active BOOLEAN NOT NULL, created_at TIMESTAMP NOT NULL)"))
        conn.execute(text("CREATE TABLE upload_batches (id VARCHAR(36) PRIMARY KEY, uploaded_by_id VARCHAR(36), original_filename VARCHAR(255) NOT NULL, stored_file_path VARCHAR(512) NOT NULL, file_hash_sha256 VARCHAR(64) NOT NULL, file_type VARCHAR(16) NOT NULL, file_size_bytes INTEGER NOT NULL, total_rows INTEGER NOT NULL, imported_count INTEGER NOT NULL, invalid_count INTEGER NOT NULL, duplicate_count INTEGER NOT NULL, processing_status VARCHAR(32) NOT NULL, error_details JSON NOT NULL, created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP NOT NULL)"))
        conn.execute(text("CREATE TABLE complaints (id VARCHAR(36) PRIMARY KEY, ncrp_ack_no VARCHAR(120) UNIQUE NOT NULL, complaint_date VARCHAR(64), state_district VARCHAR(255), jurisdiction_details VARCHAR(255), reported_category VARCHAR(255), amount_lost_inr NUMERIC(14,2), narrative_text TEXT NOT NULL, crime_additional_info TEXT, suspect_details TEXT, raw_row_json JSON NOT NULL, upload_batch_id VARCHAR(36) NOT NULL, processing_status VARCHAR(32) NOT NULL, created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP NOT NULL)"))
        conn.execute(text("INSERT INTO upload_batches VALUES ('b1', NULL, 'old.csv', '/tmp/old.csv', 'abc', 'csv', 10, 1, 1, 0, 0, 'parsed', '[]', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))
        conn.execute(text("INSERT INTO complaints (id, ncrp_ack_no, narrative_text, raw_row_json, upload_batch_id, processing_status, created_at, updated_at) VALUES ('c-old', 'NCRP-LEGACY-1', 'Legacy complaint text', '{}', 'b1', 'ready_for_review', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"))

    run_safe_migrations(engine)

    insp = inspect(engine)
    cmp_cols = {c["name"] for c in insp.get_columns("complaints")}
    usr_cols = {c["name"] for c in insp.get_columns("users")}
    assert "evidence_references" in cmp_cols
    assert "ai_extraction_status" in cmp_cols
    assert "password_hash" in usr_cols

    with engine.connect() as conn:
        row = conn.execute(text("SELECT ncrp_ack_no, narrative_text FROM complaints WHERE id='c-old'")).fetchone()
        assert row is not None
        assert row[0] == "NCRP-LEGACY-1"
    engine.dispose()


def test_xlsx_upload(tmp_path: Path):
    client, _, _, engine = _make_test_client(tmp_path)
    officer_hdrs = _login_headers(client, "officer@test.local", "officerpass")

    wb = Workbook()
    ws = wb.active
    ws.append(["Ack_Number", "Incident_Details", "District", "Amount_INR"])
    ws.append(["NCRP-XLSX-01", "Telegram t.me/ScamDesk1 and https://fake-bank-kyc.co.in", "Trichy", 25000])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    res = client.post(
        "/api/v1/uploads",
        headers=officer_hdrs,
        files={
            "file": (
                "ncrp_test.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert res.status_code == 201
    assert res.json()["imported_count"] == 1
    engine.dispose()
    app.dependency_overrides.clear()
