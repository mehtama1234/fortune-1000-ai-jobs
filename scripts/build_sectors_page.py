"""Build the zero-CDN Signal Desk 21-Sector AI Opportunity & Compensation Matrix (docs/sectors.html).

Reads data/sector_scorecard.json and data/fortune1000_jobs.sqlite (plus STATE.json)
and generates a self-contained Ink-and-Paper HTML page with interactive Signal Tier
filtering (All 21 / High Signal / Emerging), live search, multi-metric sorting
(AI Postings / Disclosed Median Base / Hiring Rate), pure-CSS rust horizontal bars,
per-sector hiring enterprise breakdowns, stack/legacy/compliance pills, matched lead
proof repositories, and an explicit "What This Does Not Show" boundary.
"""
from __future__ import annotations

import argparse
import html
import json
import sqlite3
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCORECARD = REPO_ROOT / "data" / "sector_scorecard.json"
DEFAULT_DB = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
DEFAULT_STATE = REPO_ROOT / "STATE.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "sectors.html"

GITHUB_OWNER = "mehtama1234"
REPO_NAME = "fortune-1000-ai-jobs"

FULL_JD_MIN_LEN = 120


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_usd(amount: int | None) -> str:
    if amount is None:
        return "Not disclosed"
    return f"${amount:,}"


def _fmt_usd_k(amount: int | None) -> str:
    if amount is None:
        return "—"
    return f"${round(amount / 1000)}k"


