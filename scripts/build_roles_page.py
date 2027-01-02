"""Build the zero-CDN Signal Desk All-1,203 Live Role & Salary Explorer (docs/roles.html).

Reads all live job postings from data/fortune1000_jobs.sqlite (omitting raw
description_text to keep the HTML fast and compact under 600 KB) and emits a
self-contained Ink-and-Paper HTML page (zero CDN, zero green) with:
- Interactive filters: keyword search (title/company/location), Job Family
  (All or JF01-JF12), Sector (All or 21 sectors), Seniority, Work Mode
  (All / Remote / Hybrid / Onsite / Unspecified), Disclosed Salary Only toggle,
  and Sort selector (Disclosed Midpoint Desc / Fortune Rank Asc / Company A-Z)
- Live filtered KPI strip (Matching Roles, Matching Companies, Median Disclosed Midpoint)
- Paginated 50-row table with direct Apply links and 1-click client-side CSV export
- Explicit "What This Does Not Show" boundary
"""
from __future__ import annotations

import argparse
import html
import json
import sqlite3
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
DEFAULT_STATE = REPO_ROOT / "STATE.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "roles.html"

GITHUB_OWNER = "mehtama1234"
REPO_NAME = "fortune-1000-ai-jobs"

FULL_JD_MIN_LEN = 120

PROVIDER_LABELS: dict[str, str] = {
    "linkedin_scrapecreators": "LinkedIn",
    "workday": "Workday",
    "oracle_orc": "Oracle ORC",
    "greenhouse": "Greenhouse",
    "smartrecruiters": "SmartRecruiters",
    "lever": "Lever",
    "ashby": "Ashby",
}

WORK_MODE_ORDER: tuple[str, ...] = ("Remote", "Hybrid", "Onsite", "Unspecified")

SENIORITY_ORDER: tuple[str, ...] = (
    "Exec / VP / Director",
    "Staff / Principal / Lead",
    "Senior",
    "Mid / IC",
    "Intern / Entry",
)


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for embedding inside an inline <script> tag."""
    return (
        json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _median_int(values: list[int]) -> int | None:
    if not values:
        return None
    s = sorted(values)
    n = len(s)
    mid = n // 2
    if n % 2 == 1:
        return s[mid]
    return round((s[mid - 1] + s[mid]) / 2)


def load_roles_context(
    db_path: Path = DEFAULT_DB,
    state_path: Path = DEFAULT_STATE,
) -> dict[str, Any]:
    if not db_path.is_file():
        raise FileNotFoundError(f"Missing SQLite database: {db_path}")

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT
                rank,
                company_name,
                sector,
                title,
                location,
                work_mode,
                job_family,
                seniority,
                salary_min,
                salary_max,
                CASE
                    WHEN length(coalesce(description_text, '')) >= ? THEN 1
                    ELSE 0
                END AS has_full_jd,
                ats_provider,
                url
            FROM job_postings
            ORDER BY rank ASC, company_name ASC, title ASC
            """,
            (FULL_JD_MIN_LEN,),
        ).fetchall()
        max_collected = conn.execute(
            "SELECT MAX(collected_at_utc) FROM job_postings"
        ).fetchone()[0]
    finally:
        conn.close()

    updated_at_utc = str(max_collected or "")
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if state.get("updated_at_utc"):
                updated_at_utc = str(state["updated_at_utc"])
        except (OSError, json.JSONDecodeError):
            pass

    sector_set: set[str] = set()
    family_set: set[str] = set()
    seniority_set: set[str] = set()
    mode_set: set[str] = set()
    provider_set: set[str] = set()
    company_set: set[str] = set()

    family_counts: dict[str, int] = {}
    sector_counts: dict[str, int] = {}
    seniority_counts: dict[str, int] = {}
    mode_counts: dict[str, int] = {}

    full_jd_count = 0
    disclosed_midpoints: list[int] = []

    raw_records: list[dict[str, Any]] = []
    for r in rows:
        rank = int(r["rank"] or 0)
        company = str(r["company_name"] or "").strip()
        sector = str(r["sector"] or "Unknown").strip()
        title = str(r["title"] or "").strip()
        location = str(r["location"] or "").strip()
        work_mode = str(r["work_mode"] or "Unspecified").strip() or "Unspecified"
        job_family = str(r["job_family"] or "Unclassified").strip() or "Unclassified"
        seniority = str(r["seniority"] or "Unspecified").strip() or "Unspecified"
        sal_min = int(r["salary_min"]) if r["salary_min"] is not None else None
        sal_max = int(r["salary_max"]) if r["salary_max"] is not None else None
        if sal_min is not None and sal_min <= 0:
            sal_min = None
        if sal_max is not None and sal_max <= 0:
            sal_max = None
        has_full_jd = int(r["has_full_jd"] or 0)
        provider = str(r["ats_provider"] or "").strip()
        url = str(r["url"] or "").strip()

        sector_set.add(sector)
        family_set.add(job_family)
        seniority_set.add(seniority)
        mode_set.add(work_mode)
        provider_set.add(provider)
        company_set.add(company)

        family_counts[job_family] = family_counts.get(job_family, 0) + 1
        sector_counts[sector] = sector_counts.get(sector, 0) + 1
        seniority_counts[seniority] = seniority_counts.get(seniority, 0) + 1
        mode_counts[work_mode] = mode_counts.get(work_mode, 0) + 1

        if has_full_jd:
            full_jd_count += 1
        if sal_min is not None or sal_max is not None:
            lo = sal_min if sal_min is not None else sal_max
            hi = sal_max if sal_max is not None else sal_min
            if lo is not None and hi is not None:
                disclosed_midpoints.append(round((lo + hi) / 2))

        raw_records.append(
            {
                "rank": rank,
                "company_name": company,
                "sector": sector,
                "title": title,
                "location": location,
                "work_mode": work_mode,
                "job_family": job_family,
                "seniority": seniority,
                "salary_min": sal_min,
                "salary_max": sal_max,
                "has_full_jd": has_full_jd,
                "ats_provider": provider,
                "url": url,
            }
        )

    sectors = sorted(sector_set)
    families = sorted(family_set)
    seniorities = [s for s in SENIORITY_ORDER if s in seniority_set] + sorted(
        s for s in seniority_set if s not in SENIORITY_ORDER
    )
    modes = [m for m in WORK_MODE_ORDER if m in mode_set] + sorted(
        m for m in mode_set if m not in WORK_MODE_ORDER
    )
    providers = sorted(provider_set)

    sector_idx = {v: i for i, v in enumerate(sectors)}
    family_idx = {v: i for i, v in enumerate(families)}
    seniority_idx = {v: i for i, v in enumerate(seniorities)}
    mode_idx = {v: i for i, v in enumerate(modes)}
    provider_idx = {v: i for i, v in enumerate(providers)}

    # Compact array-of-arrays payload (omitting raw description_text)
    # Row tuple order:
    # [0:rank, 1:company_name, 2:sector_idx, 3:title, 4:location, 5:work_mode_idx,
    #  6:job_family_idx, 7:seniority_idx, 8:salary_min, 9:salary_max,
    #  10:has_full_jd, 11:ats_provider_idx, 12:url]
    compact_rows: list[list[Any]] = []
    for rec in raw_records:
        compact_rows.append(
            [
                rec["rank"],
                rec["company_name"],
                sector_idx[rec["sector"]],
                rec["title"],
                rec["location"],
                mode_idx[rec["work_mode"]],
                family_idx[rec["job_family"]],
                seniority_idx[rec["seniority"]],
                rec["salary_min"],
                rec["salary_max"],
                rec["has_full_jd"],
                provider_idx[rec["ats_provider"]],
                rec["url"],
            ]
        )

    payload = {
        "sectors": sectors,
        "families": families,
        "seniorities": seniorities,
        "modes": modes,
        "providers": providers,
        "provider_labels": PROVIDER_LABELS,
        "rows": compact_rows,
    }

    return {
        "total_roles": len(raw_records),
        "total_companies": len(company_set),
        "total_sectors": len(sectors),
        "full_jd_count": full_jd_count,
        "disclosed_count": len(disclosed_midpoints),
        "median_midpoint": _median_int(disclosed_midpoints),
        "updated_at_utc": updated_at_utc,
        "sectors": sectors,
        "families": families,
        "seniorities": seniorities,
        "modes": modes,
        "family_counts": family_counts,
        "sector_counts": sector_counts,
        "seniority_counts": seniority_counts,
        "mode_counts": mode_counts,
        "payload": payload,
    }


