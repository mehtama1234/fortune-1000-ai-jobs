"""Deterministic 1-Page Enterprise Target-Company Brief Generator for Fortune 1000 accounts."""
from __future__ import annotations

from typing import Any

from f1000_jobs.scorecard import recommend_flagship_proof

BRIEF_SCHEMA = "fortune1000.company_brief.v1"

ATS_DISPLAY_NAMES: dict[str, str] = {
    "workday": "Workday CXS",
    "oracle_orc": "Oracle Recruiting Cloud",
    "smartrecruiters": "SmartRecruiters",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "successfactors": "SAP SuccessFactors",
    "phenom": "Phenom People",
    "icims": "iCIMS",
    "taleo": "Oracle Taleo",
    "unknown": "Custom / Blocked / Unresolved",
}

STATUS_DISPLAY_NAMES: dict[str, str] = {
    "indexed": "Indexed (Hiring AI)",
    "zero_ai_roles": "Verified ATS (0 AI Roles)",
    "unsupported_ats": "Unsupported Legacy ATS",
    "blocked_antibot": "Anti-Bot / WAF Blocked",
    "no_public_ats_found": "Custom / Private Portal",
    "workday_maintenance": "Workday Maintenance",
    "http_error": "HTTP Error",
}

PROOF_RATIONALE: dict[str, str] = {
    "trustplane-firewall": (
        "policy-enforced LLM guardrails, PII redaction, and model-risk audit trails"
    ),
    "clinical-audit-workbench": (
        "auditable clinical and regulatory AI verification aligned with HIPAA/PHI and GxP controls"
    ),
    "ai-platform-mesh": (
        "multi-cloud LLM routing and enterprise ERP/data-bus integration across legacy systems"
    ),
    "vericite-rag": (
        "citation-grounded retrieval and deterministic evaluation over internal enterprise corpora"
    ),
    "dataforge-align": (
        "post-training dataset curation, fine-tuning/LoRA pipelines, and evaluation harnesses"
    ),
    "inferlens-bench": (
        "GPU inference latency/throughput benchmarking and cost-per-token serving optimization"
    ),
}


def _fmt_salary(salary_min: Any, salary_max: Any) -> str:
    s_min = int(salary_min) if salary_min is not None else None
    s_max = int(salary_max) if salary_max is not None else None
    if s_min and s_max:
        return f"${s_min:,} - ${s_max:,}"
    if s_min:
        return f"${s_min:,}+"
    if s_max:
        return f"Up to ${s_max:,}"
    return "Not disclosed"


def _resolve_receipt(query: str | int, receipts: list[dict[str, Any]]) -> dict[str, Any]:
    """Find a Fortune 1000 company receipt by exact rank or case-insensitive name/slug match."""
    if isinstance(query, int):
        target_rank = query
        for rec in receipts:
            if int(rec.get("rank") or 0) == target_rank:
                return rec
        raise KeyError(f"No Fortune 1000 company found for rank #{target_rank}")

    raw = str(query).strip()
    if not raw:
        raise ValueError("Company query must be a non-empty company name, slug, or rank.")

    rank_candidate = raw[1:] if raw.startswith("#") else raw
    if rank_candidate.isdigit():
        target_rank = int(rank_candidate)
        for rec in receipts:
            if int(rec.get("rank") or 0) == target_rank:
                return rec
        raise KeyError(f"No Fortune 1000 company found for rank #{target_rank}")

    needle = raw.lower()

    # Pass 1: exact match on company_name or company_slug
    for rec in receipts:
        name = str(rec.get("company_name") or rec.get("name") or "").strip().lower()
        slug = str(rec.get("company_slug") or rec.get("slug") or "").strip().lower()
        if needle == name or needle == slug:
            return rec

    # Pass 2: substring match on company_name or company_slug, preferring highest Fortune rank (lowest number)
    matches = []
    for rec in receipts:
        name = str(rec.get("company_name") or rec.get("name") or "").strip().lower()
        slug = str(rec.get("company_slug") or rec.get("slug") or "").strip().lower()
        if needle in name or needle in slug:
            matches.append(rec)

    if matches:
        matches.sort(key=lambda r: int(r.get("rank") or 9999))
        return matches[0]

    raise KeyError(f"No Fortune 1000 company matched query: {raw!r}")


def _find_sector_row(sector: str, scorecard: dict[str, Any]) -> dict[str, Any]:
    sectors = scorecard.get("sectors") or []
    sector_lower = sector.strip().lower()
    for row in sectors:
        if str(row.get("sector") or "").strip().lower() == sector_lower:
            return row
    return {}