def load_sector_matrix_data(
    scorecard_path: Path,
    db_path: Path,
    state_path: Path,
) -> dict[str, Any]:
    scorecard = json.loads(scorecard_path.read_text(encoding="utf-8"))
    snapshot_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if state_path.exists():
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
            ts = st.get("last_updated_utc") or st.get("updated_at_utc") or ""
            if ts:
                snapshot_date = str(ts)[:10]
        except Exception:
            pass
    elif scorecard.get("generated_at_utc"):
        snapshot_date = str(scorecard["generated_at_utc"])[:10]

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    total_audited = int(cur.execute("SELECT COUNT(*) FROM company_receipts").fetchone()[0])
    total_hiring = int(
        cur.execute("SELECT COUNT(DISTINCT company_slug) FROM job_postings").fetchone()[0]
    )
    total_postings = int(cur.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0])
    total_full_jds = int(
        cur.execute(
            "SELECT COUNT(*) FROM job_postings WHERE length(COALESCE(description_text, '')) >= ?",
            (FULL_JD_MIN_LEN,),
        ).fetchone()[0]
    )

    all_sal_rows = cur.execute(
        "SELECT salary_min, salary_max FROM job_postings "
        "WHERE salary_min IS NOT NULL OR salary_max IS NOT NULL"
    ).fetchall()
    all_midpoints: list[int] = []
    for r in all_sal_rows:
        lo, hi = r["salary_min"], r["salary_max"]
        if lo is not None and hi is not None:
            all_midpoints.append((int(lo) + int(hi)) // 2)
        elif lo is not None:
            all_midpoints.append(int(lo))
        elif hi is not None:
            all_midpoints.append(int(hi))
    overall_median_base = (
        int(round(statistics.median(all_midpoints))) if all_midpoints else None
    )

    sectors_out: list[dict[str, Any]] = []
    max_postings = 1
    max_median_base = 1

    for entry in scorecard.get("sectors", []):
        sec = str(entry["sector"])
        audited = int(
            cur.execute(
                "SELECT COUNT(*) FROM company_receipts WHERE sector = ?", (sec,)
            ).fetchone()[0]
        )
        if audited == 0:
            audited = int(entry.get("total_f1000_companies") or 0)

        hiring = int(
            cur.execute(
                "SELECT COUNT(DISTINCT company_slug) FROM job_postings WHERE sector = ?",
                (sec,),
            ).fetchone()[0]
        )
        posts = int(
            cur.execute(
                "SELECT COUNT(*) FROM job_postings WHERE sector = ?", (sec,)
            ).fetchone()[0]
        )
        full_jds = int(
            cur.execute(
                "SELECT COUNT(*) FROM job_postings "
                "WHERE sector = ? AND length(COALESCE(description_text, '')) >= ?",
                (sec, FULL_JD_MIN_LEN),
            ).fetchone()[0]
        )

        sal_rows = cur.execute(
            "SELECT salary_min, salary_max FROM job_postings "
            "WHERE sector = ? AND (salary_min IS NOT NULL OR salary_max IS NOT NULL)",
            (sec,),
        ).fetchall()
        mids: list[int] = []
        for r in sal_rows:
            lo, hi = r["salary_min"], r["salary_max"]
            if lo is not None and hi is not None:
                mids.append((int(lo) + int(hi)) // 2)
            elif lo is not None:
                mids.append(int(lo))
            elif hi is not None:
                mids.append(int(hi))
        median_base = int(round(statistics.median(mids))) if mids else None

        top_co_rows = cur.execute(
            """
            SELECT company_name, MIN(rank) AS f1000_rank, COUNT(*) AS postings
            FROM job_postings
            WHERE sector = ?
            GROUP BY company_slug, company_name
            ORDER BY postings DESC, f1000_rank ASC
            LIMIT 5
            """,
            (sec,),
        ).fetchall()
        top_companies = [
            {
                "name": str(r["company_name"]),
                "rank": int(r["f1000_rank"]),
                "postings": int(r["postings"]),
            }
            for r in top_co_rows
        ]

        hiring_rate_pct = round((hiring / audited) * 100.0, 1) if audited else 0.0
        jd_coverage_pct = round((full_jds / posts) * 100.0, 1) if posts else 0.0

        if posts > max_postings:
            max_postings = posts
        if median_base is not None and median_base > max_median_base:
            max_median_base = median_base

        sectors_out.append(
            {
                "sector": sec,
                "tier": str(entry.get("opportunity_tier") or "Emerging"),
                "audited_companies": audited,
                "hiring_companies": hiring,
                "hiring_rate_pct": hiring_rate_pct,
                "ai_postings": posts,
                "full_jds": full_jds,
                "jd_coverage_pct": jd_coverage_pct,
                "salary_count": len(mids),
                "median_base": median_base,
                "top_job_family": str(entry.get("top_job_family") or "—"),
                "top_companies": top_companies,
                "top_cloud_stacks": list(entry.get("top_cloud_stacks") or []),
                "top_legacy_systems": list(entry.get("top_legacy_systems") or []),
                "top_compliance": list(entry.get("top_compliance") or []),
                "recommended_proof": str(entry.get("recommended_flagship_proof") or ""),
            }
        )

    conn.close()

    # Default sort: AI postings descending, then hiring companies descending, then name
    sectors_out.sort(
        key=lambda x: (-x["ai_postings"], -x["hiring_companies"], x["sector"])
    )

    high_signal_count = sum(1 for s in sectors_out if s["tier"] == "High Signal")
    emerging_count = sum(1 for s in sectors_out if s["tier"] == "Emerging")
    sectors_with_salary = sum(1 for s in sectors_out if s["salary_count"] > 0)

    return {
        "snapshot_date": snapshot_date,
        "total_sectors": len(sectors_out),
        "high_signal_count": high_signal_count,
        "emerging_count": emerging_count,
        "total_audited": total_audited,
        "total_hiring": total_hiring,
        "total_postings": total_postings,
        "total_full_jds": total_full_jds,
        "total_salary_bands": len(all_midpoints),
        "overall_median_base": overall_median_base,
        "sectors_with_salary": sectors_with_salary,
        "max_postings": max_postings,
        "max_median_base": max_median_base,
        "sectors": sectors_out,
    }


def _render_chips(items: list[str], empty_label: str) -> str:
    if not items:
        return f'<span class="chip chip-muted">{_esc(empty_label)}</span>'
    return "".join(f'<span class="chip">{_esc(item)}</span>' for item in items)


def _render_sector_card(
    idx: int,
    sec: dict[str, Any],
    max_postings: int,
    max_median_base: int,
) -> str:
    post_pct = round((sec["ai_postings"] / max(max_postings, 1)) * 100.0, 1)
    hire_pct = min(100.0, max(0.0, sec["hiring_rate_pct"]))
    sal_pct = (
        round((sec["median_base"] / max(max_median_base, 1)) * 100.0, 1)
        if sec["median_base"] is not None
        else 0.0
    )

    tier_cls = "tier-high" if sec["tier"] == "High Signal" else "tier-emerging"
    sal_val_text = _fmt_usd(sec["median_base"])
    sal_cls = "metric-rust" if sec["median_base"] is not None else "metric-muted"
    sal_sub = (
        f"{sec['salary_count']} disclosed band{'s' if sec['salary_count'] != 1 else ''}"
        if sec["salary_count"] > 0
        else "0 disclosed bands"
    )

    if sec["top_companies"]:
        co_items = "".join(
            f'<li class="co-pill">'
            f'<span class="co-name">{_esc(c["name"])}</span>'
            f'<span class="co-meta">#{c["rank"]} · {c["postings"]}</span>'
            f"</li>"
            for c in sec["top_companies"]
        )
        companies_html = f'<ul class="co-list">{co_items}</ul>'
    else:
        companies_html = '<span class="chip chip-muted">No live postings captured</span>'

    proof_repo = sec["recommended_proof"]
    if proof_repo:
        proof_html = (
            f'<a class="repo-pill" href="https://github.com/{GITHUB_OWNER}/{_esc(proof_repo)}" '
            f'target="_blank" rel="noopener noreferrer">{_esc(proof_repo)} ↗</a>'
        )
    else:
        proof_html = '<span class="chip chip-muted">—</span>'

    search_blob = " ".join(
        [
            sec["sector"],
            sec["tier"],
            sec["top_job_family"],
            proof_repo,
            " ".join(c["name"] for c in sec["top_companies"]),
            " ".join(sec["top_cloud_stacks"]),
            " ".join(sec["top_legacy_systems"]),
            " ".join(sec["top_compliance"]),
        ]
    ).lower()

    median_sort = sec["median_base"] if sec["median_base"] is not None else -1

    return f"""
<article
  class="sector-card"
  data-tier="{_esc(sec['tier'])}"
  data-sector="{_esc(sec['sector'])}"
  data-postings="{sec['ai_postings']}"
  data-median="{median_sort}"
  data-hiring-rate="{sec['hiring_rate_pct']:.2f}"
  data-search="{_esc(search_blob)}"
>
  <header class="card-head">
    <div class="card-title-wrap">
      <div class="card-eyebrow">
        <span class="tier-badge {tier_cls}">{_esc(sec['tier'])}</span>
        <span class="sep">·</span>
        <span class="fam-text">Lead Track: {_esc(sec['top_job_family'])}</span>
      </div>
      <h2><span class="rank-num">{idx:02d}.</span> {_esc(sec['sector'])}</h2>
    </div>
    <div class="card-proof">
      <span class="meta-label">Lead Proof Repo</span>
      {proof_html}
    </div>
  </header>

  <div class="stats-row">
    <div class="stat-box">
      <span class="stat-lbl">Audited F1000</span>
      <span class="stat-val">{sec['audited_companies']}</span>
      <span class="stat-sub">100% receipts</span>
    </div>
    <div class="stat-box">
      <span class="stat-lbl">Hiring Enterprises</span>
      <span class="stat-val">{sec['hiring_companies']}</span>
      <span class="stat-sub">{sec['hiring_rate_pct']:.1f}% hiring rate</span>
    </div>
    <div class="stat-box stat-rust">
      <span class="stat-lbl">AI Postings</span>
      <span class="stat-val">{sec['ai_postings']:,}</span>
      <span class="stat-sub">{sec['ai_postings'] / max(sec['audited_companies'], 1):.2f} / company</span>
    </div>
    <div class="stat-box">
      <span class="stat-lbl">Full JDs Parsed</span>
      <span class="stat-val">{sec['full_jds']:,}</span>
      <span class="stat-sub">{sec['jd_coverage_pct']:.1f}% coverage</span>
    </div>
    <div class="stat-box">
      <span class="stat-lbl">Median Base (USD)</span>
      <span class="stat-val {sal_cls}">{_esc(sal_val_text)}</span>
      <span class="stat-sub">{_esc(sal_sub)}</span>
    </div>
  </div>

  <div class="bars-grid" aria-label="Sector signal bars">
    <div class="bar-item">
      <div class="bar-head">
        <span>AI Posting Volume (vs. #{1} Sector)</span>
        <span class="bar-num">{sec['ai_postings']:,} roles</span>
      </div>
      <div class="bar-track">
        <div class="bar-fill bar-rust" style="width: {post_pct:.1f}%;"></div>
      </div>
    </div>
    <div class="bar-item">
      <div class="bar-head">
        <span>Enterprise Hiring Rate ({sec['hiring_companies']}/{sec['audited_companies']})</span>
        <span class="bar-num">{sec['hiring_rate_pct']:.1f}%</span>
      </div>
      <div class="bar-track">
        <div class="bar-fill bar-ink" style="width: {hire_pct:.1f}%;"></div>
      </div>
    </div>
    <div class="bar-item">
      <div class="bar-head">
        <span>Disclosed Base Midpoint</span>
        <span class="bar-num">{_esc(_fmt_usd_k(sec['median_base']))}</span>
      </div>
      <div class="bar-track">
        <div class="bar-fill bar-rust-soft" style="width: {sal_pct:.1f}%;"></div>
      </div>
    </div>
  </div>

  <div class="enterprises-block">
    <span class="meta-label">Top Hiring Enterprises</span>
    {companies_html}
  </div>

  <div class="taxonomy-grid">
    <div class="tax-col">
      <span class="meta-label">Top Cloud &amp; AI Stacks</span>
      <div class="chip-row">{_render_chips(sec['top_cloud_stacks'], 'No stack signal cited')}</div>
    </div>
    <div class="tax-col">
      <span class="meta-label">Top Legacy &amp; ERP Systems</span>
      <div class="chip-row">{_render_chips(sec['top_legacy_systems'], 'No legacy ERP cited')}</div>
    </div>
    <div class="tax-col">
      <span class="meta-label">Top Compliance Mandates</span>
      <div class="chip-row">{_render_chips(sec['top_compliance'], 'No mandate cited in JDs')}</div>
    </div>
  </div>
</article>
""".strip()


def render_html(data: dict[str, Any]) -> str:
    cards_html = "\n\n".join(
        _render_sector_card(
            i + 1,
            sec,
            data["max_postings"],
            data["max_median_base"],
        )
        for i, sec in enumerate(data["sectors"])
    )
    repo_url = f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}"
    scorecard_url = f"{repo_url}/blob/main/data/sector_scorecard.json"
    overall_hiring_rate = (
        round((data["total_hiring"] / max(data["total_audited"], 1)) * 100.0, 1)
    )
    jd_pct = round((data["total_full_jds"] / max(data["total_postings"], 1)) * 100.0, 1)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Fortune 1000 21-Sector AI Opportunity &amp; Compensation Matrix — Signal Desk</title>
<meta name="description" content="Zero-CDN Signal Desk interactive 21-sector Fortune 1000 AI hiring, stack, compliance, and disclosed compensation matrix backed by live SQLite receipts." />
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
    font-size: 0.88em;
    background: var(--paper-inset);
    padding: 1px 5px;
    border-radius: 3px;
    color: var(--ink);
  }}

  .page {{
    max-width: 1160px;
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
    max-width: 720px;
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

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 20px;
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
    font-size: 1.5rem;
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
    flex: 1 1 300px;
    font-family: var(--font-sans);
    font-size: 0.92rem;
    padding: 8px 12px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
  }}

  .search-input:focus, .sort-select:focus {{
    outline: 2px solid var(--rust);
    outline-offset: 1px;
  }}

  .sort-wrap {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--ink-muted);
  }}

  .sort-select {{
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    padding: 7px 10px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    cursor: pointer;
  }}

  .filter-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
  }}

  .filter-pill {{
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    padding: 6px 12px;
    border-radius: 999px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    cursor: pointer;
    transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
  }}

  .filter-pill:hover {{
    border-color: var(--rust);
    background: var(--paper-inset);
  }}

  .filter-pill.active {{
    background: var(--rust);
    border-color: var(--rust);
    color: #faf6ee;
  }}

  .result-count {{
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--ink-muted);
    margin-left: auto;
  }}

  .sectors-grid {{
    display: flex;
    flex-direction: column;
    gap: 14px;
  }}

  .sector-card {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-left: 4px solid var(--rust);
    border-radius: 6px;
    padding: 16px 18px;
    box-shadow: var(--shadow);
  }}

  .sector-card[data-tier="Emerging"] {{
    border-left-color: var(--ink-muted);
  }}

  .sector-card.hidden {{
    display: none;
  }}

  .card-head {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--rule);
  }}

  .card-eyebrow {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
    margin-bottom: 6px;
  }}

  .tier-badge {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    padding: 2px 8px;
    border-radius: 3px;
  }}

  .tier-high {{
    background: var(--rust-soft);
    color: var(--rust-dark);
    border: 1px solid rgba(154, 74, 34, 0.35);
  }}

  .tier-emerging {{
    background: var(--paper-inset);
    color: var(--ink-muted);
    border: 1px solid var(--rule-strong);
  }}

  .sep {{
    color: var(--rule-strong);
  }}

  .card-head h2 {{
    font-family: var(--font-serif);
    font-size: 1.32rem;
    font-weight: 700;
    margin: 0;
    color: var(--ink);
  }}

  .rank-num {{
    font-family: var(--font-mono);
    font-size: 0.92rem;
    color: var(--ink-faint);
    margin-right: 4px;
  }}

  .card-proof {{
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    gap: 4px;
  }}

  @media (max-width: 640px) {{
    .card-proof {{ align-items: flex-start; }}
  }}

  .meta-label {{
    display: block;
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-faint);
    margin-bottom: 5px;
  }}

  .repo-pill {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 11.5px;
    font-weight: 600;
    padding: 4px 9px;
    border-radius: 4px;
    border: 1px solid rgba(154, 74, 34, 0.38);
    background: var(--rust-soft);
    color: var(--rust-dark);
    text-decoration: none;
  }}

  .repo-pill:hover {{
    background: var(--rust);
    color: #faf6ee;
    text-decoration: none;
  }}

  .stats-row {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 8px;
    padding: 12px 0;
    border-bottom: 1px solid var(--rule);
  }}

  @media (max-width: 820px) {{
    .stats-row {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  }}
  @media (max-width: 520px) {{
    .stats-row {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}

  .stat-box {{
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 5px;
    padding: 8px 10px;
    display: flex;
    flex-direction: column;
    gap: 2px;
  }}

  .stat-box.stat-rust {{
    border-color: rgba(154, 74, 34, 0.42);
    background: rgba(154, 74, 34, 0.06);
  }}

  .stat-lbl {{
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
  }}

  .stat-val {{
    font-family: var(--font-serif);
    font-size: 1.2rem;
    font-weight: 700;
    color: var(--ink);
    font-variant-numeric: tabular-nums;
  }}

  .stat-val.metric-rust {{
    color: var(--rust-dark);
  }}

  .stat-val.metric-muted {{
    font-family: var(--font-mono);
    font-size: 0.92rem;
    font-weight: 600;
    color: var(--ink-faint);
  }}

  .stat-sub {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    color: var(--ink-faint);
  }}

  .bars-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    padding: 12px 0;
    border-bottom: 1px solid var(--rule);
  }}

  @media (max-width: 780px) {{
    .bars-grid {{ grid-template-columns: 1fr; gap: 10px; }}
  }}

  .bar-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 8px;
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
    margin-bottom: 5px;
  }}

  .bar-num {{
    font-weight: 700;
    color: var(--ink);
    font-variant-numeric: tabular-nums;
  }}

  .bar-track {{
    width: 100%;
    height: 8px;
    background: var(--paper-inset);
    border-radius: 999px;
    overflow: hidden;
    border: 1px solid var(--rule);
  }}

  .bar-fill {{
    height: 100%;
    border-radius: 999px;
    min-width: 2px;
  }}

  .bar-rust {{
    background: var(--rust);
  }}

  .bar-ink {{
    background: var(--ink);
  }}

  .bar-rust-soft {{
    background: var(--rust-mid);
  }}

  .enterprises-block {{
    padding: 12px 0;
    border-bottom: 1px solid var(--rule);
  }}

  .co-list {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
  }}

  .co-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    padding: 4px 9px;
    border-radius: 4px;
    border: 1px solid var(--rule);
    background: var(--paper);
    color: var(--ink);
  }}

  .co-name {{
    font-weight: 600;
  }}

  .co-meta {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--rust-dark);
  }}

  .taxonomy-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    padding-top: 12px;
  }}

  @media (max-width: 780px) {{
    .taxonomy-grid {{ grid-template-columns: 1fr; }}
  }}

  .chip-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}

  .chip {{
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 3px 8px;
    border-radius: 4px;
    border: 1px solid var(--rule);
    background: var(--paper);
    color: var(--ink);
  }}

  .chip-muted {{
    color: var(--ink-faint);
    border-style: dashed;
  }}

  .empty-state {{
    display: none;
    background: var(--paper-card);
    border: 1px dashed var(--rule-strong);
    border-radius: 6px;
    padding: 28px 20px;
    text-align: center;
    color: var(--ink-muted);
    font-family: var(--font-mono);
    font-size: 13px;
  }}

  .boundary-footer {{
    margin-top: 32px;
    background: var(--paper-card);
    border: 1px solid var(--rule-strong);
    border-top: 3px solid var(--ink);
    border-radius: 6px;
    padding: 18px 20px;
    box-shadow: var(--shadow);
  }}

  .boundary-footer h2 {{
    font-family: var(--font-serif);
    font-size: 1.12rem;
    margin: 0 0 10px;
    color: var(--ink);
  }}

  .boundary-footer ul {{
    margin: 0 0 12px;
    padding-left: 20px;
    font-size: 0.88rem;
    color: var(--ink-muted);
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
      <div class="eyebrow">Signal Desk · Fortune 1000 21-Sector Audit · {_esc(data['snapshot_date'])}</div>
      <h1>Fortune 1000 21-Sector AI Opportunity &amp; Compensation Matrix</h1>
      <p class="subtitle">
        Receipt-backed breakdown of all {data['total_sectors']} Fortune 1000 sectors across
        {data['total_audited']:,} audited enterprises, {data['total_postings']:,} live AI postings,
        {data['total_full_jds']:,} full job descriptions, and {data['total_salary_bands']:,} disclosed
        USD base-salary bands. Zero external CDNs.
      </p>
    </div>
    <nav class="nav-links" aria-label="Desk navigation">
      <a class="btn" href="index.html">← Live Dashboard</a>
      <a class="btn" href="briefing.html">Executive Briefing</a>
      <a class="btn" href="target-briefs.html">Target Briefs</a>
      <a class="btn" href="{_esc(scorecard_url)}" target="_blank" rel="noopener noreferrer">sector_scorecard.json ↗</a>
    </nav>
  </header>

  <section class="kpi-grid" aria-label="Corpus summary">
    <div class="kpi kpi-rust">
      <div class="kpi-label">F1000 Sectors</div>
      <div class="kpi-val">{data['total_sectors']}</div>
      <div class="kpi-sub">{data['high_signal_count']} High Signal · {data['emerging_count']} Emerging</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Hiring Enterprises</div>
      <div class="kpi-val">{data['total_hiring']:,}</div>
      <div class="kpi-sub">{overall_hiring_rate:.1f}% of {data['total_audited']:,} audited</div>
    </div>
    <div class="kpi kpi-rust">
      <div class="kpi-label">Live AI Postings</div>
      <div class="kpi-val">{data['total_postings']:,}</div>
      <div class="kpi-sub">Deduplicated public requisitions</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Full JDs Parsed</div>
      <div class="kpi-val">{data['total_full_jds']:,}</div>
      <div class="kpi-sub">{jd_pct:.1f}% with full description text</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Disclosed Base Bands</div>
      <div class="kpi-val">{data['total_salary_bands']:,}</div>
      <div class="kpi-sub">Overall median {_esc(_fmt_usd(data['overall_median_base']))} ({data['sectors_with_salary']}/21 sectors)</div>
    </div>
  </section>

  <section class="toolbar" aria-label="Filter, search, and sort sectors">
    <div class="toolbar-row">
      <input
        id="search-input"
        class="search-input"
        type="search"
        placeholder="Search sector, enterprise (e.g. Nvidia, McKesson), stack (PyTorch, SAP), compliance (FedRAMP), or proof repo..."
        aria-label="Search 21 Fortune 1000 sectors"
      />
      <label class="sort-wrap" for="sort-select">
        <span>Sort by</span>
        <select id="sort-select" class="sort-select" aria-label="Sort sectors">
          <option value="postings" selected>AI Postings (High → Low)</option>
          <option value="median">Disclosed Median Base (High → Low)</option>
          <option value="hiring_rate">Hiring Rate % (High → Low)</option>
        </select>
      </label>
    </div>
    <div class="toolbar-row">
      <div class="filter-bar" role="group" aria-label="Filter by Signal Tier">
        <button type="button" class="filter-pill active" data-tier="ALL">All {data['total_sectors']}</button>
        <button type="button" class="filter-pill" data-tier="High Signal">High Signal ({data['high_signal_count']})</button>
        <button type="button" class="filter-pill" data-tier="Emerging">Emerging ({data['emerging_count']})</button>
      </div>
      <span id="result-count" class="result-count">Showing {data['total_sectors']} of {data['total_sectors']} sectors</span>
    </div>
  </section>

  <section id="sectors-grid" class="sectors-grid">
    {cards_html}
  </section>

  <div id="empty-state" class="empty-state">
    No Fortune 1000 sectors match the active Signal Tier filter and search query.
  </div>

  <footer class="boundary-footer">
    <h2>What This Does Not Show</h2>
    <ul>
      <li><strong>Total compensation equity &amp; bonus:</strong> Disclosed median base figures reflect base-salary midpoints stated in public job descriptions only ({data['total_salary_bands']:,} of {data['total_postings']:,} postings across {data['sectors_with_salary']} of {data['total_sectors']} sectors). Sectors with small sample sizes (e.g., 2 disclosed bands) or 0 disclosed bands are labeled explicitly rather than imputed; RSUs, annual bonuses, and sign-on awards are excluded.</li>
      <li><strong>Internal transfers &amp; unadvertised roles:</strong> Counts reflect externally advertised AI requisitions captured on {_esc(data['snapshot_date'])}, not confidential internal mobility, executive search mandates, or agency-only placements.</li>
      <li><strong>Company-wide AI maturity:</strong> A low public AI posting count in an Emerging sector reflects public hiring volume at snapshot time, not absence of internal ML teams, vendor-delivered AI, or third-party consulting engagements.</li>
      <li><strong>Private or WAF-gated portals:</strong> Enterprises operating behind strict anti-bot gates or non-public career portals are recorded transparently in the SQLite audit ledger without bypass attempts.</li>
    </ul>
    <p class="colophon">
      Signal Desk · Zero-CDN Static Build · Generated deterministically from <code>data/sector_scorecard.json</code> and <code>data/fortune1000_jobs.sqlite</code> ·
      <a href="{_esc(repo_url)}" target="_blank" rel="noopener noreferrer">{_esc(GITHUB_OWNER)}/{_esc(REPO_NAME)} ↗</a>
    </p>
  </footer>
</main>

<script>
(function () {{
  var activeTier = "ALL";
  var searchInput = document.getElementById("search-input");
  var sortSelect = document.getElementById("sort-select");
  var resultCount = document.getElementById("result-count");
  var emptyState = document.getElementById("empty-state");
  var grid = document.getElementById("sectors-grid");
  var cards = Array.prototype.slice.call(grid.querySelectorAll(".sector-card"));
  var pills = Array.prototype.slice.call(document.querySelectorAll(".filter-pill"));
  var total = cards.length;

  function numAttr(el, name) {{
    var v = parseFloat(el.getAttribute(name));
    return isNaN(v) ? -1 : v;
  }}

  function sortCards() {{
    var mode = sortSelect.value || "postings";
    cards.sort(function (a, b) {{
      var diff = 0;
      if (mode === "median") {{
        diff = numAttr(b, "data-median") - numAttr(a, "data-median");
        if (diff === 0) diff = numAttr(b, "data-postings") - numAttr(a, "data-postings");
      }} else if (mode === "hiring_rate") {{
        diff = numAttr(b, "data-hiring-rate") - numAttr(a, "data-hiring-rate");
        if (diff === 0) diff = numAttr(b, "data-postings") - numAttr(a, "data-postings");
      }} else {{
        diff = numAttr(b, "data-postings") - numAttr(a, "data-postings");
      }}
      if (diff !== 0) return diff;
      var sa = a.getAttribute("data-sector") || "";
      var sb = b.getAttribute("data-sector") || "";
      return sa.localeCompare(sb);
    }});

    var frag = document.createDocumentFragment();
    cards.forEach(function (card, idx) {{
      var rankEl = card.querySelector(".rank-num");
      if (rankEl) {{
        var n = idx + 1;
        rankEl.textContent = (n < 10 ? "0" : "") + n + ".";
      }}
      frag.appendChild(card);
    }});
    grid.appendChild(frag);
  }}

  function applyFilters() {{
    var q = (searchInput.value || "").trim().toLowerCase();
    var visible = 0;
    cards.forEach(function (card) {{
      var tier = card.getAttribute("data-tier") || "";
      var hay = card.getAttribute("data-search") || "";
      var matchTier = activeTier === "ALL" || tier === activeTier;
      var matchQuery = !q || hay.indexOf(q) !== -1;
      if (matchTier && matchQuery) {{
        card.classList.remove("hidden");
        visible += 1;
      }} else {{
        card.classList.add("hidden");
      }}
    }});
    resultCount.textContent = "Showing " + visible + " of " + total + " sectors";
    emptyState.style.display = visible === 0 ? "block" : "none";
  }}

  pills.forEach(function (pill) {{
    pill.addEventListener("click", function () {{
      activeTier = pill.getAttribute("data-tier") || "ALL";
      pills.forEach(function (p) {{ p.classList.remove("active"); }});
      pill.classList.add("active");
      applyFilters();
    }});
  }});

  searchInput.addEventListener("input", applyFilters);
  sortSelect.addEventListener("change", function () {{
    sortCards();
    applyFilters();
  }});
}})();
</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build docs/sectors.html from data/sector_scorecard.json and data/fortune1000_jobs.sqlite."
    )
    parser.add_argument("--scorecard", type=Path, default=DEFAULT_SCORECARD)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    data = load_sector_matrix_data(args.scorecard, args.db, args.state)
    html_out = render_html(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_out, encoding="utf-8", newline="\n")
    print(
        f"[OK] Wrote {args.out} ({data['total_sectors']} sectors, "
        f"{data['total_postings']} postings, {data['total_full_jds']} full JDs, "
        f"{data['total_salary_bands']} salary bands, {len(html_out):,} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
