"""Build the zero-CDN Signal Desk All-1,000 Fortune 1000 Company Lookup & On-Demand Brief Generator (docs/company-lookup.html).

Reads all 1,000 company_receipts and all 1,203 job_postings from data/fortune1000_jobs.sqlite
(plus data/sector_scorecard.json and STATE.json) and emits a self-contained Ink-and-Paper
HTML application with compact embedded JSON, instant search by company name or Fortune rank,
status and 21-sector filtering, an On-Demand 1-Page Enterprise Brief panel, 1-click Copy
1-Page Markdown Brief and Copy 3-Sentence Outreach buttons, and an explicit "What This Does
Not Show" boundary.
"""
from __future__ import annotations

import argparse
import html
import json
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
DEFAULT_SCORECARD = REPO_ROOT / "data" / "sector_scorecard.json"
DEFAULT_STATE = REPO_ROOT / "STATE.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "company-lookup.html"

GITHUB_OWNER = "mehtama1234"
REPO_NAME = "fortune-1000-ai-jobs"
FULL_JD_MIN_LEN = 120
MAX_SAMPLE_ROLES = 10

ATS_LABELS: dict[str, str] = {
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
    "linkedin_scrapecreators": "LinkedIn + Public ATS",
    "unknown": "Custom / Unresolved",
}

PROOF_RATIONALE: dict[str, str] = {
    "trustplane-firewall": (
        "policy-enforced LLM guardrails, PII redaction, and model-risk audit trails"
    ),
    "clinical-audit-workbench": (
        "auditable clinical and regulatory AI verification aligned with HIPAA/PHI and GxP controls"
    ),
    "ai-platform-mesh": (
        "multi-cloud LLM routing, per-tenant FinOps caps, and enterprise ERP/data-bus integration"
    ),
    "vericite-rag": (
        "citation-grounded retrieval and deterministic abstention over internal enterprise corpora"
    ),
    "dataforge-align": (
        "post-training dataset curation, fine-tuning/LoRA pipelines, and deterministic evaluation harnesses"
    ),
    "inferlens-bench": (
        "GPU inference latency/throughput benchmarking and cost-per-token serving optimization"
    ),
}


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_usd(amount: int | None) -> str:
    if amount is None:
        return "Not disclosed"
    return f"${amount:,}"


def _fmt_salary_range(lo: Any, hi: Any) -> str:
    s_lo = int(lo) if lo is not None else None
    s_hi = int(hi) if hi is not None else None
    if s_lo and s_hi:
        return f"${s_lo:,}-${s_hi:,}"
    if s_lo:
        return f"${s_lo:,}+"
    if s_hi:
        return f"Up to ${s_hi:,}"
    return ""


def _short_family(family: str) -> str:
    raw = (family or "").strip()
    if not raw:
        return ""
    if "·" in raw:
        return raw.split("·", 1)[0].strip()
    return raw[:12]