def _build_pitch_angles(
    *,
    company_name: str,
    rank: int,
    sector: str,
    ats_label: str,
    audit_status: str,
    ai_jobs_found: int,
    live_postings: list[dict[str, Any]],
    sector_tier: str,
    sector_top_stacks: list[str],
    sector_top_legacy: list[str],
    sector_compliance: list[str],
    recommended_proof: str,
) -> list[str]:
    """Generate 3 concrete, data-backed enterprise outreach talking points."""
    proof_desc = PROOF_RATIONALE.get(
        recommended_proof,
        "production AI architecture, deterministic evaluation, and governance controls",
    )
    angles: list[str] = []

    # Angle 1: Hiring signal & ATS posture
    if audit_status == "indexed" and live_postings:
        families = sorted({p["family"] for p in live_postings if p.get("family")})
        lead_family = families[0] if families else "Applied AI"
        sample_titles = ", ".join(p["title"] for p in live_postings[:2])
        disclosed = [p for p in live_postings if p.get("salary") and p["salary"] != "Not disclosed"]
        comp_note = (
            f" ({len(disclosed)} of {len(live_postings)} roles disclose base ranges)"
            if disclosed
            else ""
        )
        angles.append(
            f"Active Public Hiring Signal: {company_name} (Fortune #{rank}) has {len(live_postings)} live AI "
            f"requisition{'s' if len(live_postings) != 1 else ''} verified on {ats_label}, led by "
            f"{lead_family} — including {sample_titles}{comp_note}. Anchor outreach directly to those open specs."
        )
    elif audit_status == "zero_ai_roles":
        angles.append(
            f"Early-Pipeline Entry Window: {company_name} (Fortune #{rank}) runs a verified public {ats_label} "
            f"endpoint with 0 open AI requisitions in the current audit snapshot. Engage engineering leadership "
            f"early before headcount opens in {sector} ({sector_tier} sector)."
        )
    elif audit_status == "blocked_antibot":
        angles.append(
            f"WAF-Gated Careers Surface: {company_name} (Fortune #{rank}) returned an anti-bot/WAF challenge "
            f"during passive ATS auditing (respected without bypass). Use direct technical outreach and "
            f"architecture artifacts rather than public job-board inbound channels."
        )
    elif audit_status == "unsupported_ats":
        angles.append(
            f"Legacy ATS Footprint ({ats_label}): {company_name} (Fortune #{rank}) operates a non-JSON legacy "
            f"recruiting portal outside public API feeds. Pair direct engineering introductions with "
            f"{sector} peer benchmarks ({sector_tier} tier)."
        )
    else:
        angles.append(
            f"Private / Custom Careers Portal: {company_name} (Fortune #{rank}) does not expose a public JSON "
            f"ATS feed ({STATUS_DISPLAY_NAMES.get(audit_status, audit_status)}). Approach via direct "
            f"technical referrals backed by {sector} hiring benchmarks ({sector_tier} tier)."
        )

    # Angle 2: Technical stack & compliance alignment
    stack_str = ", ".join(sector_top_stacks[:3]) if sector_top_stacks else "cloud LLM inference and retrieval"
    legacy_str = ", ".join(sector_top_legacy[:2]) if sector_top_legacy else ""
    comp_str = ", ".join(sector_compliance[:3]) if sector_compliance else ""

    if comp_str and legacy_str:
        angles.append(
            f"Sector Stack & Governance Fit: Audited {sector} AI JDs concentrate on {stack_str}, "
            f"integrating with {legacy_str} under {comp_str} mandates. Frame technical discussions around "
            f"deterministic controls and enterprise integration depth."
        )
    elif comp_str:
        angles.append(
            f"Sector Stack & Compliance Surface: Audited {sector} AI JDs emphasize {stack_str} alongside "
            f"{comp_str} requirements. Highlight reproducible evaluation, audit logging, and policy "
            f"enforcement from day one."
        )
    elif legacy_str:
        angles.append(
            f"Enterprise Integration Surface: Audited {sector} AI JDs prioritize {stack_str} connected to "
            f"{legacy_str}. Emphasize production data pipelines, schema reliability, and measurable latency."
        )
    else:
        angles.append(
            f"Sector Technical Baseline: In {sector} ({sector_tier} tier), position around {stack_str} "
            f"with deterministic evaluation harnesses and clear production cost/latency telemetry."
        )

    # Angle 3: Flagship proof repository
    role_tie = (
        f"as a concrete walk-through for {company_name}'s {ai_jobs_found} open AI role"
        f"{'s' if ai_jobs_found != 1 else ''}"
        if ai_jobs_found > 0
        else f"as a concrete technical proof point for {company_name}'s {sector} engineering leaders"
    )
    angles.append(
        f"Lead With `{recommended_proof}`: Open the technical conversation with `{recommended_proof}`, "
        f"which demonstrates {proof_desc} — tailored {role_tie}."
    )

    return angles


