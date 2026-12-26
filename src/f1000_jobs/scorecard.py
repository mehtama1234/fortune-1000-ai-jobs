"""Deterministic 21-Sector Fortune 1000 Enterprise AI Opportunity Scorecard."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

SCORECARD_SCHEMA = "fortune1000.sector_scorecard.v1"

FLAGSHIP_PROOFS: tuple[str, ...] = (
    "vericite-rag",
    "inferlens-bench",
    "dataforge-align",
    "trustplane-firewall",
    "clinical-audit-workbench",
    "ai-platform-mesh",
)

OPPORTUNITY_TIERS: tuple[str, ...] = (
    "High Signal",
    "Emerging",
    "Opaque / Low Public ATS",
)


def _extract_top_names(entries: list[Any] | None, limit: int = 3) -> list[str]:
    if not entries:
        return []
    names: list[str] = []
    for item in entries:
        if isinstance(item, (list, tuple)) and item:
            name = str(item[0]).strip()
        elif isinstance(item, str):
            name = item.strip()
        else:
            continue
        if name:
            names.append(name)
        if len(names) >= limit:
            break
    return names


def classify_opportunity_tier(ai_postings: int, ats_openness_pct: float) -> str:
    """Assign a deterministic enterprise hiring signal tier for a sector."""
    del ats_openness_pct  # reserved for future threshold refinements
    if ai_postings >= 10:
        return "High Signal"
    if ai_postings >= 1:
        return "Emerging"
    return "Opaque / Low Public ATS"


def recommend_flagship_proof(
    sector: str,
    top_job_family: str | None,
    top_cloud_stacks: list[str],
    top_legacy_systems: list[str],
    top_compliance: list[str],
) -> str:
    """Deterministically map a sector's hiring signals to a flagship proof system."""
    family = (top_job_family or "").strip()
    sector_lower = sector.lower()
    compliance_set = set(top_compliance)
    legacy_set = set(top_legacy_systems)
    cloud_set = set(top_cloud_stacks)

    # 1. Clinical / Bio / Healthcare regulatory surface
    if (
        family.startswith("JF10")
        or "Epic / HL7 / FHIR" in legacy_set
        or "health care" in sector_lower
        or "food & drug stores" in sector_lower
        or (
            "HIPAA / PHI" in compliance_set
            and "SAP / S4HANA" not in legacy_set
            and "SharePoint / M365" not in legacy_set
        )
    ):
        return "clinical-audit-workbench"

    # 2. Security, Governance & Model Risk
    if (
        family.startswith("JF09")
        or family.startswith("JF12")
        or "SR 11-7 / Model Risk" in compliance_set
        or "EU AI Act" in compliance_set
        or "financials" in sector_lower
        or "aerospace & defense" in sector_lower
    ):
        return "trustplane-firewall"

    # 3. Inference, Serving & GPU Platform
    if (
        family.startswith("JF05")
        or family.startswith("JF06")
        or "vLLM / SGLang / TensorRT" in cloud_set
        or "CUDA / Triton Kernels" in cloud_set
        or "telecommunications" in sector_lower
    ):
        return "inferlens-bench"

    # 4. Post-Training, Fine-Tuning & Alignment
    if (
        family.startswith("JF01")
        or family.startswith("JF02")
        or "Fine-Tuning / LoRA / RLHF" in cloud_set
        or "technology" in sector_lower
        or "media" in sector_lower
    ):
        return "dataforge-align"

    # 5. Legacy ERP / OT / Multi-System Agentic Platform Mesh
    if (
        family.startswith("JF04")
        or family.startswith("JF08")
        or family.startswith("JF11")
        or bool(
            legacy_set
            & {
                "SAP / S4HANA",
                "Salesforce",
                "ServiceNow",
                "Kafka / Spark / Airflow",
                "SCADA / PLC / OT",
            }
        )
        or any(
            kw in sector_lower
            for kw in (
                "energy",
                "transportation",
                "engineering & construction",
                "materials",
                "motor vehicles",
            )
        )
    ):
        return "ai-platform-mesh"

    # 6. Grounded Enterprise RAG & Knowledge Systems (default)
    return "vericite-rag"


def build_sector_scorecard(analytics: dict[str, Any]) -> dict[str, Any]:
    """Build the deterministic 21-sector Fortune 1000 enterprise AI opportunity scorecard."""
    sector_breakdown = analytics.get("sector_breakdown") or {}
    rows: list[dict[str, Any]] = []

    for sector_name, raw in sector_breakdown.items():
        total_companies = int(raw.get("total_f1000_companies") or 0)
        verified_companies = int(raw.get("public_ats_verified_companies") or 0)
        ai_postings = int(raw.get("ai_postings") or 0)

        ats_openness_pct = round((verified_companies / total_companies) * 100.0, 1) if total_companies > 0 else 0.0
        postings_per_verified = round(ai_postings / verified_companies, 2) if verified_companies > 0 else 0.0

        top_families = _extract_top_names(raw.get("top_job_families"), limit=1)
        top_job_family = top_families[0] if top_families else None
        top_cloud_stacks = _extract_top_names(raw.get("top_cloud_ai_stacks"), limit=3)
        top_legacy_systems = _extract_top_names(raw.get("top_legacy_systems"), limit=3)
        top_compliance = _extract_top_names(raw.get("top_compliance_mandates"), limit=3)

        recommended_proof = recommend_flagship_proof(
            sector=str(sector_name),
            top_job_family=top_job_family,
            top_cloud_stacks=top_cloud_stacks,
            top_legacy_systems=top_legacy_systems,
            top_compliance=top_compliance,
        )
        opportunity_tier = classify_opportunity_tier(ai_postings, ats_openness_pct)

        rows.append(
            {
                "sector": str(sector_name),
                "total_f1000_companies": total_companies,
                "public_ats_verified_companies": verified_companies,
                "ats_openness_pct": ats_openness_pct,
                "ai_postings": ai_postings,
                "postings_per_verified_company": postings_per_verified,
                "top_job_family": top_job_family,
                "top_cloud_stacks": top_cloud_stacks,
                "top_legacy_systems": top_legacy_systems,
                "top_compliance": top_compliance,
                "recommended_flagship_proof": recommended_proof,
                "opportunity_tier": opportunity_tier,
            }
        )

    rows.sort(key=lambda r: (-r["ai_postings"], -r["ats_openness_pct"], r["sector"]))

    tier_counts = {tier: 0 for tier in OPPORTUNITY_TIERS}
    for r in rows:
        tier_counts[r["opportunity_tier"]] = tier_counts.get(r["opportunity_tier"], 0) + 1

    proof_counter = Counter(r["recommended_flagship_proof"] for r in rows)
    flagship_proof_counts = {proof: proof_counter.get(proof, 0) for proof in FLAGSHIP_PROOFS}

    return {
        "schema": SCORECARD_SCHEMA,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_analytics_generated_at_utc": str(analytics.get("generated_at_utc") or ""),
        "total_sectors": len(rows),
        "tier_counts": tier_counts,
        "flagship_proof_counts": flagship_proof_counts,
        "sectors": rows,
    }
