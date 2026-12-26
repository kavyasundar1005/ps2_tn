from __future__ import annotations

import csv
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from docx import Document
from fpdf import FPDF
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.models import (
    AuditLog,
    BlacklistLookup,
    Complaint,
    ComplaintIndicator,
    ComplaintTransaction,
    Domain,
    DomainIntelligence,
    EvidenceItem,
    GeneratedReport,
    PaymentAssessment,
    RiskAssessment,
    VerificationDecision,
    WebsiteInspection,
)

REPORT_24_FIELDS = [
    "Complaint ID",
    "URL",
    "Final URL",
    "Domain",
    "Website Type",
    "Fraud Type",
    "Blacklist Status",
    "Blacklist Source",
    "Domain Age",
    "Hosting/IP",
    "Payment Mode",
    "Payment Gateway",
    "Anonymous Transfer",
    "Suspicious Payment",
    "Payment Red Flags",
    "Website Red Flags",
    "Red-Flag Percentage",
    "Risk Level",
    "AI Confidence",
    "Evidence Available",
    "Human Verification",
    "Reviewer Remarks",
    "Action Recommended",
    "Date/Time",
]


def _safe_pdf_text(text: str) -> str:
    return text.encode("latin-1", errors="replace").decode("latin-1")


def build_24_field_report_row(db: Session, complaint: Complaint) -> Dict[str, Any]:
    links = db.scalars(
        select(ComplaintIndicator)
        .options(joinedload(ComplaintIndicator.indicator))
        .where(ComplaintIndicator.complaint_id == complaint.id)
    ).all()
    urls = [l.indicator.normalized_value for l in links if l.indicator.indicator_type in ("url", "payment_link")]
    domains = [l.indicator.normalized_value for l in links if l.indicator.indicator_type == "domain"]

    insp = db.scalar(
        select(WebsiteInspection)
        .where(WebsiteInspection.complaint_id == complaint.id)
        .order_by(WebsiteInspection.inspected_at.desc())
    )

    dom_intel: Optional[DomainIntelligence] = None
    if domains:
        dom_row = db.scalar(select(Domain).where(Domain.domain_name == domains[0]))
        if dom_row:
            dom_intel = db.scalar(
                select(DomainIntelligence)
                .where(DomainIntelligence.domain_id == dom_row.id)
                .order_by(DomainIntelligence.fetched_at.desc())
            )

    bl_rows = db.scalars(
        select(BlacklistLookup)
        .where(
            (BlacklistLookup.complaint_id == complaint.id)
            | (BlacklistLookup.indicator_value.in_(domains) if domains else False)
        )
        .order_by(BlacklistLookup.lookup_timestamp.desc())
    ).all()

    tx_rows = db.scalars(
        select(ComplaintTransaction).where(ComplaintTransaction.complaint_id == complaint.id)
    ).all()
    pay_assess = db.scalar(
        select(PaymentAssessment)
        .where(PaymentAssessment.complaint_id == complaint.id)
        .order_by(PaymentAssessment.assessed_at.desc())
    )
    risk_assess = db.scalar(
        select(RiskAssessment)
        .where(RiskAssessment.complaint_id == complaint.id)
        .order_by(RiskAssessment.assessed_at.desc())
    )
    ver = db.scalar(
        select(VerificationDecision)
        .where(VerificationDecision.complaint_id == complaint.id)
        .order_by(VerificationDecision.decided_at.desc())
    )
    ev_count = len(
        db.scalars(select(EvidenceItem).where(EvidenceItem.complaint_id == complaint.id)).all()
    )

    # Fraud Type: clearly separate verified vs preliminary AI
    if ver:
        fraud_type = f"Verified: {ver.final_category}"
    elif risk_assess and risk_assess.fraud_type:
        fraud_type = f"Preliminary AI: {risk_assess.fraud_type}"
    else:
        fraud_type = "Not Assessed"

    bl_status = bl_rows[0].outcome if bl_rows else "Not Checked"
    bl_source = ", ".join(dict.fromkeys(b.source_name for b in bl_rows)) if bl_rows else "Unavailable"

    pay_modes = (
        ", ".join(pay_assess.detected_modes)
        if pay_assess and pay_assess.detected_modes
        else ("Unknown" if not tx_rows else ", ".join(filter(None, [t.payment_method for t in tx_rows])))
    )
    pay_gateways = ", ".join(filter(None, [t.payment_gateway for t in tx_rows])) or "Unavailable"
    anon_tx = (
        "Yes"
        if any(t.is_anonymous_transfer for t in tx_rows)
        else ("Unknown" if not tx_rows else "No")
    )
    susp_pay = (
        "Yes"
        if (pay_assess and pay_assess.red_flags) or any(t.is_suspicious_payment for t in tx_rows)
        else ("Insufficient Data" if not pay_assess or pay_assess.payment_risk_score is None else "No")
    )

    pay_rfs = (
        "; ".join(f["title"] for f in (pay_assess.red_flags or []))
        if pay_assess and pay_assess.red_flags
        else "None"
    )
    web_rfs = (
        "; ".join(insp.suspicious_claims)
        if insp and insp.suspicious_claims
        else ("Not Inspected" if not insp else "None")
    )

    red_flag_pct = (
        f"{risk_assess.overall_score}%"
        if risk_assess and risk_assess.overall_score is not None
        else "Insufficient Data"
    )
    risk_lvl = risk_assess.risk_level if risk_assess and risk_assess.risk_level else "Not Assessed"
    ai_conf = (
        f"{risk_assess.llm_reported_confidence}"
        if risk_assess and risk_assess.llm_reported_confidence is not None
        else ("LLM Unavailable" if risk_assess and not risk_assess.llm_available else "Not Applicable")
    )

    return {
        "Complaint ID": complaint.ncrp_ack_no,
        "URL": urls[0] if urls else "Not Available",
        "Final URL": (insp.final_url or "Unavailable") if insp else "Not Inspected",
        "Domain": domains[0] if domains else "Not Available",
        "Website Type": (insp.inspection_status if insp else "Not Inspected"),
        "Fraud Type": fraud_type,
        "Blacklist Status": bl_status,
        "Blacklist Source": bl_source,
        "Domain Age": f"{dom_intel.domain_age_days} days" if dom_intel and dom_intel.domain_age_days is not None else "Unknown",
        "Hosting/IP": (dom_intel.hosting_ip or dom_intel.hosting_provider or "Unknown") if dom_intel else "Not Checked",
        "Payment Mode": pay_modes or "Not Available",
        "Payment Gateway": pay_gateways,
        "Anonymous Transfer": anon_tx,
        "Suspicious Payment": susp_pay,
        "Payment Red Flags": pay_rfs,
        "Website Red Flags": web_rfs,
        "Red-Flag Percentage": red_flag_pct,
        "Risk Level": risk_lvl,
        "AI Confidence": ai_conf,
        "Evidence Available": f"Yes ({ev_count} item(s))" if ev_count > 0 else "No",
        "Human Verification": f"{ver.decision} by {ver.officer_name}" if ver else "Pending Officer Verification",
        "Reviewer Remarks": ver.remarks if ver else "Pending",
        "Action Recommended": (ver.recommended_action if ver and ver.recommended_action else (risk_assess.action_recommended if risk_assess else "Pending Officer Verification")),
        "Date/Time": (ver.decided_at.isoformat() if ver else complaint.created_at.isoformat()),
    }


