from __future__ import annotations

import tldextract
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.models import (
    Complaint,
    ComplaintIndicator,
    Domain,
    DomainIntelligence,
    LocalIntelligenceRecord,
)
from app.schemas.schemas import CorrelatedComplaintOut

_PSL_EXTRACT = tldextract.TLDExtract(suffix_list_urls=())


def _psl_parts(domain: str) -> tuple[str, str, str]:
    """Return (subdomain, domain_label, suffix) using offline Public Suffix List."""
    ext = _PSL_EXTRACT(domain.lower().strip())
    return ext.subdomain, ext.domain, ext.suffix


def _edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 3
    dp = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        prev = dp[0]
        dp[0] = i
        for j, cb in enumerate(b, start=1):
            cur = dp[j]
            if ca == cb:
                dp[j] = prev
            else:
                dp[j] = 1 + min(prev, dp[j], dp[j - 1])
            prev = cur
    return dp[-1]


def _is_conservative_typo(a: str, b: str) -> tuple[bool, int]:
    """Only flag typo variations when edit distance is small relative to label length."""
    if len(a) < 5 or len(b) < 5:
        return False, 0
    dist = _edit_distance(a, b)
    if dist == 1:
        return True, 1
    if dist == 2 and min(len(a), len(b)) >= 7:
        return True, 2
    return False, 0