def _fmt_usd(val: int | None) -> str:
    if val is None:
        return "—"
    return f"${val:,}"


def render_html(ctx: dict[str, Any]) -> str:
    total_roles: int = ctx["total_roles"]
    total_companies: int = ctx["total_companies"]
    total_sectors: int = ctx["total_sectors"]
    full_jd_count: int = ctx["full_jd_count"]
    disclosed_count: int = ctx["disclosed_count"]
    median_midpoint: int | None = ctx["median_midpoint"]
    updated_at_utc: str = ctx["updated_at_utc"]
    snapshot_date = updated_at_utc[:10] if len(updated_at_utc) >= 10 else "Latest"

    full_jd_pct = (full_jd_count / total_roles * 100.0) if total_roles else 0.0
    disclosed_pct = (disclosed_count / total_roles * 100.0) if total_roles else 0.0

    family_options = ['<option value="">All Job Families (' + f"{total_roles:,}" + ")</option>"]
    for fam in ctx["families"]:
        cnt = ctx["family_counts"].get(fam, 0)
        family_options.append(f'<option value="{_esc(fam)}">{_esc(fam)} ({cnt:,})</option>')

    sector_options = ['<option value="">All ' + f"{total_sectors} Sectors</option>"]
    for sec in ctx["sectors"]:
        cnt = ctx["sector_counts"].get(sec, 0)
        sector_options.append(f'<option value="{_esc(sec)}">{_esc(sec)} ({cnt:,})</option>')

    seniority_options = ['<option value="">All Seniority Tiers</option>']
    for sen in ctx["seniorities"]:
        cnt = ctx["seniority_counts"].get(sen, 0)
        seniority_options.append(f'<option value="{_esc(sen)}">{_esc(sen)} ({cnt:,})</option>')

    mode_options = ['<option value="">All Work Modes</option>']
    for mode in ("Remote", "Hybrid", "Onsite"):
        cnt = ctx["mode_counts"].get(mode, 0)
        mode_options.append(f'<option value="{_esc(mode)}">{_esc(mode)} ({cnt:,})</option>')
    if "Unspecified" in ctx["mode_counts"]:
        cnt = ctx["mode_counts"]["Unspecified"]
        mode_options.append(f'<option value="Unspecified">Unspecified ({cnt:,})</option>')

    embedded_json = _safe_json_for_script(ctx["payload"])
    repo_url = f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Fortune 1000 All-{total_roles:,} Live Role &amp; Salary Explorer — Signal Desk</title>
