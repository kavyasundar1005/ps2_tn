from __future__ import annotations

import csv
import hashlib
import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.models.models import (
    AuditLog,
    Complaint,
    ComplaintIndicator,
    EvidenceItem,
    ExtractedIndicator,
    UploadBatch,
)
from app.services.extraction import extract_indicators_layered

HEADER_ALIASES: dict[str, list[str]] = {
    "ncrp_ack_no": [
        "ncrp_ack_no", "ack_number", "acknowledgement_no", "acknowledgement_number",
        "ack_no", "complaint_id", "ncrp_id", "reference_no",
    ],
    "complaint_date": [
        "complaint_date", "incident_date", "date", "reported_date", "date_of_incident",
    ],
    "state_district": [
        "state_district", "district", "state", "city_district", "district_name",
    ],
    "jurisdiction_details": [
        "jurisdiction_details", "jurisdiction", "police_station", "ps_name", "station",
    ],
    "reported_category": [
        "reported_category", "category", "crime_category", "sub_category", "fraud_type",
    ],
    "amount_lost_inr": [
        "amount_lost_inr", "amount_inr", "amount_lost", "amount", "loss_amount", "financial_loss",
    ],
    "narrative_text": [
        "narrative_text", "complaint_details", "description", "narrative",
        "complaint_description", "incident_details", "complaint_text",
    ],
    "crime_additional_info": [
        "crime_additional_info", "crime_additional_information", "additional_info",
        "additional_information", "remarks_details",
    ],
    "suspect_details": [
        "suspect_details", "suspect_info", "suspect_information", "accused_details", "suspect",
    ],
    "evidence_references": [
        "evidence_references", "evidence_ref", "evidence_details", "attachments",
    ],
}

INDICATOR_RELEVANT_HEADER_HINTS = (
    "url", "website", "domain", "upi", "payment", "financial", "suspect",
    "phone", "mobile", "email", "telegram", "whatsapp", "instagram", "facebook",
    "social", "evidence", "handle", "link", "account", "ifsc", "ip",
)


def _normalize_header(h: str) -> str:
    return h.strip().lower().replace(" ", "_").replace("-", "_").replace(".", "")


def _resolve_columns(headers: list[str], custom_mapping: dict[str, str] | None = None) -> dict[str, str]:
    norm_to_actual = {_normalize_header(h): h for h in headers if h is not None and str(h).strip()}
    resolved: dict[str, str] = {}

    if custom_mapping:
        for target_field, col_name in custom_mapping.items():
            if col_name in headers:
                resolved[target_field] = col_name
            elif _normalize_header(col_name) in norm_to_actual:
                resolved[target_field] = norm_to_actual[_normalize_header(col_name)]

    for target_field, aliases in HEADER_ALIASES.items():
        if target_field in resolved:
            continue
        for alias in aliases:
            if alias in norm_to_actual:
                resolved[target_field] = norm_to_actual[alias]
                break

    return resolved