def _correlate_single(
    complaint_id: str,
    source_links: list[ComplaintIndicator],
    all_other_links: list[ComplaintIndicator],
    intel_records: list[LocalIntelligenceRecord],
) -> list[CorrelatedComplaintOut]:
    results: list[CorrelatedComplaintOut] = []
    seen_pairs: set[tuple[str, str, str]] = set()

    for src in source_links:
        src_ind = src.indicator

        # A. Cross-complaint correlations
        for tgt in all_other_links:
            if tgt.complaint_id == complaint_id:
                continue
            tgt_ind = tgt.indicator
            tgt_cmp = tgt.complaint

            # 1. Exact shared-indicator match
            if (
                src_ind.indicator_type == tgt_ind.indicator_type
                and src_ind.normalized_value == tgt_ind.normalized_value
            ):
                key = (tgt_cmp.id, src_ind.normalized_value, "exact")
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    if src_ind.indicator_type in ("upi_id", "payment_link", "qr_code", "ifsc", "crypto_wallet", "bank_ref"):
                        label = "Repeated payment identifier"
                    elif src_ind.indicator_type in ("social_media", "telegram", "whatsapp"):
                        label = "Repeated social media identifier"
                    else:
                        label = "Exact match"
                    results.append(
                        CorrelatedComplaintOut(
                            link_kind="complaint",
                            target_complaint_id=tgt_cmp.id,
                            target_ack_no=tgt_cmp.ncrp_ack_no,
                            target_district=tgt_cmp.state_district,
                            source_indicator=src_ind.normalized_value,
                            shared_indicator=src_ind.normalized_value,
                            indicator_type=src_ind.sub_type,
                            match_quality="exact",
                            match_reason="exact_indicator_match",
                            match_label=label,
                            similarity_note="100%",
                            source_field=src.source_field,
                            target_field=tgt.source_field,
                            lead_note="Exact shared indicator — investigative lead only; not proof of common offender.",
                        )
                    )
                continue

            # 2. Conservative Public-Suffix-Aware domain correlations (approximate leads)
            if src_ind.indicator_type == "domain" and tgt_ind.indicator_type == "domain":
                _, src_label, src_suf = _psl_parts(src_ind.normalized_value)
                _, tgt_label, tgt_suf = _psl_parts(tgt_ind.normalized_value)
                if not src_label or not tgt_label:
                    continue

                src_reg = f"{src_label}.{src_suf}" if src_suf else src_label
                tgt_reg = f"{tgt_label}.{tgt_suf}" if tgt_suf else tgt_label

                if src_reg == tgt_reg:
                    key = (tgt_cmp.id, src_reg, "subdomain_root_match")
                    if key not in seen_pairs:
                        seen_pairs.add(key)
                        results.append(
                            CorrelatedComplaintOut(
                                link_kind="complaint",
                                target_complaint_id=tgt_cmp.id,
                                target_ack_no=tgt_cmp.ncrp_ack_no,
                                target_district=tgt_cmp.state_district,
                                source_indicator=src_ind.normalized_value,
                                shared_indicator=tgt_ind.normalized_value,
                                indicator_type="Domain Names",
                                match_quality="approximate",
                                match_reason="psl_registered_domain_match",
                                match_label="Similar / look-alike domain",
                                similarity_note="Approximate (Shared Registered Domain)",
                                source_field=src.source_field,
                                target_field=tgt.source_field,
                                lead_note=f"Approximate match on PSL registered domain '{src_reg}' — investigative lead only.",
                            )
                        )
                elif len(src_label) >= 4 and src_label == tgt_label and src_suf != tgt_suf:
                    key = (tgt_cmp.id, src_label, "tld_variation")
                    if key not in seen_pairs:
                        seen_pairs.add(key)
                        results.append(
                            CorrelatedComplaintOut(
                                link_kind="complaint",
                                target_complaint_id=tgt_cmp.id,
                                target_ack_no=tgt_cmp.ncrp_ack_no,
                                target_district=tgt_cmp.state_district,
                                source_indicator=src_ind.normalized_value,
                                shared_indicator=tgt_ind.normalized_value,
                                indicator_type="Domain Names",
                                match_quality="approximate",
                                match_reason="tld_variation",
                                match_label="TLD variation",
                                similarity_note="Approximate (TLD Variation)",
                                source_field=src.source_field,
                                target_field=tgt.source_field,
                                lead_note=f"Approximate TLD variation on label '{src_label}' (.{src_suf} vs .{tgt_suf}) — lead only.",
                            )
                        )
                else:
                    is_typo, dist = _is_conservative_typo(src_label, tgt_label)
                    if is_typo:
                        key = (tgt_cmp.id, f"{src_label}:{tgt_label}", "typo_variation")
                        if key not in seen_pairs:
                            seen_pairs.add(key)
                            results.append(
                                CorrelatedComplaintOut(
                                    link_kind="complaint",
                                    target_complaint_id=tgt_cmp.id,
                                    target_ack_no=tgt_cmp.ncrp_ack_no,
                                    target_district=tgt_cmp.state_district,
                                    source_indicator=src_ind.normalized_value,
                                    shared_indicator=tgt_ind.normalized_value,
                                    indicator_type="Domain Names",
                                    match_quality="approximate",
                                    match_reason="typo_variation",
                                    match_label="Typographical variation",
                                    similarity_note=f"Approximate (Edit Distance {dist})",
                                    source_field=src.source_field,
                                    target_field=tgt.source_field,
                                    lead_note=f"Approximate typo variation (edit distance {dist}) — investigative lead only.",
                                )
                            )

        # B. Correlate against Local Intelligence Records (returns link_kind='intelligence_record', target_complaint_id=None)
        if src_ind.indicator_type == "domain":
            _, src_label, src_suf = _psl_parts(src_ind.normalized_value)
            src_tokens = {tok for tok in src_label.split("-") if len(tok) >= 5}
            for rec in intel_records:
                if rec.indicator_type != "domain" or rec.normalized_value == src_ind.normalized_value:
                    continue
                _, rec_label, rec_suf = _psl_parts(rec.normalized_value)
                if not rec_label or not src_label:
                    continue

                is_hyphen_lookalike = len(rec_label) >= 5 and rec_label in src_tokens
                is_tld_var = len(src_label) >= 4 and src_label == rec_label and src_suf != rec_suf
                is_typo, _ = _is_conservative_typo(src_label, rec_label)

                if is_hyphen_lookalike or is_tld_var or is_typo:
                    reason = (
                        "hyphen_brand_lookalike"
                        if is_hyphen_lookalike
                        else ("tld_variation" if is_tld_var else "typo_variation")
                    )
                    label = (
                        "Similar / look-alike domain"
                        if is_hyphen_lookalike
                        else ("TLD variation" if is_tld_var else "Typographical variation")
                    )
                    key = (f"intel:{rec.id}", src_ind.normalized_value, reason)
                    if key not in seen_pairs:
                        seen_pairs.add(key)
                        results.append(
                            CorrelatedComplaintOut(
                                link_kind="intelligence_record",
                                target_complaint_id=None,
                                target_ack_no=rec.reference or rec.source,
                                target_district=None,
                                source_indicator=src_ind.normalized_value,
                                shared_indicator=rec.normalized_value,
                                indicator_type="Domain Names",
                                match_quality="approximate",
                                match_reason=reason,
                                match_label=label,
                                similarity_note="Approximate (Intelligence Match)",
                                source_field=src.source_field,
                                target_field=rec.source,
                                intel_status=rec.status,
                                intel_source=rec.source,
                                intel_reference=rec.reference,
                                lead_note=f"Similar to {rec.status} domain '{rec.normalized_value}' ({rec.reason or rec.source}) — investigative lead only.",
                            )
                        )

    return results