def generate_consolidated_report(
    db: Session,
    complaints: List[Complaint],
    report_format: str,
    actor_name: str,
    report_type: str = "single_complaint",
    title: Optional[str] = None,
) -> GeneratedReport:
    fmt = report_format.lower().strip()
    if fmt not in ("pdf", "docx", "csv", "xlsx"):
        raise ValueError("Unsupported report format. Use pdf, docx, csv, or xlsx.")
    if not complaints:
        raise ValueError("At least one complaint is required to generate a report.")

    rows = [build_24_field_report_row(db, c) for c in complaints]
    settings.ensure_storage_dirs()
    out_dir = Path(settings.REPORTS_STORAGE_DIR)
    try:
        out_dir.chmod(0o700)
    except OSError:
        pass

    report_title = title or (
        f"Investigation Report - {complaints[0].ncrp_ack_no}"
        if len(complaints) == 1
        else f"Consolidated Investigation Report ({len(complaints)} Complaints)"
    )

    rep = GeneratedReport(
        complaint_id=complaints[0].id if len(complaints) == 1 else None,
        title=report_title,
        report_type=report_type,
        report_format=fmt,
        complaint_count=len(complaints),
        created_by_name=actor_name,
    )
    db.add(rep)
    db.flush()

    file_path = out_dir / f"report_{rep.id[:8]}.{fmt}"

    if fmt == "csv":
        with file_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=REPORT_24_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    elif fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Investigation Report"
        ws.append(REPORT_24_FIELDS)
        for r in rows:
            ws.append([r[col] for col in REPORT_24_FIELDS])
        wb.save(str(file_path))
    elif fmt == "docx":
        doc = Document()
        doc.add_heading(report_title, level=1)
        doc.add_paragraph(f"Generated by: {actor_name}")
        for r in rows:
            doc.add_heading(f"Complaint: {r['Complaint ID']}", level=2)
            for col in REPORT_24_FIELDS:
                doc.add_paragraph(f"{col}: {r[col]}")
        doc.save(str(file_path))
    else:  # pdf
        class InvestigationReportPDF(FPDF):
            def header(self):
                self.set_fill_color(13, 20, 36)
                self.rect(0, 0, 210, 18, "F")
                self.set_font("Helvetica", "B", 10)
                self.set_text_color(234, 88, 12)
                self.set_xy(12, 5)
                self.cell(0, 5, "CYBER PATROL | DIGITAL INVESTIGATION REPORT", ln=False)
                self.set_font("Helvetica", "", 8)
                self.set_text_color(203, 213, 225)
                self.set_xy(12, 10)
                self.cell(0, 4, _safe_pdf_text(f"Report: {report_title}  |  Generated by: {actor_name}"), ln=False)
                self.set_text_color(17, 24, 39)
                self.set_y(24)

            def footer(self):
                self.set_y(-13)
                self.set_draw_color(229, 222, 201)
                self.line(12, self.get_y(), 198, self.get_y())
                self.set_font("Helvetica", "I", 8)
                self.set_text_color(92, 99, 112)
                self.cell(0, 8, f"Confidential - Law Enforcement & Authorised Review Only  |  Page {self.page_no()}/{{nb}}", align="C")

        def _section_header(pdf_obj: FPDF, title: str) -> None:
            pdf_obj.ln(2)
            pdf_obj.set_fill_color(245, 239, 230)
            pdf_obj.set_draw_color(229, 222, 201)
            pdf_obj.set_font("Helvetica", "B", 10)
            pdf_obj.set_text_color(17, 24, 39)
            pdf_obj.set_x(pdf_obj.l_margin)
            pdf_obj.cell(pdf_obj.epw, 7, _safe_pdf_text(f"  {title}"), border=1, ln=1, fill=True)

        def _kv_table(pdf_obj: FPDF, pairs: list[tuple[str, str]]) -> None:
            col1_w = 56
            col2_w = pdf_obj.epw - col1_w
            for k, v in pairs:
                pdf_obj.set_x(pdf_obj.l_margin)
                pdf_obj.set_font("Helvetica", "B", 8.5)
                pdf_obj.set_text_color(92, 99, 112)
                y_before = pdf_obj.get_y()
                pdf_obj.cell(col1_w, 6, _safe_pdf_text(f" {k}"), border=1)
                pdf_obj.set_font("Helvetica", "", 8.5)
                pdf_obj.set_text_color(17, 24, 39)
                pdf_obj.multi_cell(col2_w, 6, _safe_pdf_text(f" {v}"), border=1)
                if pdf_obj.get_y() < y_before + 6:
                    pdf_obj.set_y(y_before + 6)

        pdf = InvestigationReportPDF()
        pdf.alias_nb_pages()
        pdf.set_auto_page_break(auto=True, margin=18)

        for idx, r in enumerate(rows):
            pdf.add_page()
            pdf.set_font("Helvetica", "B", 14)
            pdf.set_text_color(17, 24, 39)
            pdf.set_x(pdf.l_margin)
            pdf.cell(pdf.epw, 8, _safe_pdf_text(f"Case Reference: {r['Complaint ID']}"), ln=1)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(92, 99, 112)
            pdf.set_x(pdf.l_margin)
            pdf.cell(pdf.epw, 5, _safe_pdf_text(f"Case {idx + 1} of {len(rows)}  |  Recorded: {r['Date/Time']}"), ln=1)
            pdf.ln(2)

            _section_header(pdf, "1. Executive Summary & Risk Assessment")
            _kv_table(pdf, [
                ("Risk Level", str(r["Risk Level"]).upper()),
                ("Red-Flag Score", str(r["Red-Flag Percentage"])),
                ("AI-Assisted Assessment", str(r["AI Confidence"])),
                ("Human Verification", str(r["Human Verification"])),
                ("Recommended Action", str(r["Action Recommended"])),
            ])

            _section_header(pdf, "2. Complaint & Case Background")
            _kv_table(pdf, [
                ("Complaint ID", str(r["Complaint ID"])),
                ("Suspected Fraud Type", str(r["Fraud Type"])),
                ("Reviewer Remarks", str(r["Reviewer Remarks"])),
                ("Evidence Available", str(r["Evidence Available"])),
            ])

            _section_header(pdf, "3. Website & Digital Footprint Analysis")
            _kv_table(pdf, [
                ("Reported URL", str(r["URL"])),
                ("Final Redirect URL", str(r["Final URL"])),
                ("Primary Domain", str(r["Domain"])),
                ("Website Classification", str(r["Website Type"])),
                ("Website Red Flags", str(r["Website Red Flags"])),
            ])

            _section_header(pdf, "4. Infrastructure & Threat Intelligence")
            _kv_table(pdf, [
                ("Domain Age", str(r["Domain Age"])),
                ("Hosting / IP Address", str(r["Hosting/IP"])),
                ("Blacklist Status", str(r["Blacklist Status"])),
                ("Intelligence Source", str(r["Blacklist Source"])),
            ])

            _section_header(pdf, "5. Financial Transaction Analysis")
            _kv_table(pdf, [
                ("Payment Mode", str(r["Payment Mode"])),
                ("Payment Gateway", str(r["Payment Gateway"])),
                ("Anonymous Transfer", str(r["Anonymous Transfer"])),
                ("Suspicious Payment", str(r["Suspicious Payment"])),
                ("Payment Red Flags", str(r["Payment Red Flags"])),
            ])

            pdf.ln(4)
            pdf.set_font("Helvetica", "I", 8)
            pdf.set_text_color(92, 99, 112)
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                pdf.epw,
                4.5,
                "Note: Verified evidence is distinguished from preliminary AI-assisted indicators above. "
                "All final investigative conclusions and enforcement actions require authorised officer review.",
            )

        pdf.output(str(file_path))

    try:
        file_path.chmod(0o600)
    except OSError:
        pass

    sha = hashlib.sha256(file_path.read_bytes()).hexdigest()
    rep.storage_path = str(file_path)
    rep.sha256_hash = sha

    db.add(
        AuditLog(
            actor_name=actor_name,
            action="report_generated",
            entity_type="generated_report",
            entity_id=rep.id,
            details={"format": fmt, "complaint_count": len(complaints)},
        )
    )
    db.commit()
    db.refresh(rep)
    return rep


