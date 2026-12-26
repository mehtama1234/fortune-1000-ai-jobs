"""Deterministic deep analytics over fortune1000_jobs.sqlite + Startup ATS comparison."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from f1000_jobs.extractor import (  # noqa: E402
    CLOUD_AI_PATTERNS,
    COMPLIANCE_PATTERNS,
    LEGACY_ENTERPRISE_PATTERNS,
    extract_tags,
)

DB_PATH = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
OUT_PATH = REPO_ROOT / "data" / "fortune1000_analytics.json"
STARTUP_DB = Path(r"C:\Users\mehta\.gemini\antigravity\scratch\ai-engineering-portfolio\data\canonical\expansion.sqlite")


def _file_sha256(path: Path) -> str:
    if not path.is_file():
        return ""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_analytics() -> dict[str, Any]:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    receipts = [dict(r) for r in conn.execute("SELECT * FROM company_receipts ORDER BY rank ASC").fetchall()]
    postings = [dict(r) for r in conn.execute("SELECT * FROM job_postings ORDER BY rank ASC").fetchall()]
    conn.close()

    by_status = Counter(r["status"] for r in receipts)
    by_provider = Counter(r["ats_provider"] for r in receipts)
    by_sector_companies = Counter(r["sector"] for r in receipts)
    by_sector_indexed = Counter(r["sector"] for r in receipts if r["status"] in ("indexed", "zero_ai_roles"))
    by_sector_postings = Counter(p["sector"] for p in postings)

    by_family = Counter(p["job_family"] for p in postings)
    by_seniority = Counter(p["seniority"] for p in postings)
    by_work_mode = Counter(p["work_mode"] for p in postings)
    by_company_postings = Counter((p["rank"], p["company_name"], p["sector"], p["ats_provider"]) for p in postings)

    cloud_ai_counts: Counter[str] = Counter()
    legacy_counts: Counter[str] = Counter()
    compliance_counts: Counter[str] = Counter()
    sector_families: dict[str, Counter[str]] = defaultdict(Counter)
    sector_stacks: dict[str, Counter[str]] = defaultdict(Counter)
    sector_legacy: dict[str, Counter[str]] = defaultdict(Counter)
    sector_compliance: dict[str, Counter[str]] = defaultdict(Counter)
    salary_midpoints: list[int] = []
    salary_by_family: dict[str, list[int]] = defaultdict(list)

    full_jd_count = 0
    for p in postings:
        desc = p.get("description_text") or ""
        if len(desc) >= 120:
            full_jd_count += 1
        combined = f"{p['title']}\n{desc}"
        c_tags = extract_tags(combined, CLOUD_AI_PATTERNS)
        l_tags = extract_tags(combined, LEGACY_ENTERPRISE_PATTERNS)
        comp_tags = extract_tags(combined, COMPLIANCE_PATTERNS)

        sector_families[p["sector"]][p["job_family"]] += 1
        for t in c_tags:
            cloud_ai_counts[t] += 1
            sector_stacks[p["sector"]][t] += 1
        for t in l_tags:
            legacy_counts[t] += 1
            sector_legacy[p["sector"]][t] += 1
        for t in comp_tags:
            compliance_counts[t] += 1
            sector_compliance[p["sector"]][t] += 1

        if p.get("salary_min") and p.get("salary_max"):
            mid = (int(p["salary_min"]) + int(p["salary_max"])) // 2
            salary_midpoints.append(mid)
            salary_by_family[p["job_family"]].append(mid)

    # Read-only reference check on expansion.sqlite (never mutate!)
    startup_sha = _file_sha256(STARTUP_DB)

    top_companies = [
        {"rank": rank, "company": name, "sector": sector, "ats_provider": prov, "ai_postings": cnt}
        for (rank, name, sector, prov), cnt in by_company_postings.most_common(35)
    ]

    sector_breakdown = {}
    for sector in sorted(by_sector_companies.keys()):
        sector_breakdown[sector] = {
            "total_f1000_companies": by_sector_companies[sector],
            "public_ats_verified_companies": by_sector_indexed[sector],
            "ai_postings": by_sector_postings[sector],
            "top_job_families": sector_families[sector].most_common(5),
            "top_cloud_ai_stacks": sector_stacks[sector].most_common(6),
            "top_legacy_systems": sector_legacy[sector].most_common(5),
            "top_compliance_mandates": sector_compliance[sector].most_common(5),
        }

    salary_summary = {
        "postings_with_salary": len(salary_midpoints),
        "median_midpoint_usd": int(statistics.median(salary_midpoints)) if salary_midpoints else None,
        "p25_midpoint_usd": int(statistics.quantiles(salary_midpoints, n=4)[0]) if len(salary_midpoints) >= 4 else None,
        "p75_midpoint_usd": int(statistics.quantiles(salary_midpoints, n=4)[2]) if len(salary_midpoints) >= 4 else None,
        "by_job_family_median_usd": {
            fam: {"count": len(vals), "median_usd": int(statistics.median(vals))}
            for fam, vals in sorted(salary_by_family.items(), key=lambda kv: -len(kv[1]))
            if len(vals) >= 2
        },
    }

    report = {
        "schema": "fortune1000.analytics.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "coverage": {
            "total_companies_audited": len(receipts),
            "companies_with_verified_public_ats": by_status["indexed"] + by_status["zero_ai_roles"],
            "companies_with_ai_postings": by_status["indexed"],
            "companies_zero_ai_roles": by_status["zero_ai_roles"],
            "companies_workday_maintenance": by_status["workday_maintenance"],
            "companies_blocked_antibot": by_status["blocked_antibot"],
            "companies_unsupported_ats": by_status["unsupported_ats"],
            "companies_no_public_ats_found": by_status["no_public_ats_found"],
            "companies_http_error": by_status["http_error"],
            "total_ai_postings": len(postings),
            "postings_with_full_jd": full_jd_count,
        },
        "by_ats_provider": dict(by_provider.most_common()),
        "by_job_family": dict(by_family.most_common()),
        "by_seniority": dict(by_seniority.most_common()),
        "by_work_mode": dict(by_work_mode.most_common()),
        "cloud_ai_stack_mentions": dict(cloud_ai_counts.most_common()),
        "legacy_enterprise_mentions": dict(legacy_counts.most_common()),
        "compliance_mandate_mentions": dict(compliance_counts.most_common()),
        "salary_summary": salary_summary,
        "top_hiring_companies": top_companies,
        "sector_breakdown": sector_breakdown,
        "reference_integrity": {
            "expansion_sqlite_sha256": startup_sha,
            "expansion_sqlite_unmodified": startup_sha.upper()
            == "8A7F48965217673224AEAE78CCDD8FCE76746F4A915D877748116C3655BC095B",
        },
    }
    OUT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {OUT_PATH} ({len(postings)} postings across {len(receipts)} audited companies)")
    return report


if __name__ == "__main__":
    run_analytics()