def find_complaint_correlations(db: Session, complaint: Complaint) -> list[CorrelatedComplaintOut]:
    source_links = db.scalars(
        select(ComplaintIndicator)
        .options(joinedload(ComplaintIndicator.indicator))
        .where(ComplaintIndicator.complaint_id == complaint.id)
    ).all()

    if not source_links:
        return []

    other_links = db.scalars(
        select(ComplaintIndicator)
        .options(
            joinedload(ComplaintIndicator.indicator),
            joinedload(ComplaintIndicator.complaint),
        )
        .where(ComplaintIndicator.complaint_id != complaint.id)
    ).all()

    intel_records = db.scalars(select(LocalIntelligenceRecord)).all()
    results = _correlate_single(complaint.id, source_links, other_links, intel_records)

    # C. Infrastructure correlations via DomainIntelligence (shared IP, ASN, NS, SSL fingerprint)
    src_domains = {
        s.indicator.normalized_value
        for s in source_links
        if s.indicator.indicator_type == "domain"
    }
    if src_domains:
        dom_rows = {d.domain_name: d.id for d in db.scalars(select(Domain)).all()}
        src_dom_ids = {dom_rows[d] for d in src_domains if d in dom_rows}
        if src_dom_ids:
            all_intel = db.scalars(select(DomainIntelligence)).all()
            src_intel = [di for di in all_intel if di.domain_id in src_dom_ids]
            other_intel = [di for di in all_intel if di.domain_id not in src_dom_ids]
            dom_id_to_name = {v: k for k, v in dom_rows.items()}
            seen_infra: set[tuple[str, str]] = set()

            for si in src_intel:
                si_name = dom_id_to_name.get(si.domain_id, si.domain_id)
                for oi in other_intel:
                    oi_name = dom_id_to_name.get(oi.domain_id, oi.domain_id)
                    # Find complaints referencing oi_name
                    linked_cmp_ids = {
                        ol.complaint_id
                        for ol in other_links
                        if ol.indicator.indicator_type == "domain"
                        and ol.indicator.normalized_value == oi_name
                    }
                    if not linked_cmp_ids:
                        continue
                    target_cid = next(iter(linked_cmp_ids))
                    target_ack = next(
                        (ol.complaint.ncrp_ack_no for ol in other_links if ol.complaint_id == target_cid),
                        oi_name,
                    )

                    if si.hosting_ip and si.hosting_ip == oi.hosting_ip and ("ip", oi_name) not in seen_infra:
                        seen_infra.add(("ip", oi_name))
                        results.append(
                            CorrelatedComplaintOut(
                                link_kind="shared_infrastructure",
                                target_complaint_id=target_cid,
                                target_ack_no=target_ack,
                                target_district=None,
                                source_indicator=si_name,
                                shared_indicator=f"{oi_name} ({si.hosting_ip})",
                                indicator_type="Shared Hosting IP",
                                match_quality="approximate",
                                match_reason="shared_ip_address",
                                match_label="Shared infrastructure",
                                similarity_note="Indirect Infrastructure Lead",
                                source_field="domain_intelligence",
                                target_field="domain_intelligence",
                                lead_note="Shared IP address only — may be shared CDN/hosting; not proof of common operator.",
                            )
                        )
                    if si.asn and si.asn == oi.asn and ("asn", oi_name) not in seen_infra:
                        seen_infra.add(("asn", oi_name))
                        results.append(
                            CorrelatedComplaintOut(
                                link_kind="shared_infrastructure",
                                target_complaint_id=target_cid,
                                target_ack_no=target_ack,
                                target_district=None,
                                source_indicator=si_name,
                                shared_indicator=f"{oi_name} ({si.asn})",
                                indicator_type="Shared ASN / Hosting",
                                match_quality="approximate",
                                match_reason="shared_asn_hosting",
                                match_label="Shared infrastructure",
                                similarity_note="Indirect Infrastructure Lead",
                                source_field="domain_intelligence",
                                target_field="domain_intelligence",
                                lead_note="Shared ASN/hosting provider — potential lead only; not proof of common operator.",
                            )
                        )
                    si_ns = set((si.dns_records or {}).get("NS") or [])
                    oi_ns = set((oi.dns_records or {}).get("NS") or [])
                    common_ns = si_ns & oi_ns
                    if common_ns and ("ns", oi_name) not in seen_infra:
                        seen_infra.add(("ns", oi_name))
                        results.append(
                            CorrelatedComplaintOut(
                                link_kind="shared_infrastructure",
                                target_complaint_id=target_cid,
                                target_ack_no=target_ack,
                                target_district=None,
                                source_indicator=si_name,
                                shared_indicator=f"{oi_name} ({sorted(common_ns)[0]})",
                                indicator_type="Shared Nameserver",
                                match_quality="approximate",
                                match_reason="shared_nameserver",
                                match_label="Shared infrastructure",
                                similarity_note="Indirect Infrastructure Lead",
                                source_field="domain_intelligence",
                                target_field="domain_intelligence",
                                lead_note="Shared DNS nameserver — potential infrastructure relationship requiring investigation.",
                            )
                        )
                    if (
                        si.ssl_fingerprint_sha256
                        and si.ssl_fingerprint_sha256 == oi.ssl_fingerprint_sha256
                        and ("ssl", oi_name) not in seen_infra
                    ):
                        seen_infra.add(("ssl", oi_name))
                        results.append(
                            CorrelatedComplaintOut(
                                link_kind="shared_infrastructure",
                                target_complaint_id=target_cid,
                                target_ack_no=target_ack,
                                target_district=None,
                                source_indicator=si_name,
                                shared_indicator=f"{oi_name} ({si.ssl_fingerprint_sha256[:16]}...)",
                                indicator_type="Shared SSL Certificate",
                                match_quality="approximate",
                                match_reason="shared_ssl_certificate",
                                match_label="Shared infrastructure",
                                similarity_note="Indirect Infrastructure Lead",
                                source_field="domain_intelligence",
                                target_field="domain_intelligence",
                                lead_note="Shared SSL certificate fingerprint — potential infrastructure relationship.",
                            )
                        )

    return results


def compute_correlation_counts(db: Session, complaint_ids: list[str]) -> dict[str, int]:
    """Batch-compute correlation counts in 2 queries instead of N+1 queries."""
    if not complaint_ids:
        return {}

    all_links = db.scalars(
        select(ComplaintIndicator)
        .options(
            joinedload(ComplaintIndicator.indicator),
            joinedload(ComplaintIndicator.complaint),
        )
    ).all()
    intel_records = db.scalars(select(LocalIntelligenceRecord)).all()

    by_complaint: dict[str, list[ComplaintIndicator]] = {cid: [] for cid in complaint_ids}
    for link in all_links:
        if link.complaint_id in by_complaint:
            by_complaint[link.complaint_id].append(link)

    counts: dict[str, int] = {}
    for cid in complaint_ids:
        src_links = by_complaint.get(cid, [])
        if not src_links:
            counts[cid] = 0
        else:
            counts[cid] = len(_correlate_single(cid, src_links, all_links, intel_records))
    return counts
