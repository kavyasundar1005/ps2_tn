from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.models import (
    AuditLog,
    Complaint,
    ComplaintIndicator,
    Domain,
    DomainIntelligence,
    EvidenceItem,
    Section79Notice,
    UploadBatch,
    User,
    VerificationDecision,
    WebsiteInspection,
)

_SOCIAL_HOSTS: Dict[str, str] = {
    "instagram.com": "Instagram (Meta Platforms)",
    "www.instagram.com": "Instagram (Meta Platforms)",
    "facebook.com": "Facebook (Meta Platforms)",
    "www.facebook.com": "Facebook (Meta Platforms)",
    "fb.com": "Facebook (Meta Platforms)",
    "t.me": "Telegram",
    "telegram.me": "Telegram",
    "wa.me": "WhatsApp",
    "api.whatsapp.com": "WhatsApp",
    "chat.whatsapp.com": "WhatsApp",
    "x.com": "X (Twitter)",
    "twitter.com": "X (Twitter)",
    "youtube.com": "YouTube (Google LLC)",
}


def _extract_handle_from_url(url: str) -> Optional[str]:
    """Extract a clean @handle or phone identifier from a social/messaging URL."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = parsed.path.strip("/")
        if not path:
            return None
        first_seg = path.split("/")[0]
        if host in ("wa.me", "api.whatsapp.com"):
            digits = re.sub(r"\D", "", first_seg)
            return f"+{digits}" if digits else first_seg
        if host in ("instagram.com", "www.instagram.com", "facebook.com", "www.facebook.com", "t.me", "telegram.me", "x.com", "twitter.com"):
            if first_seg.lower() in ("p", "reel", "share", "watch", "groups", "pages", "joinchat"):
                return None
            return f"@{first_seg.lstrip('@')}"
    except Exception:
        return None
    return None


def _parse_officer_profile(
    db: Session,
    latest_ver: VerificationDecision,
    fallback_actor_id: Optional[str],
    fallback_actor_name: str,
) -> Dict[str, Any]:
    """Resolve actual assigned Inspector details, never treating a generic role label as a rank."""
    officer_id = latest_ver.officer_id or fallback_actor_id
    officer_user = db.get(User, officer_id) if officer_id else None
    officer_name = officer_user.full_name if officer_user else (latest_ver.officer_name or fallback_actor_name)

    raw_desig = (officer_user.designation or "").strip() if officer_user else ""
    parsed_dept = ""
    verified_desig: Optional[str] = None

    if "•" in raw_desig:
        parts = [p.strip() for p in raw_desig.split("•", 1)]
        parsed_dept = parts[0] if parts[0] else ""
        role_part = parts[1].lower() if len(parts) > 1 else ""
        if role_part and role_part not in ("officer", "admin", "viewer", "user"):
            verified_desig = parts[1]
    elif raw_desig and raw_desig.lower() not in ("officer", "admin", "viewer", "user"):
        verified_desig = raw_desig

    dept = settings.NOTICE_DEPARTMENT_NAME.strip() or parsed_dept or "Cyber Crime Wing"
    return {
        "officer_name": officer_name,
        "designation": verified_desig,
        "department": dept,
    }


def _collect_notice_context(
    db: Session,
    complaint: Complaint,
    latest_ver: VerificationDecision,
    recipient_name: str,
    target_indicators: List[str],
    actor_id: Optional[str],
    actor_name: str,
    statutory_grounds: Optional[str] = None,
) -> Dict[str, Any]:
    cmp_loaded = db.scalar(
        select(Complaint)
        .options(joinedload(Complaint.indicator_links).joinedload(ComplaintIndicator.indicator))
        .where(Complaint.id == complaint.id)
    ) or complaint

    inspections = db.scalars(
        select(WebsiteInspection)
        .where(WebsiteInspection.complaint_id == complaint.id)
        .order_by(WebsiteInspection.inspected_at.desc())
    ).all()

    website_urls: List[str] = []
    social_urls: List[str] = []
    handles: List[str] = []
    domains: List[str] = []
    detected_platforms: List[str] = []

    def _add_unique(lst: List[str], val: str) -> None:
        v = val.strip()
        if v and v not in lst:
            lst.append(v)

    for w in inspections:
        for u in (w.final_url, w.original_url):
            if not u:
                continue
            host = (urlparse(u).hostname or "").lower()
            if host in _SOCIAL_HOSTS:
                _add_unique(social_urls, u)
                _add_unique(detected_platforms, _SOCIAL_HOSTS[host])
                h = _extract_handle_from_url(u)
                if h:
                    _add_unique(handles, h)
            else:
                _add_unique(website_urls, u)

    for lnk in cmp_loaded.indicator_links:
        ind = lnk.indicator
        if not ind:
            continue
        itype = ind.indicator_type
        raw = ind.raw_value.strip()
        norm = ind.normalized_value.strip()

        if itype == "url":
            host = (urlparse(raw).hostname or "").lower()
            if host in _SOCIAL_HOSTS:
                _add_unique(social_urls, raw)
                _add_unique(detected_platforms, _SOCIAL_HOSTS[host])
                h = _extract_handle_from_url(raw)
                if h:
                    _add_unique(handles, h)
            else:
                _add_unique(website_urls, raw)
        elif itype == "domain":
            if norm not in _SOCIAL_HOSTS:
                _add_unique(domains, norm)
        elif itype in ("social_media", "telegram", "whatsapp"):
            if itype == "telegram":
                _add_unique(detected_platforms, "Telegram")
            elif itype == "whatsapp":
                _add_unique(detected_platforms, "WhatsApp")

            if raw.lower().startswith("http"):
                _add_unique(social_urls, raw)
                host = (urlparse(raw).hostname or "").lower()
                if host in _SOCIAL_HOSTS:
                    _add_unique(detected_platforms, _SOCIAL_HOSTS[host])
                h = _extract_handle_from_url(raw)
                if h:
                    _add_unique(handles, h)
            else:
                clean_h = norm.split(":", 1)[-1] if ":" in norm else raw
                if itype in ("telegram", "social_media") and not clean_h.startswith("@"):
                    clean_h = f"@{clean_h}"
                _add_unique(handles, clean_h)

    for t in target_indicators:
        if not t:
            continue
        if t.lower().startswith("http"):
            host = (urlparse(t).hostname or "").lower()
            if host in _SOCIAL_HOSTS:
                _add_unique(social_urls, t)
            else:
                _add_unique(website_urls, t)
        elif t not in _SOCIAL_HOSTS:
            _add_unique(domains, t)

    if not website_urls and domains:
        website_urls = [f"https://{d}" for d in domains]

    # Platform & Grievance contact from verified domain intel if not manually supplied
    platform_name = recipient_name.strip() if recipient_name and recipient_name.strip() else ""
    grievance_contact: Optional[str] = None
    if domains:
        dom_obj = db.scalar(select(Domain).where(Domain.domain_name == domains[0]))
        if dom_obj:
            di = db.scalar(
                select(DomainIntelligence)
                .where(DomainIntelligence.domain_id == dom_obj.id)
                .order_by(DomainIntelligence.fetched_at.desc())
            )
            if di:
                if not platform_name and di.registrar:
                    platform_name = di.registrar
                contacts = [c for c in (di.abuse_contact, di.registrar_contact) if c]
                if contacts:
                    grievance_contact = "; ".join(contacts)

    if not platform_name and detected_platforms:
        platform_name = ", ".join(detected_platforms)

    # Inspection timestamp: prefer successful inspection
    succ_insp = next((w for w in inspections if w.inspection_status == "successfully_inspected"), None)
    if succ_insp and succ_insp.inspected_at:
        observed_ts = succ_insp.inspected_at.strftime("%d %B %Y, %H:%M UTC")
    elif inspections and inspections[0].inspected_at:
        observed_ts = f"{inspections[0].inspected_at.strftime('%d %B %Y, %H:%M UTC')} (Recorded via intake / pending live capture)"
    elif complaint.complaint_date:
        observed_ts = complaint.complaint_date
    else:
        observed_ts = "Not recorded"

    # Evidence items linked to complaint or its upload batch
    ev_rows_raw = db.scalars(
        select(EvidenceItem).where(EvidenceItem.complaint_id == complaint.id)
    ).all()
    evidence_rows: List[Dict[str, str]] = [
        {
            "type": e.evidence_type.replace("_", " ").title(),
            "filename": e.original_filename,
            "sha256": f"{e.sha256_hash[:16]}...",
        }
        for e in ev_rows_raw
    ]
    if complaint.upload_batch_id:
        batch = db.get(UploadBatch, complaint.upload_batch_id)
        if batch:
            evidence_rows.append(
                {
                    "type": "NCRP Intake Record",
                    "filename": batch.original_filename,
                    "sha256": f"{batch.file_hash_sha256[:16]}...",
                }
            )

    officer = _parse_officer_profile(db, latest_ver, actor_id, actor_name)
    comm_mode = settings.NOTICE_COMMUNICATION_MODE.strip()
    official_email = settings.NOTICE_OFFICIAL_EMAIL.strip()
    grounds_str = statutory_grounds.strip() if statutory_grounds and statutory_grounds.strip() else ""

    missing_essential: List[str] = []
    if not platform_name:
        missing_essential.append("Intermediary / Platform Name")
    if not grounds_str:
        missing_essential.append("Statutory Grounds (requires authorised legal review)")
    if not officer["designation"]:
        missing_essential.append("Authorised Officer Rank / Designation")
    if not official_email:
        missing_essential.append("Official Confirmation Email / Portal")

    return {
        "ref_no": complaint.ncrp_ack_no,
        "date_str": datetime.now(timezone.utc).strftime("%d %B %Y"),
        "mode": comm_mode,
        "platform_name": platform_name or "[Requires manual completion: Intermediary / Platform Entity]",
        "grievance_contact": grievance_contact,
        "website_urls": website_urls,
        "social_urls": social_urls,
        "handles": handles,
        "observed_ts": observed_ts,
        "statutory_grounds": grounds_str or "[Requires manual completion: Specific statutory provision]",
        "official_email": official_email or "[Requires manual completion: Official Email / Portal]",
        "officer_name": officer["officer_name"],
        "officer_designation": officer["designation"] or "[Requires manual completion: Authorised Rank / Designation]",
        "department": officer["department"],
        "evidence_rows": evidence_rows,
        "missing_essential": missing_essential,
        "resolved_targets": website_urls or social_urls or domains,
    }


def _render_notice_text(ctx: Dict[str, Any]) -> str:
    """Render clean, structured Section 79(3)(b) notice text matching the formal layout."""
    lines: List[str] = [
        f"Ref. No.: {ctx['ref_no']}",
        f"Date: {ctx['date_str']}",
    ]
    if ctx["mode"]:
        lines.append(f"Mode: {ctx['mode']}")

    lines.extend([
        "",
        "To,",
        "The Grievance Officer / Nodal Officer,",
        ctx["platform_name"],
    ])
    if ctx["grievance_contact"]:
        lines.append(ctx["grievance_contact"])

    lines.extend([
        "",
        "Subject: Intimation under Section 79(3)(b) of the IT Act, 2000 read with Rule 3(1)(d) of the IT Rules, 2021 — Removal/Disabling of Access to Identified URLs",
        "",
        "Sir/Madam,",
        "",
        f"1. Authority & Jurisdiction: I, {ctx['officer_name']}, {ctx['officer_designation']}, am duly authorized to issue this intimation on behalf of {ctx['department']} under Section 79(3)(b) of the IT Act, 2000 read with Rule 3(1)(d) of the IT Rules, 2021 (as amended in 2025).",
        "",
        "2. Identified Content: Specific material hosted on or accessible through your computer resource has been flagged for alleged unlawful activity:",
    ])

    if ctx["website_urls"]:
        lines.append(f"   - Website URL(s): {', '.join(ctx['website_urls'])}")
    if ctx["social_urls"]:
        lines.append(f"   - Social Media / Messaging URL(s): {', '.join(ctx['social_urls'])}")
    if ctx["handles"]:
        lines.append(f"   - Account / Handle(s): {', '.join(ctx['handles'])}")
    if not ctx["website_urls"] and not ctx["social_urls"] and not ctx["handles"]:
        lines.append("   - URL / Communication Link: [Requires manual completion: No URL or handle recorded]")
    lines.append(f"   - Date/Time Observed: {ctx['observed_ts']}")

    lines.extend([
        "",
        f"3. Statutory Grounds: The identified material allegedly contravenes {ctx['statutory_grounds']}, warranting consideration of removal or disabling of access.",
        "",
        "4. Direction: Pursuant to the applicable legal provisions, please remove or disable access to the specific URL(s) listed above within the applicable timeline, while preserving relevant logs and evidence without tampering.",
        "",
        f"5. Confirmation: Please submit a compliance confirmation with reference number {ctx['ref_no']} to {ctx['official_email']}.",
        "",
        "Yours faithfully,",
        "",
        "[Signature]",
        ctx["officer_name"],
        ctx["officer_designation"],
        ctx["department"],
    ])
    return "\n".join(lines)


def _write_notice_files(
    notice_id: str,
    version_num: int,
    draft_text: str,
    status: str,
    department: str = "Cyber Crime Wing",
    evidence_rows: Optional[List[Dict[str, str]]] = None,
) -> tuple[str, str, str]:
    """Render formal government-notice DOCX (python-docx) and PDF (reportlab) consistently."""
    settings.ensure_storage_dirs()
    out_dir = Path(settings.NOTICES_STORAGE_DIR)
    try:
        out_dir.chmod(0o700)
    except OSError:
        pass

    is_approved = status == "officer_approved"
    watermark = (
        "APPROVED FOR AUTHORISED ISSUANCE"
        if is_approved
        else "DRAFT – SUBJECT TO AUTHORISED REVIEW"
    )
    lines = draft_text.splitlines()
    bold_prefixes = (
        "Ref. No.:",
        "Date:",
        "Mode:",
        "To,",
        "Subject:",
        "1. Authority & Jurisdiction:",
        "2. Identified Content:",
        "3. Statutory Grounds:",
        "4. Direction:",
        "5. Confirmation:",
    )

    # 1. Formal Editable DOCX (python-docx)
    docx_path = out_dir / f"sec79_{notice_id[:8]}_v{version_num}.docx"
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.8)
        section.bottom_margin = Inches(0.8)
        section.left_margin = Inches(0.9)
        section.right_margin = Inches(0.9)

    dept_p = doc.add_paragraph()
    dept_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    dept_p.paragraph_format.space_after = Pt(2)
    dr = dept_p.add_run(department.upper())
    dr.bold = True
    dr.font.size = Pt(12)

    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_p.paragraph_format.space_after = Pt(4)
    tr = title_p.add_run("INTIMATION UNDER SECTION 79(3)(b) OF THE INFORMATION TECHNOLOGY ACT, 2000")
    tr.bold = True
    tr.font.size = Pt(10.5)

    wm_p = doc.add_paragraph()
    wm_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    wm_p.paragraph_format.space_after = Pt(10)
    wr = wm_p.add_run(watermark)
    wr.bold = True
    wr.font.size = Pt(9.5)
    wr.font.color.rgb = RGBColor(0x9A, 0x34, 0x12) if not is_approved else RGBColor(0x06, 0x5F, 0x46)

    for raw_line in lines:
        line = raw_line.rstrip()
        if not line:
            continue
        stripped = line.lstrip()
        if stripped.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            content = stripped[2:]
            if ":" in content:
                lbl, rest = content.split(":", 1)
                r1 = p.add_run(f"{lbl}:")
                r1.bold = True
                r1.font.size = Pt(10)
                r2 = p.add_run(rest)
                r2.font.size = Pt(10)
            else:
                r1 = p.add_run(content)
                r1.font.size = Pt(10)
            continue

        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(5)
        matched_prefix = next((pref for pref in bold_prefixes if line.startswith(pref)), None)
        if matched_prefix:
            r1 = p.add_run(matched_prefix)
            r1.bold = True
            r1.font.size = Pt(10)
            rest = line[len(matched_prefix):]
            if rest:
                r2 = p.add_run(rest)
                r2.font.size = Pt(10)
        else:
            r1 = p.add_run(line)
            r1.font.size = Pt(10)

    if evidence_rows:
        ev_h = doc.add_paragraph()
        ev_h.paragraph_format.space_before = Pt(8)
        ev_h.paragraph_format.space_after = Pt(4)
        ehr = ev_h.add_run("Supporting Evidence Summary")
        ehr.bold = True
        ehr.font.size = Pt(10)

        tbl = doc.add_table(rows=1, cols=3)
        tbl.style = "Table Grid"
        hdr_cells = tbl.rows[0].cells
        hdr_cells[0].text = "Evidence Type"
        hdr_cells[1].text = "File / Reference"
        hdr_cells[2].text = "SHA-256 Digest"
        for ev in evidence_rows:
            row_cells = tbl.add_row().cells
            row_cells[0].text = ev["type"]
            row_cells[1].text = ev["filename"]
            row_cells[2].text = ev["sha256"]

    doc.save(str(docx_path))

    # 2. Formal PDF (reportlab) with page numbers & clean tables
    pdf_path = out_dir / f"sec79_{notice_id[:8]}_v{version_num}.pdf"

    def _draw_page_chrome(canvas: Any, doc_obj: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#5c6370"))
        canvas.drawString(0.9 * inch, 0.45 * inch, watermark)
        canvas.drawRightString(A4[0] - 0.9 * inch, 0.45 * inch, f"Page {doc_obj.page}")
        canvas.restoreState()

    pdf_doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=0.9 * inch,
        rightMargin=0.9 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = getSampleStyleSheet()
    dept_style = ParagraphStyle(
        "DeptHead",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        alignment=1,
        spaceAfter=2,
    )
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        alignment=1,
        spaceAfter=4,
    )
    wm_style = ParagraphStyle(
        "WatermarkBanner",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        alignment=1,
        textColor=colors.HexColor("#9a3412") if not is_approved else colors.HexColor("#065f46"),
        spaceAfter=12,
    )
    body_style = ParagraphStyle(
        "NoticeBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )
    bullet_style = ParagraphStyle(
        "NoticeBullet",
        parent=body_style,
        leftIndent=18,
        firstLineIndent=-10,
        spaceAfter=3,
    )

    story: List[Any] = [
        Paragraph(html.escape(department.upper()), dept_style),
        Paragraph("INTIMATION UNDER SECTION 79(3)(b) OF THE INFORMATION TECHNOLOGY ACT, 2000", title_style),
        Paragraph(html.escape(watermark), wm_style),
    ]

    for raw_line in lines:
        line = raw_line.rstrip()
        if not line:
            story.append(Spacer(1, 4))
            continue
        stripped = line.lstrip()
        if stripped.startswith("- "):
            content = stripped[2:]
            if ":" in content:
                lbl, rest = content.split(":", 1)
                formatted = f"• <b>{html.escape(lbl)}:</b>{html.escape(rest)}"
            else:
                formatted = f"• {html.escape(content)}"
            story.append(Paragraph(formatted, bullet_style))
            continue

        matched_prefix = next((pref for pref in bold_prefixes if line.startswith(pref)), None)
        if matched_prefix:
            rest = line[len(matched_prefix):]
            formatted = f"<b>{html.escape(matched_prefix)}</b>{html.escape(rest)}"
            story.append(Paragraph(formatted, body_style))
        else:
            story.append(Paragraph(html.escape(line), body_style))

    if evidence_rows:
        story.append(Spacer(1, 8))
        story.append(Paragraph("<b>Supporting Evidence Summary</b>", body_style))
        table_data = [["Evidence Type", "File / Reference", "SHA-256 Digest"]] + [
            [ev["type"], ev["filename"], ev["sha256"]] for ev in evidence_rows
        ]
        ev_table = Table(table_data, colWidths=[1.6 * inch, 3.1 * inch, 1.5 * inch])
        ev_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f5efe6")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(ev_table)

    pdf_doc.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)

    for p in (docx_path, pdf_path):
        try:
            p.chmod(0o600)
        except OSError:
            pass

    sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    return str(docx_path), str(pdf_path), sha


def generate_section_79_draft(
    db: Session,
    complaint: Complaint,
    recipient_type: str,
    recipient_name: str,
    target_indicators: List[str],
    actor_id: str,
    actor_name: str,
    compliance_deadline: Optional[str] = None,
    custom_text: Optional[str] = None,
    statutory_grounds: Optional[str] = None,
) -> Section79Notice:
    latest_ver = db.scalar(
        select(VerificationDecision)
        .where(VerificationDecision.complaint_id == complaint.id)
        .order_by(VerificationDecision.decided_at.desc())
    )
    if not latest_ver:
        raise ValueError("Cannot generate Section 79(3)(b) notice: complaint has not been verified by an officer.")
    if latest_ver.decision in ("false_positive", "needs_more_info"):
        raise ValueError(
            f"Section 79(3)(b) notice is not applicable for decision '{latest_ver.decision}'."
        )

    max_v = db.scalar(
        select(func.max(Section79Notice.version_number)).where(
            Section79Notice.complaint_id == complaint.id
        )
    ) or 0
    next_v = max_v + 1

    ctx = _collect_notice_context(
        db=db,
        complaint=complaint,
        latest_ver=latest_ver,
        recipient_name=recipient_name,
        target_indicators=target_indicators,
        actor_id=actor_id,
        actor_name=actor_name,
        statutory_grounds=statutory_grounds,
    )

    if custom_text and custom_text.strip():
        body_text = custom_text.strip()
    else:
        body_text = _render_notice_text(ctx)

    notice = Section79Notice(
        complaint_id=complaint.id,
        verification_decision_id=latest_ver.id,
        version_number=next_v,
        recipient_type=recipient_type,
        recipient_name=ctx["platform_name"],
        target_indicators=ctx["resolved_targets"],
        compliance_deadline=compliance_deadline,
        draft_text=body_text,
        status="draft",
        drafted_by_id=actor_id,
        drafted_by_name=ctx["officer_name"],
    )
    db.add(notice)
    db.flush()

    docx_p, pdf_p, sha = _write_notice_files(
        notice.id,
        next_v,
        body_text,
        status="draft",
        department=ctx["department"],
        evidence_rows=ctx["evidence_rows"],
    )
    notice.docx_path = docx_p
    notice.pdf_path = pdf_p
    notice.sha256_hash = sha

    db.add(
        AuditLog(
            actor_name=actor_name,
            action="section79_notice_drafted",
            entity_type="section_79_notice",
            entity_id=notice.id,
            details={"complaint_id": complaint.id, "version": next_v},
        )
    )
    db.commit()
    db.refresh(notice)
    return notice


def update_section_79_draft(
    db: Session,
    notice: Section79Notice,
    draft_text: str,
    actor_name: str,
    status: Optional[str] = None,
) -> Section79Notice:
    """Update an existing notice draft (used by Admin review) and regenerate DOCX/PDF."""
    if notice.status == "officer_approved":
        raise ValueError("Approved notices cannot be edited in place; create a new version.")
    notice.draft_text = draft_text.strip()
    notice.status = status if status in ("draft", "under_review") else "under_review"

    ev_rows = [
        {
            "type": e.evidence_type.replace("_", " ").title(),
            "filename": e.original_filename,
            "sha256": f"{e.sha256_hash[:16]}...",
        }
        for e in db.scalars(select(EvidenceItem).where(EvidenceItem.complaint_id == notice.complaint_id)).all()
    ]
    dept = settings.NOTICE_DEPARTMENT_NAME.strip() or "Cyber Crime Wing"
    docx_p, pdf_p, sha = _write_notice_files(
        notice.id,
        notice.version_number,
        notice.draft_text,
        status=notice.status,
        department=dept,
        evidence_rows=ev_rows,
    )
    notice.docx_path = docx_p
    notice.pdf_path = pdf_p
    notice.sha256_hash = sha

    db.add(
        AuditLog(
            actor_name=actor_name,
            action="section79_notice_edited",
            entity_type="section_79_notice",
            entity_id=notice.id,
            details={"complaint_id": notice.complaint_id, "version": notice.version_number, "status": notice.status},
        )
    )
    db.commit()
    db.refresh(notice)
    return notice


def approve_section_79_notice(
    db: Session,
    notice: Section79Notice,
    actor_id: str,
    actor_name: str,
) -> Section79Notice:
    notice.status = "officer_approved"
    notice.approved_by_id = actor_id
    notice.approved_by_name = actor_name
    notice.approved_at = datetime.now(timezone.utc)

    ev_rows = [
        {
            "type": e.evidence_type.replace("_", " ").title(),
            "filename": e.original_filename,
            "sha256": f"{e.sha256_hash[:16]}...",
        }
        for e in db.scalars(select(EvidenceItem).where(EvidenceItem.complaint_id == notice.complaint_id)).all()
    ]
    dept = settings.NOTICE_DEPARTMENT_NAME.strip() or "Cyber Crime Wing"
    docx_p, pdf_p, sha = _write_notice_files(
        notice.id,
        notice.version_number,
        notice.draft_text,
        status="officer_approved",
        department=dept,
        evidence_rows=ev_rows,
    )
    notice.docx_path = docx_p
    notice.pdf_path = pdf_p
    notice.sha256_hash = sha

    db.add(
        AuditLog(
            actor_name=actor_name,
            action="section79_notice_approved",
            entity_type="section_79_notice",
            entity_id=notice.id,
            details={"complaint_id": notice.complaint_id, "version": notice.version_number},
        )
    )
    db.commit()
    db.refresh(notice)
    return notice