def build_company_brief(
    query: str | int,
    receipts: list[dict[str, Any]],
    postings: list[dict[str, Any]],
    scorecard: dict[str, Any],
) -> dict[str, Any]:
    """Build a structured 1-page enterprise target brief for any Fortune 1000 company."""
    rec = _resolve_receipt(query, receipts)

    rank = int(rec.get("rank") or 0)
    company_name = str(rec.get("company_name") or rec.get("name") or "")
    company_slug = str(rec.get("company_slug") or rec.get("slug") or "")
    sector = str(rec.get("sector") or "")
    industry = str(rec.get("industry") or "")
    domain = str(rec.get("domain") or "")
    ats_provider = str(rec.get("ats_provider") or "unknown")
    audit_status = str(rec.get("status") or rec.get("audit_status") or "unknown")
    ai_jobs_found = int(rec.get("ai_jobs_found") or 0)
    jds_fetched = int(rec.get("jds_fetched") or 0)

    # Match live postings belonging to this company
    matched_postings: list[dict[str, Any]] = []
    name_lower = company_name.lower()
    slug_lower = company_slug.lower()
    for p in postings:
        p_rank = int(p.get("rank") or 0)
        p_slug = str(p.get("company_slug") or p.get("slug") or "").lower()
        p_name = str(p.get("company_name") or p.get("company") or "").lower()
        if (rank and p_rank == rank) or (slug_lower and p_slug == slug_lower) or (name_lower and p_name == name_lower):
            s_min = p.get("salary_min")
            s_max = p.get("salary_max")
            matched_postings.append(
                {
                    "title": str(p.get("title") or ""),
                    "family": str(p.get("job_family") or p.get("family") or ""),
                    "seniority": str(p.get("seniority") or ""),
                    "salary": _fmt_salary(s_min, s_max),
                    "salary_min": int(s_min) if s_min is not None else None,
                    "salary_max": int(s_max) if s_max is not None else None,
                    "location": str(p.get("location") or ""),
                    "work_mode": str(p.get("work_mode") or ""),
                    "url": str(p.get("url") or ""),
                }
            )
    matched_postings.sort(key=lambda item: (item["title"].lower(), item["family"]))

    # Sector scorecard enrichment
    sector_row = _find_sector_row(sector, scorecard)
    sector_opportunity_tier = str(sector_row.get("opportunity_tier") or "Opaque / Low Public ATS")
    sector_top_stacks = list(sector_row.get("top_cloud_stacks") or [])
    sector_top_legacy = list(sector_row.get("top_legacy_systems") or [])
    sector_compliance = list(sector_row.get("top_compliance") or [])
    recommended_flagship_proof = str(
        sector_row.get("recommended_flagship_proof")
        or recommend_flagship_proof(
            sector=sector,
            top_job_family=sector_row.get("top_job_family"),
            top_cloud_stacks=sector_top_stacks,
            top_legacy_systems=sector_top_legacy,
            top_compliance=sector_compliance,
        )
    )

    ats_label = ATS_DISPLAY_NAMES.get(ats_provider, ats_provider)
    outreach_pitch_angles = _build_pitch_angles(
        company_name=company_name,
        rank=rank,
        sector=sector,
        ats_label=ats_label,
        audit_status=audit_status,
        ai_jobs_found=max(ai_jobs_found, len(matched_postings)),
        live_postings=matched_postings,
        sector_tier=sector_opportunity_tier,
        sector_top_stacks=sector_top_stacks,
        sector_top_legacy=sector_top_legacy,
        sector_compliance=sector_compliance,
        recommended_proof=recommended_flagship_proof,
    )

    return {
        "schema": BRIEF_SCHEMA,
        "rank": rank,
        "company_name": company_name,
        "company_slug": company_slug,
        "sector": sector,
        "industry": industry,
        "domain": domain,
        "ats_provider": ats_provider,
        "ats_label": ats_label,
        "audit_status": audit_status,
        "audit_status_label": STATUS_DISPLAY_NAMES.get(audit_status, audit_status),
        "ai_jobs_found": ai_jobs_found,
        "jds_fetched": jds_fetched,
        "live_postings": matched_postings,
        "sector_opportunity_tier": sector_opportunity_tier,
        "sector_top_stacks": sector_top_stacks,
        "sector_top_legacy_systems": sector_top_legacy,
        "sector_compliance": sector_compliance,
        "recommended_flagship_proof": recommended_flagship_proof,
        "outreach_pitch_angles": outreach_pitch_angles,
    }


