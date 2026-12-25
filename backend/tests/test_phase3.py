import base64
import hashlib
import os
import stat
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.auth import hash_password
from app.core.config import settings
from app.core.database import get_db
from app.core.migrations import run_safe_migrations
from app.main import app
from app.models.models import Complaint, Role, UploadBatch, User
from app.services.blacklist_intel import run_blacklist_lookup
from app.services.correlation import find_complaint_correlations
from app.services.domain_intel import enrich_domain_intelligence
from app.services.inspector import inspect_website_for_complaint

# 1x1 transparent PNG fixture
PNG_1X1_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)
PNG_1X1_B64 = base64.b64encode(PNG_1X1_BYTES).decode("ascii")


def _setup_env(tmp_path: Path):
    db_file = tmp_path / "test_phase3.db"
    up_dir = tmp_path / "uploads"
    ev_dir = tmp_path / "evidence"
    up_dir.mkdir(parents=True, exist_ok=True)
    ev_dir.mkdir(parents=True, exist_ok=True)
    settings.UPLOAD_STORAGE_DIR = str(up_dir)
    settings.EVIDENCE_STORAGE_DIR = str(ev_dir)
    settings.INSPECTOR_WORKER_URL = ""
    settings.THREAT_INTEL_API_URL = ""
    settings.THREAT_INTEL_API_KEY = ""

    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    run_safe_migrations(engine)

    db = TestingSession()
    r_off = Role(name="officer", description="Officer")
    r_view = Role(name="viewer", description="Viewer")
    db.add_all([r_off, r_view])
    db.flush()
    db.add_all([
        User(email="officer3@test.local", password_hash=hash_password("off123"), full_name="Insp. Phase3", role_id=r_off.id),
        User(email="viewer3@test.local", password_hash=hash_password("view123"), full_name="Viewer Phase3", role_id=r_view.id),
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
    return TestClient(app), TestingSession, ev_dir, engine


def _login(client: TestClient, email: str, pw: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_website_inspection_security_and_outcomes_with_safe_fixtures(tmp_path: Path):
    client, SessionLocal, ev_dir, engine = _setup_env(tmp_path)
    officer_hdrs = _login(client, "officer3@test.local", "off123")
    viewer_hdrs = _login(client, "viewer3@test.local", "view123")

    # Upload a complaint with URLs
    csv_data = (
        "Ack_Number,Complaint_Details\n"
        'NCRP-P3-01,"Visited https://fixture-phish-safe.com/login and https://fixture-two-safe.com/pay"\n'
        'NCRP-P3-02,"Visited https://fixture-shared-safe.in/portal"\n'
    ).encode("utf-8")
    up = client.post("/api/v1/uploads", headers=officer_hdrs, files={"file": ("p3.csv", csv_data, "text/csv")})
    assert up.status_code == 201

    complaints = client.get("/api/v1/complaints", headers=officer_hdrs).json()
    c1 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-P3-01")
    c2 = next(c for c in complaints if c["ncrp_ack_no"] == "NCRP-P3-02")

    # 1. Unverified isolation fail-safe via API (no Docker worker running -> disabled, no host fallback)
    api_insp = client.post(
        f"/api/v1/complaints/{c1['id']}/inspect-website",
        headers=officer_hdrs,
        json={"url": "https://fixture-phish-safe.com/login"},
    )
    assert api_insp.status_code == 201
    assert api_insp.json()["inspection_status"] == "inspection_disabled_unverified_isolation"

    # RBAC: viewer cannot trigger inspection or domain enrichment
    assert client.post(
        f"/api/v1/complaints/{c1['id']}/inspect-website",
        headers=viewer_hdrs,
        json={"url": "https://fixture-phish-safe.com/login"},
    ).status_code == 403
    assert client.post(
        f"/api/v1/complaints/{c1['id']}/enrich-domain",
        headers=viewer_hdrs,
        json={"domain_name": "fixture-phish-safe.com"},
    ).status_code == 403

    # 2. Direct service tests using safe local fixtures (public IP resolver + mocked worker_runner)
    db = SessionLocal()
    cmp1 = db.get(Complaint, c1["id"])
    public_dns = lambda _h: ["93.184.216.34"]

    # 2a. Successful inspection + redirect chain + screenshot SHA-256 + 0600 perms
    ok_res = inspect_website_for_complaint(
        db=db,
        complaint=cmp1,
        url="https://fixture-phish-safe.com/login",
        actor_name="Insp. Phase3",
        dns_resolver=public_dns,
        worker_runner=lambda _u, _ips: {
            "final_url": "https://fixture-phish-safe.com/kyc",
            "http_status": 200,
            "page_title": "Urgent KYC Update",
            "redirect_chain": ["https://fixture-phish-safe.com/login", "https://fixture-phish-safe.com/kyc"],
            "visible_text": "Your account will be suspended unless you complete KYC update now.",
            "detected_forms": [{"action": "/submit", "method": "POST"}],
            "login_fields": ["password", "otp"],
            "screenshot_base64": PNG_1X1_B64,
        },
    )
    assert ok_res.inspection_status == "successfully_inspected"
    assert ok_res.screenshot_sha256 == hashlib.sha256(PNG_1X1_BYTES).hexdigest()
    assert ok_res.screenshot_evidence_id is not None
    assert len(ok_res.suspicious_claims) >= 1

    # Verify 0600 file permissions and authenticated download RBAC
    saved_files = list(ev_dir.iterdir())
    assert len(saved_files) == 1
    assert stat.S_IMODE(os.stat(saved_files[0]).st_mode) == 0o600
    assert client.get(f"/api/v1/evidence/{ok_res.screenshot_evidence_id}/download", headers=viewer_hdrs).status_code == 403
    dl = client.get(f"/api/v1/evidence/{ok_res.screenshot_evidence_id}/download", headers=officer_hdrs)
    assert dl.status_code == 200
    assert dl.content == PNG_1X1_BYTES

    # 2b. Redirect to localhost / private IP blocked (SSRF / DNS rebinding)
    ssrf_redir = inspect_website_for_complaint(
        db=db,
        complaint=cmp1,
        url="https://fixture-phish-safe.com/redir",
        actor_name="Insp. Phase3",
        dns_resolver=public_dns,
        worker_runner=lambda _u, _ips: {
            "final_url": "http://127.0.0.1:8000/api/v1/complaints",
            "redirect_chain": ["http://127.0.0.1:8000/api/v1/complaints"],
        },
    )
    assert ssrf_redir.inspection_status == "blocked_ssrf"

    # 2c. DNS rebinding / private IP direct resolution blocked
    rebind = inspect_website_for_complaint(
        db=db,
        complaint=cmp1,
        url="http://169.254.169.254/latest/meta-data/",
        actor_name="Insp. Phase3",
        dns_resolver=public_dns,
        worker_runner=lambda _u, _ips: {},
    )
    assert rebind.inspection_status == "blocked_ssrf"

    # 2d. Malformed / disallowed scheme URLs
    bad_scheme = inspect_website_for_complaint(
        db=db,
        complaint=cmp1,
        url="file:///etc/passwd",
        actor_name="Insp. Phase3",
        worker_runner=lambda _u, _ips: {},
    )
    assert bad_scheme.inspection_status == "invalid_url"

    # 2e. DNS failure
    def failing_dns(_h: str):
        raise OSError("NXDOMAIN")

    dns_fail = inspect_website_for_complaint(
        db=db,
        complaint=cmp1,
        url="https://nonexistent.example/",
        actor_name="Insp. Phase3",
        dns_resolver=failing_dns,
        worker_runner=lambda _u, _ips: {},
    )
    assert dns_fail.inspection_status == "dns_failure"

    # 2f. Timeout, CAPTCHA, access denied, download blocked
    timeout_res = inspect_website_for_complaint(
        db=db, complaint=cmp1, url="https://slow.example/", actor_name="Insp. Phase3",
        dns_resolver=public_dns,
        worker_runner=lambda _u, _ips: {"inspection_status": "timeout", "failure_reason": "Timed out after 15s"},
    )
    assert timeout_res.inspection_status == "timeout"

    captcha_res = inspect_website_for_complaint(
        db=db, complaint=cmp1, url="https://bot.example/", actor_name="Insp. Phase3",
        dns_resolver=public_dns,
        worker_runner=lambda _u, _ips: {"http_status": 403, "page_title": "Just a moment...", "visible_text": "Verify you are human CAPTCHA"},
    )
    assert captcha_res.inspection_status == "captcha_bot_protection"

    dl_blocked = inspect_website_for_complaint(
        db=db, complaint=cmp1, url="https://apk.example/app.apk", actor_name="Insp. Phase3",
        dns_resolver=public_dns,
        worker_runner=lambda _u, _ips: {"inspection_status": "download_blocked", "failure_reason": "Downloads prohibited"},
    )
    assert dl_blocked.inspection_status == "download_blocked"

    # 3. Domain, DNS, SSL, Blacklist & Infrastructure Correlation
    di1 = enrich_domain_intelligence(
        db=db,
        domain_name="fixture-phish-safe.com",
        actor_name="Insp. Phase3",
        dns_fn=lambda _d: {"A": ["198.51.100.44"], "AAAA": [], "MX": [], "NS": ["ns1.shared-host.net"], "CNAME": []},
        ssl_fn=lambda _d: {"https_available": True, "ssl_issuer": "Test CA", "ssl_fingerprint_sha256": "abcd1234" * 8, "ssl_error": None},
        rdap_fn=lambda _d: {"registrar": "Test Registrar", "domain_age_days": 5},
        ip_asn_fn=lambda _ip: {"hosting_provider": "TestHost", "asn": "AS64500"},
    )
    assert di1.retrieval_status == "success"

    di2 = enrich_domain_intelligence(
        db=db,
        domain_name="fixture-shared-safe.in",
        actor_name="Insp. Phase3",
        dns_fn=lambda _d: {"A": ["198.51.100.44"], "AAAA": [], "MX": [], "NS": ["ns1.shared-host.net"], "CNAME": []},
        ssl_fn=lambda _d: {"https_available": False, "ssl_error": "Certificate expired"},
        rdap_fn=lambda _d: {"rdap_error": "Rate limited"},
        ip_asn_fn=lambda _ip: {"hosting_provider": "TestHost", "asn": "AS64500"},
    )
    assert di2.retrieval_status == "partial"

    # Unavailable lookup when all external sources fail
    di_fail = enrich_domain_intelligence(
        db=db,
        domain_name="offline.example",
        actor_name="Insp. Phase3",
        dns_fn=lambda _d: {"A": [], "AAAA": [], "MX": [], "NS": [], "CNAME": []},
        ssl_fn=lambda _d: {"https_available": False, "ssl_error": "Timeout"},
        rdap_fn=lambda _d: {"rdap_error": "Timeout"},
        ip_asn_fn=lambda _ip: {},
    )
    assert di_fail.retrieval_status == "unavailable"

    # Missing threat-intel API credentials -> unknown / unavailable_not_configured
    bl = run_blacklist_lookup(db=db, indicator_value="fixture-phish-safe.com", actor_name="Insp. Phase3", complaint=cmp1)
    ext_bl = next(b for b in bl if b.source_scope == "authorised_external")
    assert ext_bl.outcome == "unknown"
    assert ext_bl.raw_status == "unavailable_not_configured"

    # Infrastructure correlation between c1 (fixture-phish.example) and c2 (fixture-shared.example)
    corrs = find_complaint_correlations(db, cmp1)
    infra_reasons = {c.match_reason for c in corrs if c.link_kind == "shared_infrastructure"}
    assert "shared_ip_address" in infra_reasons
    assert "shared_asn_hosting" in infra_reasons
    assert "shared_nameserver" in infra_reasons
    assert all(c.target_complaint_id == c2["id"] for c in corrs if c.link_kind == "shared_infrastructure")

    db.close()
    engine.dispose()
    app.dependency_overrides.clear()