def _safe_json_for_script(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def load_lookup_data(
    db_path: Path,
    scorecard_path: Path,
    state_path: Path,
) -> dict[str, Any]:
    scorecard = json.loads(scorecard_path.read_text(encoding="utf-8"))
    snapshot_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if state_path.exists():
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
            ts = st.get("updated_at_utc") or st.get("last_updated_utc") or ""
            if ts:
                snapshot_date = str(ts)[:10]
        except Exception:
            pass
    elif scorecard.get("generated_at_utc"):
        snapshot_date = str(scorecard["generated_at_utc"])[:10]

    sector_map: dict[str, dict[str, Any]] = {}
    for entry in scorecard.get("sectors", []):
        sec_name = str(entry.get("sector") or "").strip()
        if not sec_name:
            continue
        sector_map[sec_name] = {
            "sector": sec_name,
            "tier": str(entry.get("opportunity_tier") or "Emerging"),
            "top_job_family": str(entry.get("top_job_family") or ""),
            "top_cloud_stacks": list(entry.get("top_cloud_stacks") or []),
            "top_legacy_systems": list(entry.get("top_legacy_systems") or []),
            "top_compliance": list(entry.get("top_compliance") or []),
            "recommended_proof": str(entry.get("recommended_flagship_proof") or "ai-platform-mesh"),
            "audited": int(entry.get("total_f1000_companies") or 0),
            "ai_postings": int(entry.get("ai_postings") or 0),
        }

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        receipt_rows = conn.execute(
            """
            SELECT
                company_slug, rank, company_name, sector, industry, domain,
                ats_provider, status, http_status, ai_jobs_found, jds_fetched,
                checked_at_utc
            FROM company_receipts
            ORDER BY rank ASC
            """
        ).fetchall()

        posting_rows = conn.execute(
            """
            SELECT
                company_slug, rank, title, url, job_family, seniority,
                location, work_mode, salary_min, salary_max,
                length(COALESCE(description_text, '')) AS desc_len
            FROM job_postings
            ORDER BY rank ASC, title ASC
            """
        ).fetchall()
    finally:
        conn.close()

    postings_by_slug: dict[str, list[dict[str, Any]]] = defaultdict(list)
    all_midpoints: list[int] = []
    total_full_jds = 0

    for p in posting_rows:
        slug = str(p["company_slug"] or "")
        desc_len = int(p["desc_len"] or 0)
        if desc_len >= FULL_JD_MIN_LEN:
            total_full_jds += 1
        lo = p["salary_min"]
        hi = p["salary_max"]
        mid: int | None = None
        if lo is not None and hi is not None:
            mid = (int(lo) + int(hi)) // 2
        elif lo is not None:
            mid = int(lo)
        elif hi is not None:
            mid = int(hi)
        if mid is not None:
            all_midpoints.append(mid)

        postings_by_slug[slug].append(
            {
                "title": str(p["title"] or "").strip(),
                "url": str(p["url"] or "").strip(),
                "family": str(p["job_family"] or "").strip(),
                "seniority": str(p["seniority"] or "").strip(),
                "salary_min": int(lo) if lo is not None else None,
                "salary_max": int(hi) if hi is not None else None,
                "mid": mid,
                "has_full_jd": desc_len >= FULL_JD_MIN_LEN,
            }
        )

    companies: list[dict[str, Any]] = []
    sector_company_counts: Counter[str] = Counter()
    hiring_count = 0
    zero_count = 0

    for r in receipt_rows:
        slug = str(r["company_slug"] or "")
        rank = int(r["rank"] or 0)
        name = str(r["company_name"] or "")
        sector = str(r["sector"] or "")
        industry = str(r["industry"] or "")
        domain = str(r["domain"] or "")
        ats_provider = str(r["ats_provider"] or "unknown")
        receipt_status = str(r["status"] or "zero_ai_roles")
        http_status = int(r["http_status"] or 0)
        checked_at = str(r["checked_at_utc"] or "")[:10]

        posts = postings_by_slug.get(slug, [])
        ai_jobs_found = max(int(r["ai_jobs_found"] or 0), len(posts))
        full_jd_count = sum(1 for p in posts if p["has_full_jd"])
        jds_fetched = max(int(r["jds_fetched"] or 0), full_jd_count)

        effective_status = "indexed" if ai_jobs_found > 0 else receipt_status
        if ai_jobs_found > 0:
            hiring_count += 1
        else:
            zero_count += 1
        sector_company_counts[sector] += 1

        fam_counter = Counter(p["family"] for p in posts if p["family"])
        top_families = [fam for fam, _ in fam_counter.most_common(3)]

        mids = [p["mid"] for p in posts if p["mid"] is not None]
        disclosed_salary_count = len(mids)
        median_usd = int(round(statistics.median(mids))) if mids else None

        sec_info = sector_map.get(sector, {})
        lead_proof_repo = str(sec_info.get("recommended_proof") or "ai-platform-mesh")

        # Prioritize roles with salary & URL, then alphabetical title, capped at MAX_SAMPLE_ROLES
        sorted_posts = sorted(
            posts,
            key=lambda p: (
                0 if p["mid"] is not None else 1,
                0 if p["url"].startswith(("http://", "https://")) else 1,
                p["title"].lower(),
            ),
        )
        sample_roles: list[dict[str, str]] = []
        for p in sorted_posts[:MAX_SAMPLE_ROLES]:
            role_obj: dict[str, str] = {"t": p["title"]}
            if p["url"].startswith(("http://", "https://")):
                role_obj["u"] = p["url"]
            sf = _short_family(p["family"])
            if sf:
                role_obj["f"] = sf
            sal_str = _fmt_salary_range(p["salary_min"], p["salary_max"])
            if sal_str:
                role_obj["s"] = sal_str
            sample_roles.append(role_obj)

        rec_compact: dict[str, Any] = {
            "r": rank,
            "n": name,
            "sl": slug,
            "s": sector,
            "a": ats_provider,
            "st": effective_status,
        }
        if industry:
            rec_compact["in"] = industry
        if domain:
            rec_compact["d"] = domain
        if http_status and http_status != 200:
            rec_compact["h"] = http_status
        if checked_at and checked_at != snapshot_date:
            rec_compact["dt"] = checked_at
        if ai_jobs_found > 0:
            rec_compact["j"] = ai_jobs_found
        if jds_fetched > 0:
            rec_compact["jd"] = jds_fetched
        if top_families:
            rec_compact["tf"] = top_families
        if disclosed_salary_count > 0:
            rec_compact["sc"] = disclosed_salary_count
        if median_usd is not None:
            rec_compact["m"] = median_usd
        if lead_proof_repo and lead_proof_repo != sec_info.get("recommended_proof"):
            rec_compact["pr"] = lead_proof_repo
        if sample_roles:
            rec_compact["sr"] = sample_roles

        companies.append(rec_compact)

    sectors_sorted = sorted(sector_company_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    overall_median_usd = (
        int(round(statistics.median(all_midpoints))) if all_midpoints else None
    )

    return {
        "snapshot_date": snapshot_date,
        "total_companies": len(companies),
        "hiring_companies": hiring_count,
        "zero_ai_companies": zero_count,
        "total_postings": len(posting_rows),
        "total_full_jds": total_full_jds,
        "total_salary_bands": len(all_midpoints),
        "overall_median_usd": overall_median_usd,
        "sectors_list": [{"sector": s, "count": c} for s, c in sectors_sorted],
        "sector_profiles": sector_map,
        "companies": companies,
    }


def render_html(data: dict[str, Any]) -> str:
    repo_url = f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}"
    hiring_pct = round((data["hiring_companies"] / max(data["total_companies"], 1)) * 100.0, 1)
    zero_pct = round((data["zero_ai_companies"] / max(data["total_companies"], 1)) * 100.0, 1)
    jd_pct = round((data["total_full_jds"] / max(data["total_postings"], 1)) * 100.0, 1)

    sector_options_html = "\n".join(
        f'            <option value="{_esc(s["sector"])}">{_esc(s["sector"])} ({s["count"]})</option>'
        for s in data["sectors_list"]
    )

    embedded_payload = {
        "snapshot_date": data["snapshot_date"],
        "github_owner": GITHUB_OWNER,
        "repo_name": REPO_NAME,
        "ats_labels": ATS_LABELS,
        "proof_rationale": PROOF_RATIONALE,
        "sectors": data["sector_profiles"],
        "companies": data["companies"],
    }
    payload_json = _safe_json_for_script(embedded_payload)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Fortune 1000 All-1,000 Company Lookup &amp; On-Demand Brief Generator — Signal Desk</title>
<meta name="description" content="Zero-CDN Signal Desk searchable ledger of all 1,000 audited Fortune 1000 enterprises with instant On-Demand 1-Page Enterprise Brief generation and 1-click Markdown and outreach copy." />
<style>
  :root {{
    --paper: #f3ede2;
    --paper-card: #faf6ee;
    --paper-inset: #ebe2d3;
    --ink: #1f1b18;
    --ink-muted: #5a5148;
    --ink-faint: #7b7065;
    --rust: #9a4a22;
    --rust-dark: #783717;
    --rust-mid: #b9693d;
    --rust-soft: rgba(154, 74, 34, 0.12);
    --rule: #d5c9b6;
    --rule-strong: #b9aa93;
    --shadow: 0 1px 2px rgba(31, 27, 24, 0.06), 0 6px 18px rgba(31, 27, 24, 0.04);
    --font-serif: Georgia, "Iowan Old Style", "Palatino Linotype", "Times New Roman", serif;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  }}

  * {{ box-sizing: border-box; }}

  html, body {{
    margin: 0;
    padding: 0;
    background: var(--paper);
    color: var(--ink);
    font-family: var(--font-sans);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }}

  a {{
    color: var(--rust);
    text-decoration: none;
  }}
  a:hover {{
    color: var(--rust-dark);
    text-decoration: underline;
  }}

  code {{
    font-family: var(--font-mono);
    font-size: 0.87em;
    background: var(--paper-inset);
    padding: 1px 5px;
    border-radius: 3px;
    color: var(--ink);
  }}

  .page {{
    max-width: 1280px;
    margin: 0 auto;
    padding: 24px 20px 64px;
  }}

  .masthead {{
    border-top: 3px solid var(--ink);
    border-bottom: 1px solid var(--rule-strong);
    padding: 18px 0 20px;
    margin-bottom: 20px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
  }}

  .eyebrow {{
    font-family: var(--font-mono);
    font-size: 11px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--rust);
    font-weight: 700;
    margin-bottom: 6px;
  }}

  .masthead h1 {{
    font-family: var(--font-serif);
    font-size: clamp(1.5rem, 2.8vw, 2.15rem);
    font-weight: 700;
    line-height: 1.14;
    letter-spacing: -0.02em;
    margin: 0 0 8px;
    color: var(--ink);
  }}

  .subtitle {{
    margin: 0;
    color: var(--ink-muted);
    font-size: 0.93rem;
    max-width: 740px;
  }}

  .nav-links {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }}

  .btn {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    padding: 7px 12px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper-card);
    color: var(--ink);
    cursor: pointer;
    text-decoration: none;
    transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }}

  .btn:hover {{
    border-color: var(--rust);
    background: var(--paper-inset);
    color: var(--ink);
    text-decoration: none;
  }}

  .btn-primary {{
    background: var(--rust);
    border-color: var(--rust);
    color: var(--paper-card);
  }}

  .btn-primary:hover {{
    background: var(--rust-dark);
    border-color: var(--rust-dark);
    color: var(--paper-card);
  }}

  .btn-ink {{
    background: var(--ink);
    border-color: var(--ink);
    color: var(--paper-card);
  }}

  .btn-ink:hover {{
    background: var(--rust-dark);
    border-color: var(--rust-dark);
    color: var(--paper-card);
  }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 18px;
  }}

  @media (max-width: 920px) {{
    .kpi-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}

  .kpi {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-top: 3px solid var(--ink);
    border-radius: 6px;
    padding: 12px 14px;
    box-shadow: var(--shadow);
  }}

  .kpi.kpi-rust {{
    border-top-color: var(--rust);
  }}

  .kpi-label {{
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    margin-bottom: 4px;
  }}

  .kpi-val {{
    font-family: var(--font-serif);
    font-size: 1.48rem;
    font-weight: 700;
    line-height: 1.1;
    color: var(--ink);
    margin-bottom: 3px;
    font-variant-numeric: tabular-nums;
  }}

  .kpi-sub {{
    font-size: 11px;
    color: var(--ink-faint);
  }}

  .toolbar {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-radius: 6px;
    padding: 14px 16px;
    margin-bottom: 18px;
    box-shadow: var(--shadow);
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}

  .toolbar-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}

  .search-input {{
    flex: 1 1 320px;
    font-family: var(--font-sans);
    font-size: 0.92rem;
    padding: 9px 12px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
  }}

  .search-input:focus {{
    outline: 2px solid var(--rust);
    outline-offset: 1px;
  }}

  .select-group {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
  }}

  .select-wrap {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }}

  .select-ctrl {{
    font-family: var(--font-sans);
    font-size: 0.85rem;
    padding: 7px 10px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    max-width: 240px;
  }}

  .filter-bar {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}

  .filter-pill {{
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 600;
    padding: 6px 11px;
    border-radius: 999px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink-muted);
    cursor: pointer;
    transition: background 0.12s ease, color 0.12s ease, border-color 0.12s ease;
  }}

  .filter-pill:hover {{
    border-color: var(--rust);
    color: var(--ink);
  }}

  .filter-pill.active {{
    background: var(--ink);
    border-color: var(--ink);
    color: var(--paper-card);
  }}

  .result-meta {{
    display: flex;
    align-items: center;
    gap: 10px;
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
  }}

  .reset-link {{
    background: none;
    border: none;
    padding: 0;
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--rust);
    cursor: pointer;
    text-decoration: underline;
  }}

  .workspace {{
    display: grid;
    grid-template-columns: minmax(0, 1.32fr) minmax(360px, 1fr);
    gap: 18px;
    align-items: start;
  }}

  @media (max-width: 980px) {{
    .workspace {{
      grid-template-columns: 1fr;
    }}
  }}

  .ledger-card {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-radius: 6px;
    box-shadow: var(--shadow);
    overflow: hidden;
  }}

  .ledger-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 11px 14px;
    border-bottom: 1px solid var(--rule);
    background: var(--paper-inset);
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
  }}

  .table-wrap {{
    overflow-x: auto;
  }}

  table.ledger {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.87rem;
  }}

  table.ledger th {{
    text-align: left;
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    padding: 9px 10px;
    border-bottom: 1px solid var(--rule-strong);
    background: var(--paper-card);
    white-space: nowrap;
  }}

  table.ledger td {{
    padding: 9px 10px;
    border-bottom: 1px solid var(--rule);
    vertical-align: middle;
  }}

  table.ledger tbody tr {{
    cursor: pointer;
    transition: background 0.1s ease;
  }}

  table.ledger tbody tr:hover {{
    background: var(--paper-inset);
  }}

  table.ledger tbody tr.selected {{
    background: var(--rust-soft);
    box-shadow: inset 3px 0 0 var(--rust);
  }}

  .rank-cell {{
    font-family: var(--font-mono);
    font-weight: 700;
    color: var(--ink-muted);
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
  }}

  .co-title {{
    font-weight: 700;
    color: var(--ink);
    line-height: 1.25;
  }}

  .co-sub {{
    font-size: 0.76rem;
    color: var(--ink-faint);
    margin-top: 2px;
  }}

  .num-cell {{
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  .num-rust {{
    color: var(--rust);
    font-weight: 700;
  }}

  .status-pill {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    padding: 2px 7px;
    border-radius: 999px;
    white-space: nowrap;
  }}

  .status-hiring {{
    background: var(--rust-soft);
    color: var(--rust-dark);
    border: 1px solid var(--rust-mid);
  }}

  .status-zero {{
    background: var(--paper-inset);
    color: var(--ink-muted);
    border: 1px solid var(--rule-strong);
  }}

  .pager {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 11px 14px;
    border-top: 1px solid var(--rule);
    background: var(--paper-card);
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
  }}

  .pager-btns {{
    display: flex;
    gap: 6px;
  }}

  .pager-btn {{
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 4px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    cursor: pointer;
  }}

  .pager-btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}

  .empty-state {{
    padding: 36px 20px;
    text-align: center;
    color: var(--ink-muted);
    font-size: 0.92rem;
  }}

  /* On-Demand Brief Panel */
  .brief-panel {{
    position: sticky;
    top: 16px;
    background: var(--paper-card);
    border: 1px solid var(--rule-strong);
    border-top: 4px solid var(--rust);
    border-radius: 6px;
    box-shadow: var(--shadow);
    padding: 18px;
  }}

  @media (max-width: 980px) {{
    .brief-panel {{
      position: static;
    }}
  }}

  .brief-eyebrow {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--rust);
    font-weight: 700;
    margin-bottom: 6px;
  }}

  .brief-title {{
    font-family: var(--font-serif);
    font-size: 1.45rem;
    font-weight: 700;
    line-height: 1.18;
    margin: 0 0 4px;
    color: var(--ink);
  }}

  .brief-sub {{
    font-size: 0.85rem;
    color: var(--ink-muted);
    margin: 0 0 14px;
  }}

  .brief-actions {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-bottom: 14px;
  }}

  @media (max-width: 480px) {{
    .brief-actions {{
      grid-template-columns: 1fr;
    }}
  }}

  .copy-feedback {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--rust-dark);
    min-height: 16px;
    margin: -6px 0 10px;
  }}

  .receipt-grid {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    margin-bottom: 14px;
  }}

  .receipt-box {{
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 5px;
    padding: 8px 10px;
  }}

  .receipt-lbl {{
    font-family: var(--font-mono);
    font-size: 9.5px;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: var(--ink-faint);
    margin-bottom: 2px;
  }}

  .receipt-val {{
    font-family: var(--font-mono);
    font-size: 0.82rem;
    font-weight: 700;
    color: var(--ink);
    word-break: break-word;
  }}

  .brief-section {{
    border-top: 1px solid var(--rule);
    padding-top: 12px;
    margin-top: 12px;
  }}

  .brief-section h3 {{
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    margin: 0 0 8px;
  }}

  .role-list {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }}

  .role-item {{
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 5px;
    padding: 7px 9px;
    font-size: 0.82rem;
  }}

  .role-top {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
  }}

  .role-title {{
    font-weight: 600;
    color: var(--ink);
  }}

  .role-meta {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    color: var(--ink-faint);
    margin-top: 2px;
  }}

  .chip-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-bottom: 8px;
  }}

  .chip {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    padding: 2px 7px;
    border-radius: 4px;
    background: var(--paper-inset);
    border: 1px solid var(--rule);
    color: var(--ink);
  }}

  .chip-rust {{
    background: var(--rust-soft);
    border-color: var(--rust-mid);
    color: var(--rust-dark);
    font-weight: 600;
  }}

  .proof-box {{
    background: var(--paper);
    border: 1px solid var(--rule-strong);
    border-left: 3px solid var(--rust);
    border-radius: 5px;
    padding: 10px 12px;
    font-size: 0.83rem;
  }}

  .proof-link {{
    font-family: var(--font-mono);
    font-weight: 700;
    font-size: 0.86rem;
    color: var(--rust);
  }}

  .proof-desc {{
    color: var(--ink-muted);
    margin: 4px 0 0;
    font-size: 0.8rem;
  }}

  .outreach-preview {{
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 5px;
    padding: 10px 12px;
    font-size: 0.81rem;
    color: var(--ink);
    line-height: 1.5;
    white-space: pre-wrap;
  }}

  .zero-note {{
    background: var(--paper);
    border: 1px dashed var(--rule-strong);
    border-radius: 5px;
    padding: 10px 12px;
    font-size: 0.82rem;
    color: var(--ink-muted);
  }}

  .boundary-footer {{
    margin-top: 28px;
    background: var(--paper-card);
    border: 1px solid var(--rule-strong);
    border-top: 3px solid var(--ink);
    border-radius: 6px;
    padding: 18px 20px;
    box-shadow: var(--shadow);
  }}

  .boundary-footer h2 {{
    font-family: var(--font-serif);
    font-size: 1.15rem;
    margin: 0 0 10px;
    color: var(--ink);
  }}

  .boundary-footer ul {{
    margin: 0 0 12px;
    padding-left: 20px;
    color: var(--ink-muted);
    font-size: 0.88rem;
  }}

  .boundary-footer li {{
    margin-bottom: 6px;
  }}

  .boundary-footer li strong {{
    color: var(--ink);
  }}

  .colophon {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-faint);
    border-top: 1px solid var(--rule);
    padding-top: 10px;
    margin: 0;
  }}