<meta name="description" content="Zero-CDN Signal Desk interactive explorer across all {total_roles:,} live Fortune 1000 AI job postings ({full_jd_count:,} full JDs, {disclosed_count:,} disclosed salary bands) with instant filtering, pagination, and client-side CSV export." />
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
    max-width: 1240px;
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
    font-size: clamp(1.55rem, 3vw, 2.2rem);
    font-weight: 700;
    line-height: 1.14;
    letter-spacing: -0.02em;
    margin: 0 0 8px;
    color: var(--ink);
  }}

  .subtitle {{
    margin: 0;
    color: var(--ink-muted);
    font-size: 0.94rem;
    max-width: 760px;
  }}

  .nav-links {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }}

  .btn {{
    display: inline-flex;
    align-items: center;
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

  .btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}

  .btn-rust {{
    background: var(--rust);
    border-color: var(--rust-dark);
    color: var(--paper-card);
  }}

  .btn-rust:hover {{
    background: var(--rust-dark);
    border-color: var(--rust-dark);
    color: var(--paper-card);
  }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }}

  @media (max-width: 720px) {{
    .kpi-grid {{ grid-template-columns: 1fr; }}
  }}

  .kpi {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-top: 3px solid var(--ink);
    border-radius: 6px;
    padding: 14px 16px;
    box-shadow: var(--shadow);
  }}

  .kpi.kpi-rust {{
    border-top-color: var(--rust);
  }}

  .kpi-label {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    margin-bottom: 4px;
  }}

  .kpi-val {{
    font-family: var(--font-serif);
    font-size: 1.65rem;
    font-weight: 700;
    line-height: 1.12;
    color: var(--ink);
    margin-bottom: 4px;
    font-variant-numeric: tabular-nums;
  }}

  .kpi-sub {{
    font-size: 11.5px;
    color: var(--ink-faint);
    font-family: var(--font-mono);
  }}

  .panel {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-radius: 6px;
    padding: 18px 20px;
    margin-bottom: 20px;
    box-shadow: var(--shadow);
  }}

  .controls-grid {{
    display: grid;
    grid-template-columns: 1.5fr 1.2fr 1.2fr 1fr;
    gap: 10px;
    margin-bottom: 12px;
  }}

  @media (max-width: 960px) {{
    .controls-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .controls-grid {{ grid-template-columns: 1fr; }}
  }}

  .control-field {{
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}

  .control-field label {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: var(--ink-muted);
    font-weight: 700;
  }}

  .control-field input[type="search"],
  .control-field select {{
    width: 100%;
    padding: 8px 10px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    font-family: var(--font-sans);
    font-size: 0.88rem;
  }}

  .control-field input[type="search"]:focus,
  .control-field select:focus {{
    outline: 2px solid var(--rust);
    outline-offset: 1px;
    border-color: var(--rust);
  }}

  .controls-bar-bottom {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding-top: 12px;
    border-top: 1px solid var(--rule);
  }}

  .controls-left {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
  }}

  .controls-right {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}

  .toggle-chip {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 12px;
    border-radius: 999px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    cursor: pointer;
    user-select: none;
  }}

  .toggle-chip input {{
    accent-color: var(--rust);
    width: 15px;
    height: 15px;
    margin: 0;
    cursor: pointer;
  }}

  .toggle-chip.active {{
    background: var(--rust-soft);
    border-color: var(--rust);
    color: var(--rust-dark);
  }}

  .sort-wrap {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }}

  .sort-wrap label {{
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
    font-weight: 700;
  }}

  .sort-wrap select {{
    padding: 7px 10px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    font-family: var(--font-mono);
    font-size: 12px;
  }}

  .table-toolbar {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    margin-bottom: 12px;
  }}

  .result-summary {{
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--ink-muted);
  }}

  .result-summary strong {{
    color: var(--ink);
  }}

  .pager {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-family: var(--font-mono);
    font-size: 12px;
  }}

  .pager-status {{
    padding: 0 6px;
    color: var(--ink-muted);
    font-variant-numeric: tabular-nums;
  }}

  .table-wrap {{
    overflow-x: auto;
    border: 1px solid var(--rule);
    border-radius: 5px;
    background: var(--paper-card);
  }}

  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.87rem;
  }}

  thead th {{
    text-align: left;
    font-family: var(--font-mono);
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: var(--ink-muted);
    background: var(--paper-inset);
    padding: 10px 10px;
    border-bottom: 1px solid var(--rule-strong);
    white-space: nowrap;
  }}

  thead th.num,
  tbody td.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}

  tbody td {{
    padding: 10px 10px;
    border-bottom: 1px solid var(--rule);
    vertical-align: top;
  }}

  tbody tr:last-child td {{
    border-bottom: none;
  }}

  tbody tr:hover {{
    background: rgba(235, 226, 211, 0.45);
  }}

  .rank-pill {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 11.5px;
    font-weight: 700;
    color: var(--ink);
    background: var(--paper-inset);
    border: 1px solid var(--rule-strong);
    border-radius: 4px;
    padding: 2px 6px;
    white-space: nowrap;
  }}

  .company-name {{
    font-weight: 700;
    color: var(--ink);
    display: block;
  }}

  .meta-sub {{
    font-size: 0.78rem;
    color: var(--ink-muted);
    display: block;
    margin-top: 2px;
  }}

  .role-title {{
    font-weight: 600;
    color: var(--ink);
    display: block;
    line-height: 1.35;
  }}

  .badge-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-top: 5px;
  }}

  .tag {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 10.5px;
    padding: 1px 6px;
    border-radius: 3px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink-muted);
    white-space: nowrap;
  }}

  .tag-rust {{
    border-color: var(--rust);
    background: var(--rust-soft);
    color: var(--rust-dark);
    font-weight: 600;
  }}

  .salary-main {{
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 700;
    color: var(--rust-dark);
    white-space: nowrap;
    display: block;
  }}

  .salary-undisclosed {{
    font-family: var(--font-mono);
    font-size: 11.5px;
    color: var(--ink-faint);
    white-space: nowrap;
  }}

  .apply-link {{
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-family: var(--font-mono);
    font-size: 11.5px;
    font-weight: 700;
    padding: 5px 9px;
    border-radius: 4px;
    border: 1px solid var(--rust);
    background: var(--paper);
    color: var(--rust-dark);
    white-space: nowrap;
    text-decoration: none;
  }}

  .apply-link:hover {{
    background: var(--rust);
    color: var(--paper-card);
    text-decoration: none;
  }}

  .empty-state {{
    padding: 36px 20px;
    text-align: center;
    color: var(--ink-muted);
    font-family: var(--font-mono);
    font-size: 13px;
  }}

  .pager-footer {{
    margin-top: 12px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
  }}

  .boundary-footer {{
    background: var(--paper-card);
    border: 1px solid var(--rule-strong);
    border-left: 4px solid var(--rust);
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
    margin: 0 0 14px;
    padding-left: 20px;
    color: var(--ink-muted);
    font-size: 0.88rem;
  }}

  .boundary-footer li {{
    margin-bottom: 7px;
  }}

  .boundary-footer strong {{
    color: var(--ink);
  }}

  .colophon {{
    margin: 0;
    padding-top: 12px;
    border-top: 1px solid var(--rule);
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-faint);
  }}

  .sr-live {{
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip: rect(0 0 0 0);
    white-space: nowrap;
  }}