def _parse_csv_bytes(content: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    reader = csv.DictReader(io.StringIO(text))
    headers = list(reader.fieldnames or [])
    rows = [dict(r) for r in reader]
    return headers, rows


def _parse_xlsx_bytes(content: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    wb = load_workbook(filename=io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.active
    raw_rows = list(ws.iter_rows(values_only=True))
    wb.close()
    if not raw_rows:
        return [], []
    headers = [str(c).strip() if c is not None else "" for c in raw_rows[0]]
    rows: list[dict[str, Any]] = []
    for row_vals in raw_rows[1:]:
        if all(v is None or str(v).strip() == "" for v in row_vals):
            continue
        row_dict = {
            headers[i]: (row_vals[i] if i < len(row_vals) else None)
            for i in range(len(headers))
            if headers[i]
        }
        rows.append(row_dict)
    return [h for h in headers if h], rows


def _parse_amount(val: Any) -> tuple[float | None, bool]:
    if val is None or str(val).strip() == "":
        return None, True
    cleaned = str(val).replace(",", "").replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    try:
        num = float(cleaned)
        if num < 0:
            return None, False
        return num, True
    except ValueError:
        return None, False


def process_upload_batch(
    db: Session,
    filename: str,
    content: bytes,
    uploaded_by_name: str = "Insp. R. Karthikeyan",
    custom_mapping: dict[str, str] | None = None,
) -> UploadBatch:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in ("csv", "xlsx"):
        raise ValueError("Unsupported file format. Only .csv and .xlsx files are accepted.")

    if len(content) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.")

    # Validate and parse in memory BEFORE writing file to disk so invalid uploads never leave orphans
    headers, rows = _parse_csv_bytes(content) if ext == "csv" else _parse_xlsx_bytes(content)
    if not headers:
        raise ValueError("No header row found in uploaded file.")

    col_map = _resolve_columns(headers, custom_mapping)
    missing_mandatory = [req for req in ("ncrp_ack_no", "narrative_text") if req not in col_map]
    if missing_mandatory:
        raise ValueError(
            f"Missing mandatory column(s): {', '.join(missing_mandatory)}. "
            f"Detected headers: {', '.join(headers)}"
        )

    settings.ensure_storage_dirs()
    storage_dir = Path(settings.UPLOAD_STORAGE_DIR)
    try:
        storage_dir.chmod(0o700)
    except OSError:
        pass
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(filename).name)
    file_hash = hashlib.sha256(content).hexdigest()
    stored_path = storage_dir / f"{file_hash[:16]}_{safe_name}"
    stored_path.write_bytes(content)
    try:
        stored_path.chmod(0o600)
    except OSError:
        pass

    try:
        batch = UploadBatch(
            original_filename=Path(filename).name,
            stored_file_path=str(stored_path),
            file_hash_sha256=file_hash,
            file_type=ext,
            file_size_bytes=len(content),
            total_rows=len(rows),
            processing_status="processing",
            detected_headers=headers,
            mapped_columns=col_map,
        )
        db.add(batch)
        db.flush()

        db.add(
            EvidenceItem(
                upload_batch_id=batch.id,
                evidence_type="ncrp_upload_file",
                original_filename=batch.original_filename,
                storage_path=str(stored_path),
                sha256_hash=file_hash,
                mime_type="text/csv" if ext == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                file_size_bytes=len(content),
                access_restricted=True,
            )
        )

        existing_acks = set(db.scalars(select(Complaint.ncrp_ack_no)).all())
        seen_in_file: set[str] = set()
        errors: list[dict[str, Any]] = []
        imported_count = 0
        invalid_count = 0
        duplicate_count = 0

        mapped_actual_cols = set(col_map.values())

        for idx, row in enumerate(rows, start=2):
            ack_raw = row.get(col_map["ncrp_ack_no"])
            ack_no = str(ack_raw).strip() if ack_raw is not None else ""
            narrative_raw = row.get(col_map["narrative_text"])
            narrative = str(narrative_raw).strip() if narrative_raw is not None else ""

            if not ack_no:
                invalid_count += 1
                errors.append({"row": idx, "ack_no": None, "type": "invalid", "message": "Missing NCRP Acknowledgement Number."})
                continue

            if not narrative:
                invalid_count += 1
                errors.append({"row": idx, "ack_no": ack_no, "type": "invalid", "message": "Missing complaint narrative/description."})
                continue

            if ack_no in seen_in_file or ack_no in existing_acks:
                duplicate_count += 1
                errors.append({"row": idx, "ack_no": ack_no, "type": "duplicate", "message": "Duplicate NCRP Acknowledgement Number."})
                continue

            amt_val, amt_ok = _parse_amount(row.get(col_map["amount_lost_inr"])) if "amount_lost_inr" in col_map else (None, True)
            if not amt_ok:
                invalid_count += 1
                errors.append({"row": idx, "ack_no": ack_no, "type": "invalid", "message": "Invalid numeric amount lost."})
                continue

            seen_in_file.add(ack_no)

            def _opt(key: str) -> str | None:
                if key not in col_map:
                    return None
                val = row.get(col_map[key])
                if val is None or str(val).strip() == "":
                    return None
                return str(val).strip()

            serializable_raw = {str(k): (None if v is None else str(v)) for k, v in row.items() if k is not None}

            complaint = Complaint(
                ncrp_ack_no=ack_no,
                complaint_date=_opt("complaint_date"),
                state_district=_opt("state_district"),
                jurisdiction_details=_opt("jurisdiction_details"),
                reported_category=_opt("reported_category"),
                amount_lost_inr=amt_val,
                narrative_text=narrative,
                crime_additional_info=_opt("crime_additional_info"),
                suspect_details=_opt("suspect_details"),
                evidence_references=_opt("evidence_references"),
                raw_row_json=serializable_raw,
                upload_batch_id=batch.id,
                processing_status="ready_for_review",
            )
            db.add(complaint)
            db.flush()

            extraction_fields: Dict[str, Optional[str]] = {
                "narrative_text": complaint.narrative_text,
                "crime_additional_info": complaint.crime_additional_info,
                "suspect_details": complaint.suspect_details,
                "evidence_references": complaint.evidence_references,
            }
            for raw_col, raw_val in serializable_raw.items():
                if raw_col in mapped_actual_cols or not raw_val:
                    continue
                norm_col = _normalize_header(raw_col)
                if any(hint in norm_col for hint in INDICATOR_RELEVANT_HEADER_HINTS):
                    extraction_fields[f"column:{raw_col}"] = raw_val

            extracted, ai_status = extract_indicators_layered(extraction_fields)
            complaint.ai_extraction_status = ai_status

            for item in extracted:
                existing_ind = db.scalar(
                    select(ExtractedIndicator).where(
                        ExtractedIndicator.indicator_type == item.indicator_type,
                        ExtractedIndicator.normalized_value == item.normalized_value,
                    )
                )
                if not existing_ind:
                    existing_ind = ExtractedIndicator(
                        indicator_type=item.indicator_type,
                        sub_type=item.sub_type,
                        raw_value=item.raw_value,
                        normalized_value=item.normalized_value,
                        validation_status=item.validation_status,
                        confidence=item.confidence,
                    )
                    db.add(existing_ind)
                    db.flush()

                link = ComplaintIndicator(
                    complaint_id=complaint.id,
                    indicator_id=existing_ind.id,
                    source_field=item.source_field,
                    source_text_excerpt=item.source_text_excerpt,
                    raw_matched_value=item.raw_value,
                    extraction_method=item.extraction_method,
                )
                db.add(link)

            imported_count += 1

        batch.imported_count = imported_count
        batch.invalid_count = invalid_count
        batch.duplicate_count = duplicate_count
        batch.error_details = errors
        batch.processing_status = "parsed" if imported_count > 0 or len(rows) == 0 else "completed_with_errors"

        db.add(
            AuditLog(
                actor_name=uploaded_by_name,
                action="upload_batch_processed",
                entity_type="upload_batch",
                entity_id=batch.id,
                details={
                    "filename": batch.original_filename,
                    "total_rows": batch.total_rows,
                    "imported": imported_count,
                    "invalid": invalid_count,
                    "duplicate": duplicate_count,
                },
            )
        )
        db.commit()
        db.refresh(batch)
        logger.info("Processed upload batch %s (%s): imported=%d invalid=%d dup=%d", batch.id, batch.original_filename, imported_count, invalid_count, duplicate_count)
        return batch
    except Exception:
        db.rollback()
        stored_path.unlink(missing_ok=True)
        raise