</style>
</head>
<body>
<main class="page">
  <header class="masthead">
    <div>
      <div class="eyebrow">Signal Desk · All-1,000 Fortune 1000 Audit Ledger · {_esc(data['snapshot_date'])}</div>
      <h1>Fortune 1000 Company Lookup &amp; On-Demand Brief Generator</h1>
      <p class="subtitle">
        Searchable, receipt-backed index of all {data['total_companies']:,} audited Fortune 1000 enterprises
        ({data['hiring_companies']:,} hiring AI across {data['total_postings']:,} live requisitions;
        {data['zero_ai_companies']:,} verified with 0 AI roles). Click any company to generate an instant
        1-page Markdown brief or 3-sentence outreach draft. Zero external CDNs.
      </p>
    </div>
    <nav class="nav-links" aria-label="Desk navigation">
      <a class="btn" href="index.html">← Live Dashboard</a>
      <a class="btn" href="briefing.html">Executive Briefing</a>
      <a class="btn" href="target-briefs.html">Target Briefs</a>
      <a class="btn" href="sectors.html">Sector Matrix</a>
    </nav>
  </header>

  <section class="kpi-grid" aria-label="Audit ledger summary">
    <div class="kpi">
      <div class="kpi-label">Audited Enterprises</div>
      <div class="kpi-val">{data['total_companies']:,}</div>
      <div class="kpi-sub">100% SQLite receipt coverage</div>
    </div>
    <div class="kpi kpi-rust">
      <div class="kpi-label">Hiring AI</div>
      <div class="kpi-val">{data['hiring_companies']:,}</div>
      <div class="kpi-sub">{hiring_pct:.1f}% of Fortune 1000</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Zero AI Roles</div>
      <div class="kpi-val">{data['zero_ai_companies']:,}</div>
      <div class="kpi-sub">{zero_pct:.1f}% verified 0-role receipts</div>
    </div>
    <div class="kpi kpi-rust">
      <div class="kpi-label">Live AI Postings</div>
      <div class="kpi-val">{data['total_postings']:,}</div>
      <div class="kpi-sub">{data['total_full_jds']:,} full JDs ({jd_pct:.1f}%)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Disclosed Base Bands</div>
      <div class="kpi-val">{data['total_salary_bands']:,}</div>
      <div class="kpi-sub">Median {_esc(_fmt_usd(data['overall_median_usd']))}</div>
    </div>
  </section>

  <section class="toolbar" aria-label="Search and filter Fortune 1000 companies">
    <div class="toolbar-row">
      <input
        id="search-input"
        class="search-input"
        type="search"
        placeholder="Search by company name, Fortune rank (e.g. #1, 42, Nvidia, Capital One), ATS, or proof repo..."
        aria-label="Search all 1,000 Fortune 1000 companies"
      />
      <div class="select-group">
        <label class="select-wrap" for="sector-select">
          <span>Sector</span>
          <select id="sector-select" class="select-ctrl" aria-label="Filter by sector">
            <option value="ALL" selected>All 21 Sectors ({data['total_companies']:,})</option>
{sector_options_html}
          </select>
        </label>
        <label class="select-wrap" for="sort-select">
          <span>Sort</span>
          <select id="sort-select" class="select-ctrl" aria-label="Sort companies">
            <option value="rank" selected>Fortune Rank (1 → 1000)</option>
            <option value="jobs">AI Roles (High → Low)</option>
            <option value="median">Median Base (High → Low)</option>
            <option value="name">Company Name (A → Z)</option>
          </select>
        </label>
      </div>
    </div>
    <div class="toolbar-row">
      <div class="filter-bar" role="group" aria-label="Filter by hiring status">
        <button type="button" class="filter-pill active" data-status="ALL">All {data['total_companies']:,}</button>
        <button type="button" class="filter-pill" data-status="HIRING">Hiring AI ({data['hiring_companies']:,})</button>
        <button type="button" class="filter-pill" data-status="ZERO">Zero AI Roles ({data['zero_ai_companies']:,})</button>
      </div>
      <div class="result-meta">
        <span id="result-count">Showing {data['total_companies']:,} of {data['total_companies']:,} enterprises</span>
        <button type="button" id="reset-btn" class="reset-link">Reset</button>
      </div>
    </div>
  </section>

  <section class="workspace" aria-label="Company ledger and On-Demand Brief Generator">
    <div class="ledger-card">
      <div class="ledger-head">
        <span>Click any enterprise row to inspect its receipt and generate a 1-page brief</span>
        <span id="page-indicator">Page 1</span>
      </div>
      <div class="table-wrap">
        <table class="ledger" aria-label="Fortune 1000 company audit ledger">
          <thead>
            <tr>
              <th>Rank</th>
              <th>Enterprise</th>
              <th>Sector</th>
              <th>Status</th>
              <th>AI Roles</th>
              <th>Median Base</th>
            </tr>
          </thead>
          <tbody id="company-tbody"></tbody>
        </table>
      </div>
      <div id="empty-state" class="empty-state" style="display:none;">
        No Fortune 1000 enterprises match the active search query and filters.
      </div>
      <div class="pager">
        <span id="pager-range">Rows 1–50</span>
        <div class="pager-btns">
          <button type="button" id="prev-page" class="pager-btn">← Prev</button>
          <button type="button" id="next-page" class="pager-btn">Next →</button>
        </div>
      </div>
    </div>

    <aside id="brief-panel" class="brief-panel" aria-live="polite" aria-label="On-Demand 1-Page Enterprise Brief">
      <div id="brief-content"></div>
    </aside>
  </section>

  <footer class="boundary-footer">
    <h2>What This Does Not Show</h2>
    <ul>
      <li><strong>Point-in-time public lower bound:</strong> Counts reflect externally advertised AI requisitions captured in <code>data/fortune1000_jobs.sqlite</code> on {_esc(data['snapshot_date'])}. A status of <em>Zero AI Roles</em> records 0 matching public requisitions in the audit snapshot, not the absence of internal ML teams, vendor AI platforms, or confidential searches.</li>
      <li><strong>Sample-role cap in browser lookup:</strong> To keep this zero-CDN page fast and compact offline, up to {MAX_SAMPLE_ROLES} representative open roles are embedded per hiring enterprise (prioritizing roles with disclosed pay and direct links). All {data['total_postings']:,} deduplicated postings remain queryable via <code>scripts/generate_company_brief.py</code> and the SQLite ledger.</li>
      <li><strong>Base salary only, never total compensation:</strong> Disclosed median USD figures reflect base-salary midpoints stated in public job descriptions only ({data['total_salary_bands']:,} of {data['total_postings']:,} postings). Equity/RSUs, annual bonuses, and sign-on packages are excluded, and undisclosed roles are never imputed.</li>
      <li><strong>WAF-gated or private career portals:</strong> Passive auditing respects anti-bot gates and non-public portals without bypass attempts; every company receipt is logged transparently with its verified provider and HTTP status.</li>
    </ul>
    <p class="colophon">
      Signal Desk · Zero-CDN Static Build · Generated deterministically from <code>data/fortune1000_jobs.sqlite</code> and <code>data/sector_scorecard.json</code> ·
      <a href="{_esc(repo_url)}" target="_blank" rel="noopener noreferrer">{_esc(GITHUB_OWNER)}/{_esc(REPO_NAME)} ↗</a>
    </p>
  </footer>
