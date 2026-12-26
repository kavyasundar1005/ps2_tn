from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from docx import Document
from fpdf import FPDF
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import (
    AuditLog,
    Complaint,
    EvidenceItem,
    Section79Notice,
    VerificationDecision,
    WebsiteInspection,
)


def _safe_pdf_text(text: str) -> str:
    cleaned = text.replace("\u2014", "-").replace("\u2013", "-")
    return cleaned.encode("latin-1", errors="replace").decode("latin-1")


def _write_notice_files(notice_id: str, version_num: int, draft_text: str, is_approved: bool) -> tuple[str, str, str]:
    settings.ensure_storage_dirs()
    out_dir = Path(settings.NOTICES_STORAGE_DIR)
    try:
        out_dir.chmod(0o700)
    except OSError:
        pass

    watermark = "OFFICER APPROVED (READY FOR AUTHORISED DISPATCH)" if is_approved else "DRAFT — NOT YET APPROVED FOR ISSUANCE"

    # 1. Editable DOCX
    docx_path = out_dir / f"sec79_{notice_id[:8]}_v{version_num}.docx"
    doc = Document()
    doc.add_heading(f"SECTION 79(3)(b) NOTICE [{watermark}]", level=1)
    for line in draft_text.splitlines():
        doc.add_paragraph(line)
    doc.save(str(docx_path))

    # 2. Formal Structured PDF
    pdf_path = out_dir / f"sec79_{notice_id[:8]}_v{version_num}.pdf"

    class NoticePDF(FPDF):
        def header(self):
            self.set_fill_color(13, 20, 36)
            self.rect(0, 0, 210, 18, "F")
            self.set_font("Helvetica", "B", 10)
            self.set_text_color(234, 88, 12)
            self.set_xy(12, 5)
            self.cell(0, 5, "CYBER PATROL | INFORMATION TECHNOLOGY ACT, 2000 - SECTION 79(3)(b)", ln=False)
            self.set_font("Helvetica", "", 8)
            self.set_text_color(203, 213, 225)
            self.set_xy(12, 10)
            self.cell(0, 4, _safe_pdf_text(f"Notice Ref: SEC79-{notice_id[:8].upper()}  |  Version {version_num}"), ln=False)
            self.set_text_color(17, 24, 39)
            self.set_y(23)

        def footer(self):
            self.set_y(-13)
            self.set_draw_color(229, 222, 201)
            self.line(12, self.get_y(), 198, self.get_y())
            self.set_font("Helvetica", "I", 8)
            self.set_text_color(92, 99, 112)
            self.cell(0, 8, f"Authorised Cyber Crime Wing Notice  |  Page {self.page_no()}/{{nb}}", align="C")

    pdf = NoticePDF()
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # Status Banner
    if is_approved:
        pdf.set_fill_color(236, 253, 245)
        pdf.set_draw_color(16, 185, 129)
        pdf.set_text_color(6, 95, 70)
    else:
        pdf.set_fill_color(255, 247, 237)
        pdf.set_draw_color(234, 88, 12)
        pdf.set_text_color(154, 52, 18)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_x(pdf.l_margin)
    pdf.cell(pdf.epw, 8, _safe_pdf_text(f"  STATUS: {watermark}"), border=1, ln=1, fill=True)
    pdf.ln(3)

    pdf.set_text_color(17, 24, 39)
    for raw_line in draft_text.splitlines():
        line = raw_line.strip()
        if not line:
            pdf.ln(2.5)
            continue
        if line.startswith("[") and line.endswith("]"):
            pdf.set_font("Helvetica", "I", 8.5)
            pdf.set_text_color(92, 99, 112)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(line))
            pdf.set_text_color(17, 24, 39)
        elif line[0].isdigit() and ". " in line[:4]:
            pdf.ln(2)
            pdf.set_fill_color(245, 239, 230)
            pdf.set_draw_color(229, 222, 201)
            pdf.set_font("Helvetica", "B", 9.5)
            pdf.set_x(pdf.l_margin)
            pdf.cell(pdf.epw, 6.5, _safe_pdf_text(f"  {line}"), border=1, ln=1, fill=True)
        elif ":" in line and not line.startswith("http"):
            key, val = line.split(":", 1)
            if len(key) <= 28:
                col1_w = 54
                col2_w = pdf.epw - col1_w
                pdf.set_x(pdf.l_margin)
                pdf.set_font("Helvetica", "B", 8.5)
                pdf.set_text_color(92, 99, 112)
                y_before = pdf.get_y()
                pdf.cell(col1_w, 6, _safe_pdf_text(f" {key.strip()}"), border=1)
                pdf.set_font("Helvetica", "", 8.5)
                pdf.set_text_color(17, 24, 39)
                pdf.multi_cell(col2_w, 6, _safe_pdf_text(f" {val.strip()}"), border=1)
                if pdf.get_y() < y_before + 6:
                    pdf.set_y(y_before + 6)
            else:
                pdf.set_font("Helvetica", "", 8.5)
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(pdf.epw, 5.5, _safe_pdf_text(line), border=1)
        else:
            pdf.set_font("Helvetica", "", 9)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5.5, _safe_pdf_text(line))
    pdf.output(str(pdf_path))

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

    inspections = db.scalars(
        select(WebsiteInspection).where(WebsiteInspection.complaint_id == complaint.id)
    ).all()
    ev_items = db.scalars(
        select(EvidenceItem).where(EvidenceItem.complaint_id == complaint.id)
    ).all()

    targets_str = ", ".join(target_indicators) if target_indicators else "[PLACEHOLDER: Specify Verified URL/Domain]"
    deadline_str = compliance_deadline or "[PLACEHOLDER: Authorised Compliance Deadline — Subject to Legal Review]"
    ev_str = ", ".join(f"{e.original_filename} (SHA-256: {e.sha256_hash[:16]}...)" for e in ev_items) or "[PLACEHOLDER: Attach Verified Evidence Reference]"
    insp_summary = "; ".join(
        f"{w.original_url} (Status: {w.inspection_status}, HTTP: {w.http_status or 'N/A'})"
        for w in inspections
    ) or "Not Inspected (Verified via NCRP Intake & Indicator Review)"

    notice_date = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    if custom_text and custom_text.strip():
        body_text = custom_text.strip()
    else:
        body_text = (
            f"STATUS: DRAFT (v{next_v}) — PENDING OFFICER APPROVAL\n"
            f"LEGAL BASIS: Information Technology Act, 2000 — Section 79(3)(b) [Subject to Authorised Legal Review]\n\n"
            f"Date: {notice_date}\n"
            f"From: {actor_name} (Cyber Crime Wing)\n"
            f"To: {recipient_name or '[PLACEHOLDER: Intermediary / Grievance Officer Name]'} ({recipient_type})\n\n"
            f"Subject: Draft Notice for Disabling Access to Unlawful Online Resource\n"
            f"Complaint Reference: {complaint.ncrp_ack_no}\n"
            f"Verified Classification: {latest_ver.final_category} (Decision: {latest_ver.decision})\n"
            f"Target Resource(s): {targets_str}\n\n"
            f"1. Verified Findings:\n"
            f"   Officer Remarks: {latest_ver.remarks}\n"
            f"   Website Inspection: {insp_summary}\n"
            f"   Supporting Evidence: {ev_str}\n\n"
            f"2. Requested Action:\n"
            f"   {latest_ver.recommended_action or '[PLACEHOLDER: Specify takedown / access-disablement and log-preservation action]'}\n\n"
            f"3. Compliance Timeline: {deadline_str}\n\n"
            f"[NOTE: THIS IS AN INTERNAL DRAFT. DO NOT TRANSMIT WITHOUT AUTHORISED OFFICER APPROVAL.]"
        )

    notice = Section79Notice(
        complaint_id=complaint.id,
        verification_decision_id=latest_ver.id,
        version_number=next_v,
        recipient_type=recipient_type,
        recipient_name=recipient_name or "[PLACEHOLDER: Intermediary Name]",
        target_indicators=target_indicators,
        compliance_deadline=compliance_deadline,
        draft_text=body_text,
        status="draft",
        drafted_by_id=actor_id,
        drafted_by_name=actor_name,
    )
    db.add(notice)
    db.flush()

    docx_p, pdf_p, sha = _write_notice_files(notice.id, next_v, body_text, is_approved=False)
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

    docx_p, pdf_p, sha = _write_notice_files(
        notice.id, notice.version_number, notice.draft_text, is_approved=True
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