</style>
</head>
<body>
<main class="page">
  <header class="masthead">
    <div>
      <div class="eyebrow">Signal Desk · Live Role &amp; Salary Explorer · Snapshot {_esc(snapshot_date)} UTC</div>
      <h1>Fortune 1000 All-{total_roles:,} Live Role &amp; Salary Explorer</h1>
      <p class="subtitle">
        Zero-CDN interactive index of all {total_roles:,} verified live AI postings across {total_companies:,} Fortune 1000
        enterprises ({full_jd_count:,} full JDs parsed; {disclosed_count:,} postings with employer-disclosed base salary bands).
        Filter by taxonomy, sector, seniority, work mode, or disclosed pay and export any slice directly to CSV.
      </p>
    </div>
    <nav class="nav-links" aria-label="Signal Desk navigation">
      <a class="btn" href="index.html">Dashboard</a>
      <a class="btn" href="briefing.html">Executive Briefing</a>
      <a class="btn" href="target-briefs.html">Target Briefs</a>
      <a class="btn" href="sectors.html">Sector Matrix</a>
      <a class="btn" href="company-lookup.html">1,000-Company Lookup</a>
      <a class="btn" href="trends.html">Trends</a>
      <a class="btn" href="open-data.html">Open Data</a>
    </nav>
  </header>

  <section class="kpi-grid" aria-label="Filtered corpus metrics">
    <div class="kpi kpi-rust">
      <div class="kpi-label">Matching Roles</div>
      <div class="kpi-val" id="kpiRoles">{total_roles:,}</div>
      <div class="kpi-sub" id="kpiRolesSub">{full_jd_count:,} full JDs ({full_jd_pct:.1f}%) · 100.0% of corpus</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Matching Companies</div>
      <div class="kpi-val" id="kpiCompanies">{total_companies:,}</div>
      <div class="kpi-sub" id="kpiCompaniesSub">Across {total_sectors} Fortune 1000 sectors</div>
    </div>
    <div class="kpi kpi-rust">
      <div class="kpi-label">Median Disclosed Midpoint</div>
      <div class="kpi-val" id="kpiMedian">{_esc(_fmt_usd(median_midpoint))}</div>
      <div class="kpi-sub" id="kpiMedianSub">{disclosed_count:,} disclosed base ranges ({disclosed_pct:.1f}%)</div>
    </div>
  </section>

  <section class="panel" aria-label="Filter and export controls">
    <div class="controls-grid">
      <div class="control-field">
        <label for="searchInput">Keyword Search (Title / Company / Location)</label>
        <input id="searchInput" type="search" placeholder="e.g. Agent, NVIDIA, Austin, LLM, Staff..." autocomplete="off" />
      </div>
      <div class="control-field">
        <label for="familySelect">Job Family (JF01–JF12)</label>
        <select id="familySelect">
          {"".join(family_options)}
        </select>
      </div>
      <div class="control-field">
        <label for="sectorSelect">Fortune Sector ({total_sectors})</label>
        <select id="sectorSelect">
          {"".join(sector_options)}
        </select>
      </div>
      <div class="control-field">
        <label for="senioritySelect">Seniority</label>
        <select id="senioritySelect">
          {"".join(seniority_options)}
        </select>
      </div>
    </div>

    <div class="controls-bar-bottom">
      <div class="controls-left">
        <div class="sort-wrap">
          <label for="modeSelect">Work Mode</label>
          <select id="modeSelect">
            {"".join(mode_options)}
          </select>
        </div>

        <label class="toggle-chip" id="salaryChip" for="salaryOnlyToggle">
          <input type="checkbox" id="salaryOnlyToggle" />
          <span>Disclosed Salary Only ({disclosed_count:,})</span>
        </label>

        <div class="sort-wrap">
          <label for="sortSelect">Sort</label>
          <select id="sortSelect">
            <option value="midpoint_desc">Disclosed Midpoint Desc</option>
            <option value="rank_asc">Fortune Rank Asc</option>
            <option value="company_az">Company A–Z</option>
          </select>
        </div>
      </div>

      <div class="controls-right">
        <button type="button" class="btn" id="resetBtn">Reset Filters</button>
        <button type="button" class="btn btn-rust" id="exportCsvBtn">Export Filtered CSV</button>
      </div>
    </div>
  </section>

  <section class="panel" aria-label="Live role listings table">
    <div class="table-toolbar">
      <div class="result-summary" id="resultSummary">
        Showing <strong>1–50</strong> of <strong>{total_roles:,}</strong> matching roles (50 per page)
      </div>
      <div class="pager" aria-label="Table pagination">
        <button type="button" class="btn" id="prevTopBtn">Prev</button>
        <span class="pager-status" id="pageTopStatus">Page 1</span>
        <button type="button" class="btn" id="nextTopBtn">Next</button>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Rank</th>
            <th>Company &amp; Sector</th>
            <th>Role Title &amp; Location</th>
            <th>Job Family &amp; Seniority</th>
            <th class="num">Disclosed Base Salary</th>
            <th>Source</th>
            <th>Apply</th>
          </tr>
        </thead>
        <tbody id="rolesTbody"></tbody>
      </table>
    </div>

    <div class="pager-footer">
      <div class="result-summary" id="resultSummaryBottom"></div>
      <div class="pager" aria-label="Table pagination bottom">
        <button type="button" class="btn" id="firstBtn">First</button>
        <button type="button" class="btn" id="prevBottomBtn">Prev</button>
        <span class="pager-status" id="pageBottomStatus">Page 1</span>
        <button type="button" class="btn" id="nextBottomBtn">Next</button>
        <button type="button" class="btn" id="lastBtn">Last</button>
      </div>
    </div>
  </section>

  <footer class="boundary-footer">
    <h2>What This Does Not Show</h2>
    <ul>
      <li><strong>Raw full job-description text inside this page:</strong> To keep <code>docs/roles.html</code> fast and self-contained without external CDNs, multi-kilobyte JD bodies are omitted from the embedded index. Full parsed descriptions for all {full_jd_count:,} JDs remain queryable in <code>data/fortune1000_jobs.sqlite</code>.</li>
      <li><strong>Equity, RSUs, sign-on bonuses &amp; variable incentives:</strong> Disclosed salary ranges reflect employer-posted annual base pay bounds only. Only {disclosed_count:,} of {total_roles:,} postings ({disclosed_pct:.1f}%) publish a base salary range; undisclosed roles are never imputed or estimated.</li>
      <li><strong>Internal transfers, confidential searches &amp; WAF-blocked portals:</strong> Private career portals and boards behind anti-bot walls are not fabricated. Company-level audit receipts for all 1,000 Fortune 1000 enterprises are documented on <a href="company-lookup.html">1,000-Company Lookup</a> and in <a href="open-data.html">Open Data</a>.</li>
      <li><strong>Real-time requisition availability:</strong> This explorer reflects the verified snapshot collected at <code>{_esc(updated_at_utc or snapshot_date)}</code>. A linked ATS posting may close or update between scheduled refreshes; longitudinal deltas are tracked on <a href="trends.html">Trends</a>.</li>
    </ul>
    <p class="colophon">
      Signal Desk · Zero-CDN Static Build · Generated deterministically from <code>data/fortune1000_jobs.sqlite</code> ·
      <a href="open-data.html">SHA-256 Open Data</a> ·
      <a href="{_esc(repo_url)}" target="_blank" rel="noopener noreferrer">{_esc(GITHUB_OWNER)}/{_esc(REPO_NAME)} ↗</a>
    </p>
  </footer>