</main>

<script>
(function () {{
  var DATA = {payload_json};
  var SECTORS = DATA.sectors || {{}};
  var ATS_LABELS = DATA.ats_labels || {{}};
  var PROOF_RATIONALE = DATA.proof_rationale || {{}};
  var SNAPSHOT_DATE = DATA.snapshot_date || "";
  var GITHUB_OWNER = DATA.github_owner || "mehtama1234";
  var COMPANIES = (DATA.companies || []).map(function (raw) {{
    var sec = SECTORS[raw.s] || {{}};
    return {{
      rank: raw.r,
      name: raw.n,
      slug: raw.sl,
      sector: raw.s,
      industry: raw["in"] || "",
      domain: raw.d || "",
      ats_provider: raw.a || "unknown",
      status: raw.st || "zero_ai_roles",
      http_status: raw.h != null ? raw.h : 200,
      checked_at: raw.dt || SNAPSHOT_DATE,
      ai_jobs_found: raw.j || 0,
      jds_fetched: raw.jd || 0,
      top_families: raw.tf || [],
      disclosed_salary_count: raw.sc || 0,
      median_usd: raw.m != null ? raw.m : null,
      lead_proof_repo: raw.pr || sec.recommended_proof || "ai-platform-mesh",
      sample_roles: raw.sr || []
    }};
  }});
  var PAGE_SIZE = 50;

  var state = {{
    status: "ALL",
    sector: "ALL",
    sort: "rank",
    query: "",
    page: 1,
    selectedSlug: COMPANIES.length ? COMPANIES[0].slug : ""
  }};

  var searchInput = document.getElementById("search-input");
  var sectorSelect = document.getElementById("sector-select");
  var sortSelect = document.getElementById("sort-select");
  var resetBtn = document.getElementById("reset-btn");
  var resultCount = document.getElementById("result-count");
  var pageIndicator = document.getElementById("page-indicator");
  var pagerRange = document.getElementById("pager-range");
  var prevBtn = document.getElementById("prev-page");
  var nextBtn = document.getElementById("next-page");
  var tbody = document.getElementById("company-tbody");
  var emptyState = document.getElementById("empty-state");
  var briefContent = document.getElementById("brief-content");
  var briefPanel = document.getElementById("brief-panel");
  var statusPills = Array.prototype.slice.call(document.querySelectorAll(".filter-pill"));

  var bySlug = {{}};
  COMPANIES.forEach(function (c) {{
    bySlug[c.slug] = c;
  }});

  function escHtml(val) {{
    return String(val == null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  function fmtUsd(n) {{
    if (n == null || isNaN(n)) return "Not disclosed";
    return "$" + Math.round(n).toLocaleString("en-US");
  }}

  function atsLabel(key) {{
    return ATS_LABELS[key] || key || "Unknown";
  }}

  function statusLabel(c) {{
    return c.ai_jobs_found > 0 ? "Hiring AI" : "Zero AI Roles";
  }}

  function buildMarkdownBrief(c) {{
    var sec = SECTORS[c.sector] || {{}};
    var stacks = sec.top_cloud_stacks || [];
    var legacy = sec.top_legacy_systems || [];
    var comp = sec.top_compliance || [];
    var tier = sec.tier || "Emerging";
    var proof = c.lead_proof_repo || sec.recommended_proof || "ai-platform-mesh";
    var proofDesc = PROOF_RATIONALE[proof] || "production AI architecture and deterministic governance controls";
    var lines = [
      "# Enterprise Target Brief: " + c.name + " (Fortune #" + c.rank + ")",
      "",
      "## Account & Verified ATS Receipt",
      "",
      "| Field | Value |",
      "| --- | --- |",
      "| Fortune 1000 Rank | #" + c.rank + " |",
      "| Sector / Industry | " + c.sector + (c.industry ? " · " + c.industry : "") + " |",
      "| Primary Domain | `" + (c.domain || "—") + "` |",
      "| ATS Provider | " + atsLabel(c.ats_provider) + " (`" + c.ats_provider + "`) |",
      "| Audit Status | " + statusLabel(c) + " (`" + c.status + "`, HTTP " + (c.http_status || 0) + ") |",
      "| Snapshot Date | " + (c.checked_at || SNAPSHOT_DATE) + " |",
      "| Live AI Roles Indexed | " + c.ai_jobs_found + " (" + c.jds_fetched + " full JDs parsed) |",
      "| Disclosed Base Salary | " + (c.disclosed_salary_count > 0 ? c.disclosed_salary_count + " bands (median " + fmtUsd(c.median_usd) + ")" : "Not disclosed") + " |",
      "| Sector Opportunity Tier | " + tier + " |",
      "| Lead Proof Repository | `" + proof + "` (https://github.com/" + GITHUB_OWNER + "/" + proof + ") |",
      "",
      "## Sector Stack & Compliance Profile",
      "",
      "- **Top Cloud & AI Stacks:** " + (stacks.length ? stacks.join(", ") : "No public JD stack mentions in current snapshot"),
      "- **Legacy / ERP Integration Surface:** " + (legacy.length ? legacy.join(", ") : "None cited in current sector JDs"),
      "- **Compliance & Governance Mandates:** " + (comp.length ? comp.join(", ") : "No explicit mandates parsed in current sector JDs"),
      ""
    ];

    lines.push("## Sample Open AI Roles");
    lines.push("");
    if (c.sample_roles && c.sample_roles.length) {{
      lines.push("| Role Title | Family | Disclosed Base | Link |");
      lines.push("| --- | --- | --- | --- |");
      c.sample_roles.forEach(function (r) {{
        var t = (r.t || "").replace(/\\|/g, "\\\\|");
        var f = (r.f || "—").replace(/\\|/g, "\\\\|");
        var s = (r.s || "Not disclosed").replace(/\\|/g, "\\\\|");
        var u = r.u ? "[View](" + r.u + ")" : "—";
        lines.push("| " + t + " | " + f + " | " + s + " | " + u + " |");
      }});
      if (c.ai_jobs_found > c.sample_roles.length) {{
        lines.push("");
        lines.push("*Showing " + c.sample_roles.length + " of " + c.ai_jobs_found + " indexed AI postings for " + c.name + ".*");
      }}
    }} else {{
      lines.push("0 live AI postings indexed in the " + (c.checked_at || SNAPSHOT_DATE) + " snapshot for " + c.name + " (" + atsLabel(c.ats_provider) + "). Counts represent a verified public lower bound.");
    }}

    lines.push("");
    lines.push("## Recommended Proof & Pitch");
    lines.push("");
    lines.push("- **Lead With `" + proof + "`:** Demonstrates " + proofDesc + ".");
    lines.push("- **3-Sentence Outreach:** " + buildOutreach(c));
    lines.push("");
    lines.push("---");
    lines.push("*Generated on-demand from `fortune1000_jobs.sqlite` and `sector_scorecard.json` (" + SNAPSHOT_DATE + ").*");
    return lines.join("\\n") + "\\n";
  }}

  function buildOutreach(c) {{
    var sec = SECTORS[c.sector] || {{}};
    var stacks = (sec.top_cloud_stacks || []).slice(0, 2);
    var comp = (sec.top_compliance || []).slice(0, 2);
    var proof = c.lead_proof_repo || sec.recommended_proof || "ai-platform-mesh";
    var proofDesc = PROOF_RATIONALE[proof] || "production AI architecture and deterministic evaluation controls";
    var repoLink = "https://github.com/" + GITHUB_OWNER + "/" + proof;

    var s1;
    if (c.ai_jobs_found > 0) {{
      var famNote = (c.top_families && c.top_families.length) ? " led by " + c.top_families[0] : "";
      var compNote = c.disclosed_salary_count > 0
        ? " (" + c.disclosed_salary_count + " disclosing base bands around " + fmtUsd(c.median_usd) + " median)"
        : "";
      s1 = "Hi [Name] — I saw " + c.name + " (Fortune #" + c.rank + ") is hiring across " +
        c.ai_jobs_found + " live AI requisition" + (c.ai_jobs_found === 1 ? "" : "s") +
        " on " + atsLabel(c.ats_provider) + famNote + compNote + ".";
    }} else {{
      s1 = "Hi [Name] — I track Fortune 1000 AI hiring across " + c.sector + " and noticed " +
        c.name + " (Fortune #" + c.rank + ") currently shows 0 public AI requisitions on " +
        atsLabel(c.ats_provider) + ", which is often an ideal window to align on architecture ahead of upcoming headcount.";
    }}

    var ctxBits = [];
    if (stacks.length) ctxBits.push(stacks.join(" and "));
    if (comp.length) ctxBits.push(comp.join(" / ") + " governance");
    var ctxPhrase = ctxBits.length ? " tailored to " + c.sector + " requirements around " + ctxBits.join(" under ") : " tailored to " + c.sector + " production requirements";

    var s2 = "I built " + proof + " (" + proofDesc + ")" + ctxPhrase + ".";
    var s3 = "Happy to share a 2-minute walkthrough or the live code and audit artifacts here if useful for your team: " + repoLink + ".";
    return s1 + " " + s2 + " " + s3;
  }}

  function copyText(text, label) {{
    var fb = document.getElementById("copy-feedback");
    function done(ok) {{
      if (!fb) return;
      fb.textContent = ok ? "Copied " + label + " to clipboard." : "Clipboard unavailable — select and copy manually.";
      setTimeout(function () {{
        if (fb && fb.textContent.indexOf(label) !== -1) fb.textContent = "";
      }}, 2600);
    }}
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(text).then(function () {{ done(true); }}, function () {{ fallbackCopy(text, done); }});
    }} else {{
      fallbackCopy(text, done);
    }}
  }}

  function fallbackCopy(text, cb) {{
    try {{
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.left = "-9999px";
      document.body.appendChild(ta);
      ta.select();
      var ok = document.execCommand("copy");
      document.body.removeChild(ta);
      cb(!!ok);
    }} catch (e) {{
      cb(false);
    }}
  }}

  function renderChips(items, emptyText, cls) {{
    if (!items || !items.length) {{
      return '<span class="chip">' + escHtml(emptyText) + '</span>';
    }}
    return items.map(function (item) {{
      return '<span class="chip ' + (cls || "") + '">' + escHtml(item) + '</span>';
    }}).join("");
  }}

  function renderBrief(c) {{
    if (!c) {{
      briefContent.innerHTML = '<div class="empty-state">Select a Fortune 1000 enterprise from the ledger to inspect its brief.</div>';
      return;
    }}
    var sec = SECTORS[c.sector] || {{}};
    var tier = sec.tier || "Emerging";
    var proof = c.lead_proof_repo || sec.recommended_proof || "ai-platform-mesh";
    var proofDesc = PROOF_RATIONALE[proof] || "production AI architecture and deterministic evaluation controls";
    var proofUrl = "https://github.com/" + GITHUB_OWNER + "/" + proof;
    var outreachText = buildOutreach(c);

    var rolesHtml = "";
    if (c.sample_roles && c.sample_roles.length) {{
      rolesHtml = '<ul class="role-list">' + c.sample_roles.map(function (r) {{
        var titlePart = r.u
          ? '<a class="role-title" href="' + escHtml(r.u) + '" target="_blank" rel="noopener noreferrer">' + escHtml(r.t) + ' ↗</a>'
          : '<span class="role-title">' + escHtml(r.t) + '</span>';
        var metaBits = [];
        if (r.f) metaBits.push(r.f);
        if (r.s) metaBits.push(r.s);
        var metaHtml = metaBits.length ? '<div class="role-meta">' + escHtml(metaBits.join(" · ")) + '</div>' : '';
        return '<li class="role-item"><div class="role-top">' + titlePart + '</div>' + metaHtml + '</li>';
      }}).join("") + '</ul>';
      if (c.ai_jobs_found > c.sample_roles.length) {{
        rolesHtml += '<div class="role-meta" style="margin-top:6px;">Showing ' + c.sample_roles.length + ' of ' + c.ai_jobs_found + ' indexed AI roles.</div>';
      }}
    }} else {{
      rolesHtml = '<div class="zero-note">0 live AI roles captured in the ' + escHtml(c.checked_at || SNAPSHOT_DATE) + ' snapshot via ' + escHtml(atsLabel(c.ats_provider)) + '. Public counts represent a verified lower bound.</div>';
    }}

    var famHtml = (c.top_families && c.top_families.length)
      ? '<div class="brief-section"><h3>Active Job Families</h3><div class="chip-row">' + renderChips(c.top_families, "None", "chip-rust") + '</div></div>'
      : '';

    var statusCls = c.ai_jobs_found > 0 ? "status-hiring" : "status-zero";

    briefContent.innerHTML =
      '<div class="brief-eyebrow">' +
        '<span>On-Demand 1-Page Brief · Fortune #' + escHtml(c.rank) + '</span>' +
        '<span class="status-pill ' + statusCls + '">' + escHtml(statusLabel(c)) + '</span>' +
      '</div>' +
      '<h2 class="brief-title">' + escHtml(c.name) + '</h2>' +
      '<p class="brief-sub">' + escHtml(c.sector) + (c.industry ? ' · ' + escHtml(c.industry) : '') + (c.domain ? ' · <code>' + escHtml(c.domain) + '</code>' : '') + '</p>' +

      '<div class="brief-actions">' +
        '<button type="button" id="copy-md-btn" class="btn btn-primary">Copy 1-Page Markdown Brief</button>' +
        '<button type="button" id="copy-outreach-btn" class="btn btn-ink">Copy 3-Sentence Outreach</button>' +
      '</div>' +
      '<div id="copy-feedback" class="copy-feedback" role="status"></div>' +

      '<div class="receipt-grid">' +
        '<div class="receipt-box"><div class="receipt-lbl">Verified ATS</div><div class="receipt-val">' + escHtml(atsLabel(c.ats_provider)) + '</div></div>' +
        '<div class="receipt-box"><div class="receipt-lbl">Receipt Status</div><div class="receipt-val">' + escHtml(c.status) + ' (HTTP ' + escHtml(c.http_status || 0) + ')</div></div>' +
        '<div class="receipt-box"><div class="receipt-lbl">Live AI Roles</div><div class="receipt-val">' + escHtml(c.ai_jobs_found) + ' (' + escHtml(c.jds_fetched) + ' full JDs)</div></div>' +
        '<div class="receipt-box"><div class="receipt-lbl">Disclosed Base</div><div class="receipt-val">' + (c.disclosed_salary_count > 0 ? escHtml(fmtUsd(c.median_usd)) + ' (' + escHtml(c.disclosed_salary_count) + ')' : 'Not disclosed') + '</div></div>' +
      '</div>' +

      famHtml +

      '<div class="brief-section">' +
        '<h3>Open AI Roles (' + escHtml(c.ai_jobs_found) + ')</h3>' +
        rolesHtml +
      '</div>' +

      '<div class="brief-section">' +
        '<h3>Sector Stack &amp; Compliance (' + escHtml(tier) + ')</h3>' +
        '<div class="receipt-lbl">Cloud &amp; AI Stacks</div>' +
        '<div class="chip-row">' + renderChips(sec.top_cloud_stacks, "No stack signal cited") + '</div>' +
        '<div class="receipt-lbl">Legacy / ERP Surface</div>' +
        '<div class="chip-row">' + renderChips(sec.top_legacy_systems, "None cited") + '</div>' +
        '<div class="receipt-lbl">Compliance Mandates</div>' +
        '<div class="chip-row">' + renderChips(sec.top_compliance, "No mandate cited in JDs") + '</div>' +
      '</div>' +

      '<div class="brief-section">' +
        '<h3>Lead Proof Repository</h3>' +
        '<div class="proof-box">' +
          '<a class="proof-link" href="' + escHtml(proofUrl) + '" target="_blank" rel="noopener noreferrer">' + escHtml(proof) + ' ↗</a>' +
          '<p class="proof-desc">' + escHtml(proofDesc) + '</p>' +
        '</div>' +
      '</div>' +

      '<div class="brief-section">' +
        '<h3>3-Sentence Outreach Draft</h3>' +
        '<div class="outreach-preview">' + escHtml(outreachText) + '</div>' +
      '</div>';

    var copyMdBtn = document.getElementById("copy-md-btn");
    var copyOutreachBtn = document.getElementById("copy-outreach-btn");
    if (copyMdBtn) {{
      copyMdBtn.addEventListener("click", function () {{
        copyText(buildMarkdownBrief(c), "1-Page Markdown Brief");
      }});
    }}
    if (copyOutreachBtn) {{
      copyOutreachBtn.addEventListener("click", function () {{
        copyText(outreachText, "3-Sentence Outreach");
      }});
    }}
  }}

  function getFiltered() {{
    var q = state.query.trim().toLowerCase();
    var rankQuery = null;
    if (q) {{
      var stripped = q.charAt(0) === "#" ? q.slice(1) : q;
      if (/^\\d+$/.test(stripped)) {{
        rankQuery = parseInt(stripped, 10);
      }}
    }}

    var list = COMPANIES.filter(function (c) {{
      if (state.status === "HIRING" && c.ai_jobs_found <= 0) return false;
      if (state.status === "ZERO" && c.ai_jobs_found > 0) return false;
      if (state.sector !== "ALL" && c.sector !== state.sector) return false;
      if (!q) return true;
      if (rankQuery !== null) {{
        return c.rank === rankQuery || String(c.rank).indexOf(String(rankQuery)) === 0;
      }}
      var hay = (
        c.name + " " + c.slug + " #" + c.rank + " " + c.sector + " " +
        c.industry + " " + c.domain + " " + c.ats_provider + " " +
        atsLabel(c.ats_provider) + " " + c.lead_proof_repo
      ).toLowerCase();
      return hay.indexOf(q) !== -1;
    }});

    list.sort(function (a, b) {{
      if (state.sort === "jobs") {{
        if (b.ai_jobs_found !== a.ai_jobs_found) return b.ai_jobs_found - a.ai_jobs_found;
        return a.rank - b.rank;
      }}
      if (state.sort === "median") {{
        var ma = a.median_usd != null ? a.median_usd : -1;
        var mb = b.median_usd != null ? b.median_usd : -1;
        if (mb !== ma) return mb - ma;
        if (b.ai_jobs_found !== a.ai_jobs_found) return b.ai_jobs_found - a.ai_jobs_found;
        return a.rank - b.rank;
      }}
      if (state.sort === "name") {{
        return a.name.localeCompare(b.name);
      }}
      return a.rank - b.rank;
    }});

    return list;
  }}

  function render() {{
    var filtered = getFiltered();
    var total = filtered.length;
    var totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (state.page > totalPages) state.page = totalPages;
    if (state.page < 1) state.page = 1;

    var start = (state.page - 1) * PAGE_SIZE;
    var end = Math.min(start + PAGE_SIZE, total);
    var slice = filtered.slice(start, end);

    resultCount.textContent = "Showing " + total.toLocaleString("en-US") + " of " + COMPANIES.length.toLocaleString("en-US") + " enterprises";
    pageIndicator.textContent = "Page " + state.page + " of " + totalPages;
    pagerRange.textContent = total === 0 ? "0 rows" : "Rows " + (start + 1) + "–" + end + " of " + total;
    prevBtn.disabled = state.page <= 1;
    nextBtn.disabled = state.page >= totalPages;

    if (total === 0) {{
      tbody.innerHTML = "";
      emptyState.style.display = "block";
      return;
    }}
    emptyState.style.display = "none";

    var hasSelectedInFiltered = filtered.some(function (c) {{ return c.slug === state.selectedSlug; }});
    if (!hasSelectedInFiltered && slice.length) {{
      state.selectedSlug = slice[0].slug;
    }}

    tbody.innerHTML = slice.map(function (c) {{
      var isSel = c.slug === state.selectedSlug;
      var statusCls = c.ai_jobs_found > 0 ? "status-hiring" : "status-zero";
      var jobsCls = c.ai_jobs_found > 0 ? "num-cell num-rust" : "num-cell";
      var medText = c.median_usd != null ? fmtUsd(c.median_usd) : "—";
      return '<tr data-slug="' + escHtml(c.slug) + '"' + (isSel ? ' class="selected"' : '') + '>' +
        '<td class="rank-cell">#' + escHtml(c.rank) + '</td>' +
        '<td><div class="co-title">' + escHtml(c.name) + '</div><div class="co-sub">' + escHtml(atsLabel(c.ats_provider)) + (c.domain ? ' · ' + escHtml(c.domain) : '') + '</div></td>' +
        '<td>' + escHtml(c.sector) + '</td>' +
        '<td><span class="status-pill ' + statusCls + '">' + escHtml(statusLabel(c)) + '</span></td>' +
        '<td class="' + jobsCls + '">' + escHtml(c.ai_jobs_found) + '</td>' +
        '<td class="num-cell">' + escHtml(medText) + '</td>' +
      '</tr>';
    }}).join("");

    renderBrief(bySlug[state.selectedSlug] || slice[0]);
  }}

  tbody.addEventListener("click", function (ev) {{
    var tr = ev.target.closest ? ev.target.closest("tr[data-slug]") : null;
    if (!tr) return;
    var slug = tr.getAttribute("data-slug");
    if (!slug || !bySlug[slug]) return;
    state.selectedSlug = slug;
    var rows = tbody.querySelectorAll("tr");
    for (var i = 0; i < rows.length; i += 1) {{
      rows[i].classList.toggle("selected", rows[i].getAttribute("data-slug") === slug);
    }}
    renderBrief(bySlug[slug]);
    if (window.innerWidth <= 980 && briefPanel && briefPanel.scrollIntoView) {{
      briefPanel.scrollIntoView({{ behavior: "smooth", block: "start" }});
    }}
  }});

  statusPills.forEach(function (pill) {{
    pill.addEventListener("click", function () {{
      state.status = pill.getAttribute("data-status") || "ALL";
      state.page = 1;
      statusPills.forEach(function (p) {{ p.classList.remove("active"); }});
      pill.classList.add("active");
      render();
    }});
  }});

  searchInput.addEventListener("input", function () {{
    state.query = searchInput.value || "";
    state.page = 1;
    render();
  }});

  sectorSelect.addEventListener("change", function () {{
    state.sector = sectorSelect.value || "ALL";
    state.page = 1;
    render();
  }});

  sortSelect.addEventListener("change", function () {{
    state.sort = sortSelect.value || "rank";
    state.page = 1;
    render();
  }});

  resetBtn.addEventListener("click", function () {{
    state.status = "ALL";
    state.sector = "ALL";
    state.sort = "rank";
    state.query = "";
    state.page = 1;
    searchInput.value = "";
    sectorSelect.value = "ALL";
    sortSelect.value = "rank";
    statusPills.forEach(function (p) {{
      p.classList.toggle("active", p.getAttribute("data-status") === "ALL");
    }});
    render();
  }});

  prevBtn.addEventListener("click", function () {{
    if (state.page > 1) {{
      state.page -= 1;
      render();
    }}
  }});

  nextBtn.addEventListener("click", function () {{
    state.page += 1;
    render();
  }});

  // Optional deep-link via ?rank=N or ?company=slug
  try {{
    var params = new URLSearchParams(window.location.search || "");
    var qRank = params.get("rank");
    var qCo = params.get("company");
    if (qRank && /^\\d+$/.test(qRank)) {{
      var targetRank = parseInt(qRank, 10);
      var foundByRank = COMPANIES.filter(function (c) {{ return c.rank === targetRank; }})[0];
      if (foundByRank) {{
        state.selectedSlug = foundByRank.slug;
        state.query = "#" + targetRank;
        searchInput.value = state.query;
      }}
    }} else if (qCo) {{
      var qLower = qCo.toLowerCase();
      var foundByCo = COMPANIES.filter(function (c) {{
        return c.slug === qLower || c.name.toLowerCase().indexOf(qLower) !== -1;
      }})[0];
      if (foundByCo) {{
        state.selectedSlug = foundByCo.slug;
        state.query = qCo;
        searchInput.value = qCo;
      }}
    }}
  }} catch (e) {{}}

  render();
}})();
</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build docs/company-lookup.html from data/fortune1000_jobs.sqlite and data/sector_scorecard.json."
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--scorecard", type=Path, default=DEFAULT_SCORECARD)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    data = load_lookup_data(args.db, args.scorecard, args.state)
    html_out = render_html(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_out, encoding="utf-8", newline="\n")
    print(
        f"[OK] Wrote {args.out} ({data['total_companies']} companies, "
        f"{data['hiring_companies']} hiring AI, {data['total_postings']} postings, "
        f"{len(html_out):,} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