def format_company_brief_markdown(brief: dict[str, Any]) -> str:
    """Render a crisp 1-page Markdown enterprise target brief."""
    rank = brief.get("rank", 0)
    company_name = brief.get("company_name", "Unknown Company")
    sector = brief.get("sector", "—")
    industry = brief.get("industry") or "—"
    domain = brief.get("domain") or "—"
    ats_provider = brief.get("ats_provider", "unknown")
    ats_label = brief.get("ats_label") or ATS_DISPLAY_NAMES.get(ats_provider, ats_provider)
    audit_status = brief.get("audit_status", "unknown")
    status_label = brief.get("audit_status_label") or STATUS_DISPLAY_NAMES.get(audit_status, audit_status)
    ai_jobs_found = int(brief.get("ai_jobs_found") or 0)
    jds_fetched = int(brief.get("jds_fetched") or 0)
    tier = brief.get("sector_opportunity_tier", "Opaque / Low Public ATS")
    proof = brief.get("recommended_flagship_proof", "vericite-rag")
    stacks = brief.get("sector_top_stacks") or []
    legacy = brief.get("sector_top_legacy_systems") or []
    compliance = brief.get("sector_compliance") or []
    postings = brief.get("live_postings") or []
    angles = brief.get("outreach_pitch_angles") or []

    lines: list[str] = [
        f"# Enterprise Target Brief: {company_name} (Fortune #{rank})",
        "",
        "## Account & ATS Audit Snapshot",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Fortune 1000 Rank | #{rank} |",
        f"| Sector / Industry | {sector} · {industry} |",
        f"| Primary Domain | `{domain}` |",
        f"| ATS Provider | {ats_label} (`{ats_provider}`) |",
        f"| Audit Status | {status_label} (`{audit_status}`) |",
        f"| Live AI Roles Indexed | {ai_jobs_found} ({jds_fetched} full JDs parsed) |",
        f"| Sector Opportunity Tier | {tier} |",
        f"| Recommended Flagship Proof | `{proof}` |",
        "",
        "## Sector Technical & Compliance Surface",
        "",
        f"- **Top Cloud & AI Stacks:** {', '.join(stacks) if stacks else 'No public JD stack mentions in current snapshot'}",
    ]
    if legacy:
        lines.append(f"- **Legacy / ERP Integration Surface:** {', '.join(legacy)}")
    lines.append(
        f"- **Compliance & Governance Mandates:** {', '.join(compliance) if compliance else 'No explicit mandates parsed in current sector JDs'}"
    )
    lines.append("")

    lines.append("## Live AI Postings")
    lines.append("")
    if postings:
        lines.append("| Role Title | Job Family | Seniority | Disclosed Base | Link |")
        lines.append("| --- | --- | --- | --- | --- |")
        for p in postings:
            title = str(p.get("title") or "").replace("|", "\\|")
            family = str(p.get("family") or "—").replace("|", "\\|")
            seniority = str(p.get("seniority") or "—").replace("|", "\\|")
            salary = str(p.get("salary") or "Not disclosed").replace("|", "\\|")
            url = str(p.get("url") or "")
            link_cell = f"[View]({url})" if url.startswith(("http://", "https://")) else "—"
            lines.append(f"| {title} | {family} | {seniority} | {salary} | {link_cell} |")
    else:
        lines.append(
            f"0 live AI postings indexed via public JSON ATS endpoints for {company_name} "
            f"(audit status: **{status_label}**). Public JSON ATS counts represent a verified lower bound "
            f"and do not attempt to bypass WAFs or private portals."
        )
    lines.append("")

    lines.append("## Tailored Outreach Pitch Angles")
    lines.append("")
    for idx, angle in enumerate(angles, start=1):
        lines.append(f"{idx}. {angle}")
    lines.append("")
    lines.append("---")
    lines.append("*Generated deterministically from `fortune1000_jobs.sqlite` and `sector_scorecard.json`.*")

    return "\n".join(lines) + "\n"