</main>
<div id="liveRegion" class="sr-live" aria-live="polite"></div>

<script id="rolesData" type="application/json">{embedded_json}</script>
<script>
(function () {{
  "use strict";

  var PAGE_SIZE = 50;
  var dataEl = document.getElementById("rolesData");
  var raw = dataEl ? JSON.parse(dataEl.textContent || "{{}}") : {{}};
  var sectors = raw.sectors || [];
  var families = raw.families || [];
  var seniorities = raw.seniorities || [];
  var modes = raw.modes || [];
  var providers = raw.providers || [];
  var providerLabels = raw.provider_labels || {{}};
  var compactRows = raw.rows || [];

  var ALL_ROLES = compactRows.map(function (r) {{
    var sMin = r[8];
    var sMax = r[9];
    var midpoint = null;
    if (sMin !== null && sMax !== null) {{
      midpoint = Math.round((sMin + sMax) / 2);
    }} else if (sMin !== null) {{
      midpoint = sMin;
    }} else if (sMax !== null) {{
      midpoint = sMax;
    }}
    var company = r[1] || "";
    var sector = sectors[r[2]] || "";
    var title = r[3] || "";
    var loc = r[4] || "";
    var mode = modes[r[5]] || "Unspecified";
    var family = families[r[6]] || "";
    var seniority = seniorities[r[7]] || "";
    var prov = providers[r[11]] || "";
    return {{
      rank: r[0],
      company_name: company,
      sector: sector,
      title: title,
      location: loc,
      work_mode: mode,
      job_family: family,
      seniority: seniority,
      salary_min: sMin,
      salary_max: sMax,
      midpoint: midpoint,
      has_full_jd: r[10] === 1,
      ats_provider: prov,
      url: r[12] || "",
      _search: (title + " " + company + " " + loc + " " + sector).toLowerCase()
    }};
  }});

  var TOTAL_CORPUS = ALL_ROLES.length;
  var filtered = ALL_ROLES.slice();
  var currentPage = 1;

  var searchInput = document.getElementById("searchInput");
  var familySelect = document.getElementById("familySelect");
  var sectorSelect = document.getElementById("sectorSelect");
  var senioritySelect = document.getElementById("senioritySelect");
  var modeSelect = document.getElementById("modeSelect");
  var salaryOnlyToggle = document.getElementById("salaryOnlyToggle");
  var salaryChip = document.getElementById("salaryChip");
  var sortSelect = document.getElementById("sortSelect");
  var resetBtn = document.getElementById("resetBtn");
  var exportCsvBtn = document.getElementById("exportCsvBtn");

  var kpiRoles = document.getElementById("kpiRoles");
  var kpiRolesSub = document.getElementById("kpiRolesSub");
  var kpiCompanies = document.getElementById("kpiCompanies");
  var kpiCompaniesSub = document.getElementById("kpiCompaniesSub");
  var kpiMedian = document.getElementById("kpiMedian");
  var kpiMedianSub = document.getElementById("kpiMedianSub");

  var tbody = document.getElementById("rolesTbody");
  var resultSummary = document.getElementById("resultSummary");
  var resultSummaryBottom = document.getElementById("resultSummaryBottom");
  var pageTopStatus = document.getElementById("pageTopStatus");
  var pageBottomStatus = document.getElementById("pageBottomStatus");
  var prevTopBtn = document.getElementById("prevTopBtn");
  var nextTopBtn = document.getElementById("nextTopBtn");
  var firstBtn = document.getElementById("firstBtn");
  var prevBottomBtn = document.getElementById("prevBottomBtn");
  var nextBottomBtn = document.getElementById("nextBottomBtn");
  var lastBtn = document.getElementById("lastBtn");
  var liveRegion = document.getElementById("liveRegion");

  function escHtml(s) {{
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  function fmtInt(n) {{
    return Number(n).toLocaleString("en-US");
  }}

  function fmtUsd(n) {{
    if (n === null || n === undefined) return "—";
    return "$" + Number(n).toLocaleString("en-US");
  }}

  function fmtCompactUsd(n) {{
    if (n === null || n === undefined) return "";
    if (n >= 1000) {{
      return "$" + Math.round(n / 1000) + "k";
    }}
    return "$" + n;
  }}

  function computeMedian(nums) {{
    if (!nums.length) return null;
    var sorted = nums.slice().sort(function (a, b) {{ return a - b; }});
    var mid = Math.floor(sorted.length / 2);
    if (sorted.length % 2 === 1) return sorted[mid];
    return Math.round((sorted[mid - 1] + sorted[mid]) / 2);
  }}

  function computeQuantile(sorted, q) {{
    if (!sorted.length) return null;
    var pos = (sorted.length - 1) * q;
    var base = Math.floor(pos);
    var rest = pos - base;
    if (sorted[base + 1] !== undefined) {{
      return Math.round(sorted[base] + rest * (sorted[base + 1] - sorted[base]));
    }}
    return sorted[base];
  }}

  function safeHttpUrl(u) {{
    if (!u) return "";
    var trimmed = String(u).trim();
    if (trimmed.indexOf("https://") === 0 || trimmed.indexOf("http://") === 0) {{
      return trimmed;
    }}
    return "";
  }}

  function sortList(list, mode) {{
    list.sort(function (a, b) {{
      if (mode === "midpoint_desc") {{
        var aHas = a.midpoint !== null ? 1 : 0;
        var bHas = b.midpoint !== null ? 1 : 0;
        if (bHas !== aHas) return bHas - aHas;
        if (aHas && b.midpoint !== a.midpoint) return b.midpoint - a.midpoint;
        if (a.rank !== b.rank) return a.rank - b.rank;
        return a.title.localeCompare(b.title);
      }}
      if (mode === "company_az") {{
        var cmp = a.company_name.localeCompare(b.company_name);
        if (cmp !== 0) return cmp;
        if (a.rank !== b.rank) return a.rank - b.rank;
        return a.title.localeCompare(b.title);
      }}
      // rank_asc
      if (a.rank !== b.rank) return a.rank - b.rank;
      var c2 = a.company_name.localeCompare(b.company_name);
      if (c2 !== 0) return c2;
      return a.title.localeCompare(b.title);
    }});
  }}

  function updateKpis(list) {{
    var count = list.length;
    var companies = Object.create(null);
    var sectorMap = Object.create(null);
    var companyCount = 0;
    var sectorCount = 0;
    var fullJd = 0;
    var mids = [];

    for (var i = 0; i < count; i++) {{
      var row = list[i];
      if (!companies[row.company_name]) {{
        companies[row.company_name] = 1;
        companyCount++;
      }}
      if (!sectorMap[row.sector]) {{
        sectorMap[row.sector] = 1;
        sectorCount++;
      }}
      if (row.has_full_jd) fullJd++;
      if (row.midpoint !== null) mids.push(row.midpoint);
    }}

    var sharePct = TOTAL_CORPUS ? ((count / TOTAL_CORPUS) * 100).toFixed(1) : "0.0";
    var jdPct = count ? ((fullJd / count) * 100).toFixed(1) : "0.0";
    kpiRoles.textContent = fmtInt(count);
    kpiRolesSub.textContent = fmtInt(fullJd) + " full JDs (" + jdPct + "%) · " + sharePct + "% of corpus";

    kpiCompanies.textContent = fmtInt(companyCount);
    kpiCompaniesSub.textContent = "Across " + fmtInt(sectorCount) + " Fortune 1000 " + (sectorCount === 1 ? "sector" : "sectors");

    if (mids.length > 0) {{
      var sortedMids = mids.slice().sort(function (a, b) {{ return a - b; }});
      var med = computeMedian(sortedMids);
      var p25 = computeQuantile(sortedMids, 0.25);
      var p75 = computeQuantile(sortedMids, 0.75);
      kpiMedian.textContent = fmtUsd(med);
      kpiMedianSub.textContent = fmtInt(mids.length) + " disclosed · IQR " + fmtCompactUsd(p25) + "–" + fmtCompactUsd(p75);
    }} else {{
      kpiMedian.textContent = "—";
      kpiMedianSub.textContent = "0 disclosed base ranges in current slice";
    }}
  }}

  function renderTable() {{
    var total = filtered.length;
    var totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    if (currentPage > totalPages) currentPage = totalPages;
    if (currentPage < 1) currentPage = 1;

    var startIdx = (currentPage - 1) * PAGE_SIZE;
    var endIdx = Math.min(total, startIdx + PAGE_SIZE);
    var slice = filtered.slice(startIdx, endIdx);

    var summaryHtml;
    if (total === 0) {{
      summaryHtml = "Showing <strong>0</strong> matching roles";
    }} else {{
      summaryHtml =
        "Showing <strong>" + fmtInt(startIdx + 1) + "–" + fmtInt(endIdx) + "</strong> of <strong>" +
        fmtInt(total) + "</strong> matching roles (" + PAGE_SIZE + " per page)";
    }}
    resultSummary.innerHTML = summaryHtml;
    resultSummaryBottom.innerHTML = summaryHtml;

    var pageLabel = "Page " + fmtInt(currentPage) + " / " + fmtInt(totalPages);
    pageTopStatus.textContent = pageLabel;
    pageBottomStatus.textContent = pageLabel;

    var atFirst = currentPage <= 1;
    var atLast = currentPage >= totalPages;
    prevTopBtn.disabled = atFirst;
    prevBottomBtn.disabled = atFirst;
    firstBtn.disabled = atFirst;
    nextTopBtn.disabled = atLast;
    nextBottomBtn.disabled = atLast;
    lastBtn.disabled = atLast;

    if (!slice.length) {{
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state">No live roles match the active filters. Try clearing a filter or broadening your keyword search.</td></tr>';
      return;
    }}

    var htmlParts = [];
    for (var i = 0; i < slice.length; i++) {{
      var r = slice[i];
      var salaryHtml;
      if (r.midpoint !== null) {{
        var bandStr;
        if (r.salary_min !== null && r.salary_max !== null && r.salary_min !== r.salary_max) {{
          bandStr = fmtCompactUsd(r.salary_min) + "–" + fmtCompactUsd(r.salary_max);
        }} else {{
          bandStr = fmtUsd(r.midpoint);
        }}
        salaryHtml =
          '<span class="salary-main">' + escHtml(bandStr) + "</span>" +
          '<span class="meta-sub">Mid ' + escHtml(fmtUsd(r.midpoint)) + "</span>";
      }} else {{
        salaryHtml = '<span class="salary-undisclosed">Undisclosed</span>';
      }}

      var jdBadge = r.has_full_jd
        ? '<span class="tag tag-rust">Full JD</span>'
        : '<span class="tag">Title Only</span>';

      var modeBadge = r.work_mode && r.work_mode !== "Unspecified"
        ? '<span class="tag">' + escHtml(r.work_mode) + "</span>"
        : "";

      var provLabel = providerLabels[r.ats_provider] || r.ats_provider || "ATS";
      var href = safeHttpUrl(r.url);
      var applyHtml = href
        ? '<a class="apply-link" href="' + escHtml(href) + '" target="_blank" rel="noopener noreferrer">Apply ↗</a>'
        : '<span class="salary-undisclosed">N/A</span>';

      htmlParts.push(
        "<tr>" +
          '<td><span class="rank-pill">#' + escHtml(r.rank) + "</span></td>" +
          '<td><span class="company-name">' + escHtml(r.company_name) + '</span><span class="meta-sub">' + escHtml(r.sector) + "</span></td>" +
          '<td><span class="role-title">' + escHtml(r.title) + "</span>" +
            (r.location ? '<span class="meta-sub">' + escHtml(r.location) + "</span>" : "") +
            '<div class="badge-row">' + jdBadge + modeBadge + "</div></td>" +
          '<td><span>' + escHtml(r.job_family) + '</span><span class="meta-sub">' + escHtml(r.seniority) + "</span></td>" +
          '<td class="num">' + salaryHtml + "</td>" +
          '<td><span class="tag">' + escHtml(provLabel) + "</span></td>" +
          "<td>" + applyHtml + "</td>" +
        "</tr>"
      );
    }}
    tbody.innerHTML = htmlParts.join("");
  }}

  function applyFilters(resetPage) {{
    var q = (searchInput.value || "").trim().toLowerCase();
    var terms = q ? q.split(/\\s+/).filter(Boolean) : [];
    var fam = familySelect.value || "";
    var sec = sectorSelect.value || "";
    var sen = senioritySelect.value || "";
    var mode = modeSelect.value || "";
    var salaryOnly = !!salaryOnlyToggle.checked;
    var sortMode = sortSelect.value || "midpoint_desc";

    if (salaryChip) {{
      salaryChip.classList.toggle("active", salaryOnly);
    }}

    var out = [];
    for (var i = 0; i < ALL_ROLES.length; i++) {{
      var r = ALL_ROLES[i];
      if (fam && r.job_family !== fam) continue;
      if (sec && r.sector !== sec) continue;
      if (sen && r.seniority !== sen) continue;
      if (mode && r.work_mode !== mode) continue;
      if (salaryOnly && r.midpoint === null) continue;
      if (terms.length) {{
        var ok = true;
        for (var t = 0; t < terms.length; t++) {{
          if (r._search.indexOf(terms[t]) === -1) {{
            ok = false;
            break;
          }}
        }}
        if (!ok) continue;
      }}
      out.push(r);
    }}

    sortList(out, sortMode);
    filtered = out;
    if (resetPage) currentPage = 1;
    updateKpis(filtered);
    renderTable();
  }}

  function csvCell(val) {{
    var s = val === null || val === undefined ? "" : String(val);
    if (s.indexOf('"') !== -1 || s.indexOf(",") !== -1 || s.indexOf("\\n") !== -1 || s.indexOf("\\r") !== -1) {{
      return '"' + s.replace(/"/g, '""') + '"';
    }}
    return s;
  }}

  function exportFilteredCsv() {{
    var header = [
      "rank",
      "company_name",
      "sector",
      "title",
      "location",
      "work_mode",
      "job_family",
      "seniority",
      "salary_min",
      "salary_max",
      "salary_midpoint",
      "has_full_jd",
      "ats_provider",
      "url"
    ];
    var lines = [header.join(",")];
    for (var i = 0; i < filtered.length; i++) {{
      var r = filtered[i];
      lines.push(
        [
          r.rank,
          r.company_name,
          r.sector,
          r.title,
          r.location,
          r.work_mode,
          r.job_family,
          r.seniority,
          r.salary_min === null ? "" : r.salary_min,
          r.salary_max === null ? "" : r.salary_max,
          r.midpoint === null ? "" : r.midpoint,
          r.has_full_jd ? 1 : 0,
          r.ats_provider,
          r.url
        ].map(csvCell).join(",")
      );
    }}
    var csvText = lines.join("\\n") + "\\n";
    var blob = new Blob([csvText], {{ type: "text/csv;charset=utf-8;" }});
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "fortune1000_filtered_roles.csv";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.setTimeout(function () {{
      URL.revokeObjectURL(url);
    }}, 1500);
    if (liveRegion) {{
      liveRegion.textContent = "Exported " + filtered.length + " filtered roles to CSV.";
    }}
  }}

  function goToPage(p) {{
    currentPage = p;
    renderTable();
    window.scrollTo({{ top: 0, behavior: "smooth" }});
  }}

  searchInput.addEventListener("input", function () {{ applyFilters(true); }});
  familySelect.addEventListener("change", function () {{ applyFilters(true); }});
  sectorSelect.addEventListener("change", function () {{ applyFilters(true); }});
  senioritySelect.addEventListener("change", function () {{ applyFilters(true); }});
  modeSelect.addEventListener("change", function () {{ applyFilters(true); }});
  salaryOnlyToggle.addEventListener("change", function () {{ applyFilters(true); }});
  sortSelect.addEventListener("change", function () {{ applyFilters(true); }});

  resetBtn.addEventListener("click", function () {{
    searchInput.value = "";
    familySelect.value = "";
    sectorSelect.value = "";
    senioritySelect.value = "";
    modeSelect.value = "";
    salaryOnlyToggle.checked = false;
    sortSelect.value = "midpoint_desc";
    applyFilters(true);
  }});

  exportCsvBtn.addEventListener("click", exportFilteredCsv);

  prevTopBtn.addEventListener("click", function () {{ goToPage(currentPage - 1); }});
  nextTopBtn.addEventListener("click", function () {{ goToPage(currentPage + 1); }});
  firstBtn.addEventListener("click", function () {{ goToPage(1); }});
  prevBottomBtn.addEventListener("click", function () {{ goToPage(currentPage - 1); }});
  nextBottomBtn.addEventListener("click", function () {{ goToPage(currentPage + 1); }});
  lastBtn.addEventListener("click", function () {{
    var totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    goToPage(totalPages);
  }});

  applyFilters(true);
}})();
</script>
</body>
</html>
"""


def build_roles_page(
    db_path: Path = DEFAULT_DB,
    state_path: Path = DEFAULT_STATE,
    out_path: Path = DEFAULT_OUT,
) -> Path:
    ctx = load_roles_context(db_path=db_path, state_path=state_path)
    html_doc = render_html(ctx)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc, encoding="utf-8", newline="\n")
    print(
        f"[OK] Built {out_path} ({len(html_doc.encode('utf-8')):,} bytes, "
        f"{ctx['total_roles']:,} roles, {ctx['full_jd_count']:,} full JDs, "
        f"{ctx['disclosed_count']:,} disclosed salaries)"
    )
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the zero-CDN Signal Desk All-1,203 Live Role & Salary Explorer."
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    build_roles_page(
        db_path=args.db,
        state_path=args.state,
        out_path=args.out,
    )


if __name__ == "__main__":
    main()