def build_linked_case_pdf_bytes(
    db: Session,
    complaint: Complaint,
    actor_name: str,
    indicator: Optional[str] = None,
    match_type: Optional[str] = None,
    evidence_note: Optional[str] = None,
) -> bytes:
    """Generate an on-demand PDF dossier for a linked complaint record."""
    row = build_24_field_report_row(db, complaint)
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 13)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 7, _safe_pdf_text(f"Linked Case Investigation Report - {complaint.ncrp_ack_no}"))
    pdf.set_font("Helvetica", "", 9)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(f"Accessed by: {actor_name}"))
    pdf.ln(3)

    if indicator or match_type:
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 6, _safe_pdf_text("Correlation Context"))
        pdf.set_font("Helvetica", "", 9)
        if indicator:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(f"Matched Indicator: {indicator}"))
        if match_type:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(f"Match Type: {match_type}"))
        if evidence_note:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(f"Correlation Evidence: {evidence_note}"))
        pdf.ln(3)

    pdf.set_font("Helvetica", "B", 10)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 6, _safe_pdf_text("Complaint Details"))
    pdf.set_font("Helvetica", "", 9)
    for label, val in [
        ("District", complaint.state_district or "Unavailable"),
        ("Incident Date", complaint.complaint_date or "Unavailable"),
        ("Reported Category", complaint.reported_category or "Unavailable"),
        ("Narrative", complaint.narrative_text),
    ]:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(f"{label}: {val}"))
    pdf.ln(3)

    pdf.set_font("Helvetica", "B", 10)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 6, _safe_pdf_text("Consolidated 24-Field Summary"))
    pdf.set_font("Helvetica", "", 9)
    for col in REPORT_24_FIELDS:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5, _safe_pdf_text(f"{col}: {row[col]}"))

    return bytes(pdf.output())
