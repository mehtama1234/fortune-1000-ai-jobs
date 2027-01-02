"""Build the zero-CDN Signal Desk Open-Data & SHA-256 Reproducibility Hub (docs/open-data.html).

Reads docs/exports/feed_manifest.json and STATE.json, computes exact file metadata
including feed_manifest.json itself, and emits a self-contained Ink-and-Paper HTML
page (zero CDN, zero green) with:
- Direct download links, exact byte sizes, row counts, and 1-click Copy SHA-256 buttons
  for all 5 exported artifacts
- Interactive schema reference tables for postings CSV, receipts CSV, and summary JSON
- Copyable reproducibility snippets (curl + sha256sum, Python pandas/sqlite3, Atom RSS)
- Audit state reconciliation from STATE.json
- Explicit "What This Does Not Show" boundary
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "exports" / "feed_manifest.json"
DEFAULT_STATE = REPO_ROOT / "STATE.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "open-data.html"
DEFAULT_BRIEFING_PDF = REPO_ROOT / "docs" / "F1000_EXECUTIVE_BRIEFING_2027.pdf"

GITHUB_OWNER = "mehtama1234"
REPO_NAME = "fortune-1000-ai-jobs"
PAGES_BASE_URL = f"https://{GITHUB_OWNER}.github.io/{REPO_NAME}"

FEED_DISPLAY_ORDER: tuple[str, ...] = (
    "fortune1000_ai_postings.csv",
    "fortune1000_receipts.csv",
    "fortune1000_summary.json",
    "fortune1000_ai_jobs_feed.xml",
    "feed_manifest.json",
)

POSTINGS_SCHEMA: tuple[tuple[str, str, str, str], ...] = (
    ("rank", "integer", "Required", "Fortune 1000 enterprise rank (1-1,000)."),
    ("company_name", "string", "Required", "Canonical Fortune 1000 company name."),
    ("sector", "string", "Required", "Fortune 21-sector classification."),
    (
        "ats_provider",
        "string",
        "Required",
        "Source ATS or discovery adapter (e.g., workday, oracle_orc, smartrecruiters, greenhouse, linkedin_scrapecreators).",
    ),
    ("title", "string", "Required", "Normalized job posting title."),
    (
        "job_family",
        "string",
        "Required",
        "Deterministic AI taxonomy bucket (JF01 through JF12).",
    ),
    ("seniority", "string", "Required", "Normalized seniority band (e.g., Senior, Staff/Principal, Director+)."),
    ("work_mode", "string", "Required", "Normalized workplace policy (On-site, Hybrid, Remote, Unspecified)."),
    ("location", "string", "Nullable", "Primary city/state/country string from the ATS payload."),
    ("salary_min", "integer", "Nullable", "Disclosed annual base salary floor in USD (excludes equity/bonus)."),
    ("salary_max", "integer", "Nullable", "Disclosed annual base salary ceiling in USD (excludes equity/bonus)."),
    ("url", "string (URL)", "Required", "Direct public posting URL on the enterprise ATS or source board."),
)

RECEIPTS_SCHEMA: tuple[tuple[str, str, str, str], ...] = (
    ("rank", "integer", "Required", "Fortune 1000 enterprise rank (1-1,000)."),
    ("company_name", "string", "Required", "Canonical Fortune 1000 company name."),
    ("sector", "string", "Required", "Fortune 21-sector classification."),
    ("industry", "string", "Required", "Sub-sector industry label from the Fortune registry."),
    ("domain", "string", "Nullable", "Primary corporate web domain audited for ATS endpoints."),
    ("ats_provider", "string", "Required", "Verified ATS provider or LinkedIn gap-fill source."),
    (
        "status",
        "string",
        "Required",
        "Audit outcome receipt (indexed, zero_ai_roles, waf_blocked, or discovery status).",
    ),
    ("http_status", "integer", "Nullable", "Last observed HTTP response code from the public ATS endpoint."),
    ("ai_jobs_found", "integer", "Required", "Count of deduplicated live AI postings matched for this company."),
    ("jds_fetched", "integer", "Required", "Count of postings with full job description text parsed."),
    ("checked_at_utc", "string (ISO-8601)", "Required", "UTC timestamp when the company receipt was recorded."),
)

SUMMARY_SCHEMA: tuple[tuple[str, str, str, str], ...] = (
    ("schema", "string", "Required", "Schema version identifier (fortune1000.summary.v1)."),
    ("generated_at_utc", "string (ISO-8601)", "Required", "UTC timestamp when the summary JSON was exported."),
    ("source_analytics_generated_at_utc", "string (ISO-8601)", "Nullable", "Timestamp of upstream deterministic analytics build."),
    ("coverage", "object", "Required", "Audit coverage totals: audited companies, verified ATS, hiring companies, total postings, full JDs."),
    ("by_ats_provider", "object", "Required", "Company and posting counts grouped by ATS provider."),
    ("by_job_family", "object", "Required", "Live posting counts across standardized AI job families (JF01-JF12)."),
    ("by_seniority", "object", "Required", "Live posting counts by normalized seniority tier."),
    ("by_work_mode", "object", "Required", "Live posting counts by Remote, Hybrid, On-site, or Unspecified."),
    ("cloud_ai_stack_mentions", "object", "Required", "Frequency counts of cloud/LLM infrastructure stack mentions in parsed JDs."),
    ("legacy_enterprise_mentions", "object", "Required", "Frequency counts of legacy enterprise systems (SAP, Oracle, Mainframe, etc.)."),
    ("compliance_mandate_mentions", "object", "Required", "Frequency counts of regulatory/governance frameworks (HIPAA, SOC 2, EU AI Act, etc.)."),
    ("salary_summary", "object", "Required", "Disclosed base-salary count, P25/median/P75 midpoints, and medians by job family."),
    ("top_hiring_companies", "array[object]", "Required", "Ranked list of top Fortune 1000 AI hiring enterprises with posting counts."),
    ("sector_scorecard", "object", "Required", "21-sector enterprise AI opportunity scorecard with tiers and flagship proof counts."),
)


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _fmt_bytes(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _fmt_row_label(filename: str, row_count: int) -> str:
    if filename.endswith(".csv"):
        return f"{row_count:,} rows"
    if filename.endswith(".xml"):
        return f"{row_count:,} entries"
    if filename == "feed_manifest.json":
        return f"{row_count:,} feeds"
    return f"{row_count:,} object"


def load_open_data_context(
    manifest_path: Path,
    state_path: Path,
    briefing_pdf_path: Path = DEFAULT_BRIEFING_PDF,
) -> dict[str, Any]:
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing feed manifest: {manifest_path}")
    if not state_path.is_file():
        raise FileNotFoundError(f"Missing STATE.json: {state_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    state = json.loads(state_path.read_text(encoding="utf-8"))

    manifest_files_raw = list(manifest.get("files") or [])
    by_name: dict[str, dict[str, Any]] = {}
    for entry in manifest_files_raw:
        fname = str(entry.get("filename") or "")
        if not fname:
            continue
        by_name[fname] = {
            "filename": fname,
            "relative_path": str(entry.get("relative_path") or f"exports/{fname}"),
            "format": str(entry.get("format") or "").upper(),
            "description": str(entry.get("description") or ""),
            "row_count": int(entry.get("row_count") or 0),
            "bytes": int(entry.get("bytes") or 0),
            "sha256": str(entry.get("sha256") or ""),
            "in_manifest": True,
        }

    # Include feed_manifest.json itself with live byte size and SHA-256
    manifest_bytes = manifest_path.stat().st_size
    manifest_sha = _sha256_file(manifest_path)
    by_name["feed_manifest.json"] = {
        "filename": "feed_manifest.json",
        "relative_path": "exports/feed_manifest.json",
        "format": "MANIFEST",
        "description": "Machine-readable SHA-256 integrity manifest indexing all exported CSV, JSON, and Atom feeds.",
        "row_count": len(manifest_files_raw),
        "bytes": manifest_bytes,
        "sha256": manifest_sha,
        "in_manifest": False,
    }

    ordered_feeds: list[dict[str, Any]] = []
    for fname in FEED_DISPLAY_ORDER:
        if fname in by_name:
            ordered_feeds.append(by_name[fname])
    for fname, item in by_name.items():
        if fname not in FEED_DISPLAY_ORDER:
            ordered_feeds.append(item)

    total_bytes = sum(int(f["bytes"]) for f in ordered_feeds)

    briefing_pdf: dict[str, Any] = {
        "filename": briefing_pdf_path.name,
        "relative_path": briefing_pdf_path.name,
        "exists": briefing_pdf_path.is_file(),
        "bytes": briefing_pdf_path.stat().st_size if briefing_pdf_path.is_file() else 0,
        "sha256": _sha256_file(briefing_pdf_path) if briefing_pdf_path.is_file() else "",
    }

    return {
        "manifest": manifest,
        "state": state,
        "feeds": ordered_feeds,
        "total_bytes": total_bytes,
        "briefing_pdf": briefing_pdf,
        "schema": str(manifest.get("schema") or "fortune1000.feeds.v1"),
        "generated_at_utc": str(manifest.get("generated_at_utc") or ""),
        "source_analytics_generated_at_utc": str(
            manifest.get("source_analytics_generated_at_utc") or ""
        ),
    }


def _build_curl_snippet(feeds: list[dict[str, Any]]) -> str:
    data_feeds = [f for f in feeds if f["in_manifest"]]
    lines = [
        "# 1. Download all exported Fortune 1000 AI feeds + manifest",
        "mkdir -p fortune1000-exports && cd fortune1000-exports",
        f'BASE_URL="{PAGES_BASE_URL}/exports"',
    ]
    for f in feeds:
        lines.append(f'curl -fsSLO "$BASE_URL/{f["filename"]}"')
    lines.append("")
    lines.append("# 2. Verify cryptographic SHA-256 checksums against feed_manifest.json")
    lines.append("cat <<'EOF' | sha256sum -c -")
    for f in data_feeds:
        lines.append(f'{f["sha256"]}  {f["filename"]}')
    lines.append("EOF")
    return "\n".join(lines)


def _build_sha256sums_block(feeds: list[dict[str, Any]]) -> str:
    return "\n".join(
        f'{f["sha256"]}  {f["filename"]}' for f in feeds if f["in_manifest"]
    )


def _build_python_snippet(feeds: list[dict[str, Any]]) -> str:
    postings = next(
        (f for f in feeds if f["filename"] == "fortune1000_ai_postings.csv"),
        None,
    )
    postings_sha = postings["sha256"] if postings else ""
    return "\n".join(
        [
            "import hashlib",
            "import sqlite3",
            "import urllib.request",
            "import pandas as pd",
            "",
            f'BASE = "{PAGES_BASE_URL}/exports"',
            f'EXPECTED_POSTINGS_SHA256 = "{postings_sha}"',
            "",
            "# Option A: Download, verify SHA-256, and load CSV feeds with pandas",
            'postings_raw = urllib.request.urlopen(f"{BASE}/fortune1000_ai_postings.csv").read()',
            "actual_sha = hashlib.sha256(postings_raw).hexdigest()",
            'assert actual_sha == EXPECTED_POSTINGS_SHA256, f"Checksum mismatch: {actual_sha}"',
            "",
            'postings_df = pd.read_csv(f"{BASE}/fortune1000_ai_postings.csv")',
            'receipts_df = pd.read_csv(f"{BASE}/fortune1000_receipts.csv")',
            'print(f"Loaded {len(postings_df):,} postings across {len(receipts_df):,} company receipts")',
            'print(postings_df["job_family"].value_counts().head(5))',
            "",
            "# Option B: Query the cloned local SQLite database directly (includes full JD text)",
            'conn = sqlite3.connect("file:data/fortune1000_jobs.sqlite?mode=ro", uri=True)',
            "top_sectors = pd.read_sql_query(",
            '    "SELECT sector, COUNT(*) AS postings FROM job_postings GROUP BY sector ORDER BY postings DESC LIMIT 10",',
            "    conn,",
            ")",
            "conn.close()",
            "print(top_sectors)",
        ]
    )


def _build_atom_snippet() -> str:
    atom_url = f"{PAGES_BASE_URL}/exports/fortune1000_ai_jobs_feed.xml"
    return "\n".join(
        [
            "# Atom 1.0 Syndication Feed URL (paste into Feedly, NetNewsWire, Inoreader, or Miniflux)",
            atom_url,
            "",
            "# Quick CLI check of the Atom feed header and entry count",
            f'curl -fsSL "{atom_url}" | grep -c "<entry>"',
        ]
    )


def _render_feed_rows(feeds: list[dict[str, Any]]) -> str:
    rows: list[str] = []
    for f in feeds:
        fname = f["filename"]
        rel_path = f["relative_path"]
        fmt = f["format"]
        desc = f["description"]
        row_label = _fmt_row_label(fname, int(f["row_count"]))
        byte_count = int(f["bytes"])
        human_size = _fmt_bytes(byte_count)
        sha = f["sha256"]
        short_sha = f"{sha[:16]}\u2026{sha[-12:]}" if len(sha) > 32 else sha
        badge_cls = "badge-rust" if fmt in ("CSV", "MANIFEST") else "badge-ink"

        rows.append(
            f"<tr>"
            f'<td>'
            f'<div class="file-title">'
            f'<span class="fmt-badge {badge_cls}">{_esc(fmt)}</span>'
            f'<a class="file-link" href="{_esc(rel_path)}" download="{_esc(fname)}">{_esc(fname)}</a>'
            f"</div>"
            f'<div class="file-desc">{_esc(desc)}</div>'
            f"</td>"
            f'<td class="num mono">{_esc(row_label)}</td>'
            f'<td class="num mono">'
            f'<div>{_esc(human_size)}</div>'
            f'<div class="muted-small">{byte_count:,} B</div>'
            f"</td>"
            f'<td class="sha-cell">'
            f'<code class="sha-code" title="{_esc(sha)}">{_esc(short_sha)}</code>'
            f'<div class="sha-full">{_esc(sha)}</div>'
            f"</td>"
            f'<td class="action-cell">'
            f'<div class="action-stack">'
            f'<a class="mini-btn" href="{_esc(rel_path)}" download="{_esc(fname)}">Download</a>'
            f'<button type="button" class="mini-btn mini-btn-rust copy-btn" '
            f'data-copy="{_esc(sha)}" data-label="Copy SHA-256">Copy SHA-256</button>'
            f"</div>"
            f"</td>"
            f"</tr>"
        )
    return "\n          ".join(rows)


def _render_schema_rows(
    dataset_key: str,
    dataset_label: str,
    rows_spec: tuple[tuple[str, str, str, str], ...],
) -> str:
    out: list[str] = []
    for col_name, dtype, req, desc in rows_spec:
        req_cls = "req-badge" if req == "Required" else "opt-badge"
        out.append(
            f'<tr data-schema="{_esc(dataset_key)}">'
            f'<td><span class="schema-tag">{_esc(dataset_label)}</span></td>'
            f'<td class="mono strong-cell">{_esc(col_name)}</td>'
            f'<td class="mono">{_esc(dtype)}</td>'
            f'<td><span class="{req_cls}">{_esc(req)}</span></td>'
            f"<td>{_esc(desc)}</td>"
            f"</tr>"
        )
    return "\n          ".join(out)


def _render_provider_rows(state: dict[str, Any]) -> str:
    by_provider = state.get("by_provider") or {}
    total_checked = max(int(state.get("companies_checked") or 0), 1)
    sorted_items = sorted(
        by_provider.items(),
        key=lambda kv: (-int(kv[1]), str(kv[0])),
    )
    rows: list[str] = []
    for provider, count in sorted_items:
        cnt = int(count)
        share = (cnt / total_checked) * 100.0
        rows.append(
            f"<tr>"
            f'<td class="mono strong-cell">{_esc(provider)}</td>'
            f'<td class="num mono">{cnt:,}</td>'
            f'<td class="num mono">{share:.1f}%</td>'
            f'<td class="bar-cell">'
            f'<div class="bar-track"><div class="bar-fill" style="width:{min(share, 100.0):.1f}%"></div></div>'
            f"</td>"
            f"</tr>"
        )
    return "\n          ".join(rows)


def render_html(ctx: dict[str, Any]) -> str:
    feeds = ctx["feeds"]
    state = ctx["state"]
    schema_id = ctx["schema"]
    generated_at_utc = ctx["generated_at_utc"]
    generated_date = generated_at_utc[:10] if generated_at_utc else "Latest"
    state_updated = str(state.get("updated_at_utc") or "")
    total_bytes = int(ctx["total_bytes"])

    companies_checked = int(state.get("companies_checked") or 0)
    companies_with_ai = int(state.get("companies_with_ai_jobs") or 0)
    total_postings = int(state.get("total_ai_postings") or 0)
    full_jds = int(state.get("postings_with_full_jd") or 0)
    full_jd_pct = (full_jds / total_postings * 100.0) if total_postings else 0.0
    by_status = state.get("by_status") or {}
    indexed_cnt = int(by_status.get("indexed") or 0)
    zero_ai_cnt = int(by_status.get("zero_ai_roles") or 0)

    feed_rows_html = _render_feed_rows(feeds)
    schema_rows_html = "\n          ".join(
        [
            _render_schema_rows("postings", "postings.csv", POSTINGS_SCHEMA),
            _render_schema_rows("receipts", "receipts.csv", RECEIPTS_SCHEMA),
            _render_schema_rows("summary", "summary.json", SUMMARY_SCHEMA),
        ]
    )
    provider_rows_html = _render_provider_rows(state)

    curl_snippet = _build_curl_snippet(feeds)
    sha256sums_block = _build_sha256sums_block(feeds)
    python_snippet = _build_python_snippet(feeds)
    atom_snippet = _build_atom_snippet()
    atom_url = f"{PAGES_BASE_URL}/exports/fortune1000_ai_jobs_feed.xml"
    repo_url = f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}"

    briefing_pdf = ctx.get("briefing_pdf") or {
        "filename": "F1000_EXECUTIVE_BRIEFING_2027.pdf",
        "relative_path": "F1000_EXECUTIVE_BRIEFING_2027.pdf",
        "exists": False,
        "bytes": 0,
        "sha256": "",
    }
    pdf_fname = str(briefing_pdf["filename"])
    pdf_rel = str(briefing_pdf["relative_path"])
    pdf_bytes = int(briefing_pdf.get("bytes") or 0)
    pdf_sha = str(briefing_pdf.get("sha256") or "")
    pdf_meta_text = (
        f"US Letter PDF · {_fmt_bytes(pdf_bytes)} ({pdf_bytes:,} B)"
        if pdf_bytes > 0
        else "US Letter PDF · Print-ready export"
    )
    pdf_copy_btn = (
        f'<button type="button" class="mini-btn mini-btn-rust copy-btn" '
        f'data-copy="{_esc(pdf_sha)}" data-label="Copy SHA-256">Copy SHA-256</button>'
        if pdf_sha
        else ""
    )
    pdf_callout_html = (
        f'<div class="pdf-callout">'
        f'<div class="pdf-callout-info">'
        f'<div class="file-title">'
        f'<span class="fmt-badge badge-rust">PDF</span>'
        f'<a class="file-link" href="{_esc(pdf_rel)}" download="{_esc(pdf_fname)}">{_esc(pdf_fname)}</a>'
        f"</div>"
        f'<div class="pdf-callout-desc">'
        f"Print-ready US Letter Executive Briefing rendered from <code>docs/briefing.html</code> · "
        f'<span class="mono">{_esc(pdf_meta_text)}</span>'
        f"</div>"
        f"</div>"
        f'<div class="pdf-callout-actions">'
        f'<a class="mini-btn" href="{_esc(pdf_rel)}" download="{_esc(pdf_fname)}">Download PDF</a>'
        f"{pdf_copy_btn}"
        f"</div>"
        f"</div>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Fortune 1000 Open-Data &amp; SHA-256 Reproducibility Hub — Signal Desk</title>
<meta name="description" content="Zero-CDN Signal Desk open-data hub for Fortune 1000 AI hiring CSV, JSON, and Atom 1.0 feeds with exact byte counts, SHA-256 checksums, schema reference, and reproducible verification snippets." />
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
    font-size: 1.44rem;
    font-weight: 700;
    line-height: 1.12;
    color: var(--ink);
    margin-bottom: 3px;
    font-variant-numeric: tabular-nums;
  }}

  .kpi-sub {{
    font-size: 11px;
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

  .panel-head {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 12px;
    padding-bottom: 12px;
    margin-bottom: 14px;
    border-bottom: 1px solid var(--rule);
  }}

  .panel-kicker {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    color: var(--rust);
    font-weight: 700;
    margin-bottom: 4px;
  }}

  .panel h2 {{
    font-family: var(--font-serif);
    font-size: 1.28rem;
    font-weight: 700;
    margin: 0;
    color: var(--ink);
  }}

  .panel-note {{
    margin: 4px 0 0;
    font-size: 0.85rem;
    color: var(--ink-muted);
  }}

  .pill-group {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}

  .pill-btn {{
    font-family: var(--font-mono);
    font-size: 11.5px;
    font-weight: 600;
    padding: 6px 11px;
    border-radius: 999px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink-muted);
    cursor: pointer;
    transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
  }}

  .pill-btn:hover {{
    border-color: var(--rust);
    color: var(--ink);
  }}

  .pill-btn.active {{
    background: var(--rust);
    border-color: var(--rust-dark);
    color: #faf6ee;
  }}

  .table-wrap {{
    width: 100%;
    overflow-x: auto;
  }}

  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.87rem;
  }}

  th {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
    text-align: left;
    padding: 9px 10px;
    border-bottom: 2px solid var(--rule-strong);
    white-space: nowrap;
  }}

  th.num, td.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}

  td {{
    padding: 10px;
    border-bottom: 1px solid var(--rule);
    vertical-align: top;
  }}

  tbody tr:last-child td {{
    border-bottom: none;
  }}

  tbody tr:hover {{
    background: rgba(235, 226, 211, 0.45);
  }}

  .mono {{
    font-family: var(--font-mono);
    font-size: 0.82rem;
  }}

  .strong-cell {{
    font-weight: 700;
    color: var(--ink);
  }}

  .muted-small {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-faint);
  }}

  .file-title {{
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 4px;
  }}

  .file-link {{
    font-family: var(--font-mono);
    font-weight: 700;
    font-size: 0.88rem;
    color: var(--ink);
  }}

  .file-link:hover {{
    color: var(--rust);
  }}

  .file-desc {{
    font-size: 0.82rem;
    color: var(--ink-muted);
    max-width: 340px;
  }}

  .fmt-badge {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.06em;
    padding: 2px 6px;
    border-radius: 3px;
  }}

  .badge-rust {{
    background: var(--rust-soft);
    color: var(--rust-dark);
    border: 1px solid rgba(154, 74, 34, 0.3);
  }}

  .badge-ink {{
    background: var(--paper-inset);
    color: var(--ink);
    border: 1px solid var(--rule-strong);
  }}

  .sha-cell {{
    max-width: 290px;
  }}

  .sha-code {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 11.5px;
    background: var(--paper-inset);
    padding: 2px 6px;
    border-radius: 4px;
    color: var(--ink);
    margin-bottom: 3px;
  }}

  .sha-full {{
    font-family: var(--font-mono);
    font-size: 10px;
    color: var(--ink-faint);
    word-break: break-all;
    line-height: 1.3;
  }}

  .action-cell {{
    white-space: nowrap;
  }}

  .action-stack {{
    display: flex;
    flex-direction: column;
    gap: 6px;
    align-items: flex-end;
  }}

  .mini-btn {{
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 4px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
    cursor: pointer;
    text-decoration: none;
    min-width: 106px;
    transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }}

  .mini-btn:hover {{
    border-color: var(--rust);
    background: var(--paper-inset);
    color: var(--ink);
    text-decoration: none;
  }}

  .mini-btn-rust {{
    border-color: rgba(154, 74, 34, 0.45);
    color: var(--rust-dark);
    background: rgba(154, 74, 34, 0.08);
  }}

  .mini-btn-rust:hover {{
    background: var(--rust);
    border-color: var(--rust-dark);
    color: #faf6ee;
  }}

  .copy-btn.copied {{
    background: var(--ink);
    border-color: var(--ink);
    color: #faf6ee;
  }}

  .schema-tag {{
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 3px;
    background: var(--paper-inset);
    color: var(--ink-muted);
    white-space: nowrap;
  }}

  .req-badge {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    font-weight: 700;
    color: var(--rust-dark);
  }}

  .opt-badge {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    color: var(--ink-faint);
  }}

  .snippet-grid {{
    display: grid;
    grid-template-columns: 1fr;
    gap: 14px;
  }}

  .snippet-card {{
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 6px;
    overflow: hidden;
  }}

  .snippet-head {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    padding: 10px 14px;
    background: var(--paper-inset);
    border-bottom: 1px solid var(--rule);
  }}

  .snippet-title {{
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 700;
    color: var(--ink);
  }}

  .snippet-actions {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
  }}

  pre.code-block {{
    margin: 0;
    padding: 14px;
    overflow-x: auto;
    font-family: var(--font-mono);
    font-size: 12px;
    line-height: 1.5;
    color: var(--ink);
    background: var(--paper-card);
  }}

  .state-grid {{
    display: grid;
    grid-template-columns: 1fr 1.25fr;
    gap: 16px;
  }}

  @media (max-width: 820px) {{
    .state-grid {{ grid-template-columns: 1fr; }}
  }}

  .kv-list {{
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 8px 12px;
    margin: 0;
    padding: 0;
  }}

  .kv-list dt {{
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--ink-muted);
    border-bottom: 1px dashed var(--rule);
    padding-bottom: 6px;
  }}

  .kv-list dd {{
    margin: 0;
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 700;
    color: var(--ink);
    text-align: right;
    border-bottom: 1px dashed var(--rule);
    padding-bottom: 6px;
  }}

  .bar-cell {{
    width: 150px;
  }}

  .bar-track {{
    width: 100%;
    height: 8px;
    background: var(--paper-inset);
    border-radius: 999px;
    overflow: hidden;
  }}

  .bar-fill {{
    height: 100%;
    background: var(--rust);
    border-radius: 999px;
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

  .pdf-callout {{
    margin-top: 14px;
    padding: 12px 14px;
    background: var(--paper);
    border: 1px solid var(--rule);
    border-left: 3px solid var(--rust);
    border-radius: 5px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
  }}

  .pdf-callout-info {{
    min-width: 0;
    flex: 1 1 260px;
  }}

  .pdf-callout .file-title {{
    flex-wrap: wrap;
  }}

  .pdf-callout .file-link {{
    overflow-wrap: anywhere;
  }}

  .pdf-callout-desc {{
    font-size: 0.82rem;
    color: var(--ink-muted);
  }}

  .pdf-callout-actions {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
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
      <div class="eyebrow">Signal Desk · Open Data &amp; SHA-256 Reproducibility Hub</div>
      <h1>Fortune 1000 Open-Data Feeds &amp; Integrity Hub</h1>
      <p class="subtitle">
        Zero-CDN public distribution desk for the Fortune 1000 AI hiring corpus. Every CSV, JSON, and Atom 1.0
        artifact is exported with LF-only UTF-8 formatting, exact byte counts, and cryptographic SHA-256 checksums
        indexed in <code>docs/exports/feed_manifest.json</code>.
      </p>
    </div>
    <nav class="nav-links" aria-label="Signal Desk navigation">
      <a class="btn" href="index.html">Dashboard</a>
      <a class="btn" href="briefing.html">Executive Briefing</a>
      <a class="btn" href="{_esc(pdf_rel)}" download="{_esc(pdf_fname)}">Briefing PDF</a>
      <a class="btn" href="target-briefs.html">Target Briefs</a>
      <a class="btn" href="sectors.html">Sector Matrix</a>
      <a class="btn" href="company-lookup.html">1,000-Company Lookup</a>
      <a class="btn" href="trends.html">Trends</a>
    </nav>
  </header>

  <section class="kpi-grid" aria-label="Open-data distribution summary">
    <div class="kpi kpi-rust">
      <div class="kpi-label">Exported Artifacts</div>
      <div class="kpi-val">{len(feeds)} files</div>
      <div class="kpi-sub">{_esc(_fmt_bytes(total_bytes))} ({total_bytes:,} B total)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Companies Checked</div>
      <div class="kpi-val">{companies_checked:,}</div>
      <div class="kpi-sub">{companies_with_ai:,} hiring AI roles</div>
    </div>
    <div class="kpi kpi-rust">
      <div class="kpi-label">Live AI Postings</div>
      <div class="kpi-val">{total_postings:,}</div>
      <div class="kpi-sub">{full_jds:,} full JDs ({full_jd_pct:.1f}%)</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Manifest Schema</div>
      <div class="kpi-val">{_esc(generated_date)}</div>
      <div class="kpi-sub">{_esc(schema_id)}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Integrity Check</div>
      <div class="kpi-val">SHA-256</div>
      <div class="kpi-sub">LF-only UTF-8 · Zero CDN</div>
    </div>
  </section>

  <section class="panel" aria-label="Exported feeds and SHA-256 checksums">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 1 · Exported Public Feeds</div>
        <h2>Direct Downloads &amp; Cryptographic SHA-256 Checksums</h2>
        <p class="panel-note">
          Generated at <code>{_esc(generated_at_utc)}</code> from <code>docs/exports/feed_manifest.json</code>.
          Verify any download locally with <code>sha256sum -c</code>.
        </p>
      </div>
      <button type="button" class="btn copy-btn" data-copy="{_esc(sha256sums_block)}" data-label="Copy SHA256SUMS">Copy SHA256SUMS</button>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Artifact &amp; Description</th>
            <th class="num">Records</th>
            <th class="num">Exact Size</th>
            <th>SHA-256 Digest</th>
            <th class="num">Actions</th>
          </tr>
        </thead>
        <tbody>
          {feed_rows_html}
        </tbody>
      </table>
    </div>
    {pdf_callout_html}
  </section>

  <section class="panel" aria-label="Dataset schema reference">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 2 · Data Dictionary</div>
        <h2>Schema Reference: Postings CSV, Receipts CSV &amp; Summary JSON</h2>
        <p class="panel-note">
          Exact column names, types, and nullability for downstream SQL, pandas, DuckDB, and JSON consumers.
        </p>
      </div>
      <div class="pill-group" role="group" aria-label="Filter schema table by dataset">
        <button type="button" class="pill-btn active" data-schema-filter="all">All ({len(POSTINGS_SCHEMA) + len(RECEIPTS_SCHEMA) + len(SUMMARY_SCHEMA)})</button>
        <button type="button" class="pill-btn" data-schema-filter="postings">Postings CSV ({len(POSTINGS_SCHEMA)})</button>
        <button type="button" class="pill-btn" data-schema-filter="receipts">Receipts CSV ({len(RECEIPTS_SCHEMA)})</button>
        <button type="button" class="pill-btn" data-schema-filter="summary">Summary JSON ({len(SUMMARY_SCHEMA)})</button>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Dataset</th>
            <th>Field / Column</th>
            <th>Type</th>
            <th>Requirement</th>
            <th>Description</th>
          </tr>
        </thead>
        <tbody id="schema-tbody">
          {schema_rows_html}
        </tbody>
      </table>
    </div>
  </section>

  <section class="panel" aria-label="Reproducibility code snippets">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 3 · Reproducibility Snippets</div>
        <h2>Verify, Load &amp; Subscribe in One Command</h2>
        <p class="panel-note">
          Copyable shell, Python, and Atom 1.0 syndication workflows wired directly to the current SHA-256 digests.
        </p>
      </div>
    </div>

    <div class="snippet-grid">
      <article class="snippet-card">
        <div class="snippet-head">
          <span class="snippet-title">1. Shell · curl Download + sha256sum Verification</span>
          <div class="snippet-actions">
            <button type="button" class="mini-btn mini-btn-rust copy-btn" data-copy-target="snippet-curl" data-label="Copy Snippet">Copy Snippet</button>
          </div>
        </div>
        <pre class="code-block" id="snippet-curl">{_esc(curl_snippet)}</pre>
      </article>

      <article class="snippet-card">
        <div class="snippet-head">
          <span class="snippet-title">2. Python · pandas CSV Loader (with SHA-256 Check) &amp; sqlite3 Query</span>
          <div class="snippet-actions">
            <button type="button" class="mini-btn mini-btn-rust copy-btn" data-copy-target="snippet-python" data-label="Copy Snippet">Copy Snippet</button>
          </div>
        </div>
        <pre class="code-block" id="snippet-python">{_esc(python_snippet)}</pre>
      </article>

      <article class="snippet-card">
        <div class="snippet-head">
          <span class="snippet-title">3. Syndication · Atom 1.0 RSS Feed URL</span>
          <div class="snippet-actions">
            <a class="mini-btn" href="exports/fortune1000_ai_jobs_feed.xml" target="_blank" rel="noopener noreferrer">Open Feed</a>
            <button type="button" class="mini-btn mini-btn-rust copy-btn" data-copy="{_esc(atom_url)}" data-label="Copy URL">Copy URL</button>
            <button type="button" class="mini-btn copy-btn" data-copy-target="snippet-atom" data-label="Copy Snippet">Copy Snippet</button>
          </div>
        </div>
        <pre class="code-block" id="snippet-atom">{_esc(atom_snippet)}</pre>
      </article>
    </div>
  </section>

  <section class="panel" aria-label="Audit state reconciliation">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 4 · Audit State Reconciliation</div>
        <h2>Pipeline State &amp; Source Provider Mix (<code>STATE.json</code>)</h2>
        <p class="panel-note">
          Reconciles exported CSV/JSON counts against the latest deterministic sweep checkpoint in <code>STATE.json</code>.
        </p>
      </div>
    </div>

    <div class="state-grid">
      <div>
        <dl class="kv-list">
          <dt>STATE.json Updated (UTC)</dt>
          <dd>{_esc(state_updated)}</dd>
          <dt>Companies Audited</dt>
          <dd>{companies_checked:,}</dd>
          <dt>Companies With AI Jobs</dt>
          <dd>{companies_with_ai:,}</dd>
          <dt>Indexed / Zero-AI Receipts</dt>
          <dd>{indexed_cnt:,} / {zero_ai_cnt:,}</dd>
          <dt>Total Live AI Postings</dt>
          <dd>{total_postings:,}</dd>
          <dt>Postings With Full JD</dt>
          <dd>{full_jds:,} ({full_jd_pct:.1f}%)</dd>
        </dl>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Discovery Provider</th>
              <th class="num">Companies</th>
              <th class="num">Share</th>
              <th class="bar-cell">Coverage</th>
            </tr>
          </thead>
          <tbody>
            {provider_rows_html}
          </tbody>
        </table>
      </div>
    </div>
  </section>

  <footer class="boundary-footer">
    <h2>What This Does Not Show</h2>
    <ul>
      <li><strong>Raw full job-description text in CSV exports:</strong> To keep <code>fortune1000_ai_postings.csv</code> compact and spreadsheet-friendly, raw multi-kilobyte JD bodies remain in <code>data/fortune1000_jobs.sqlite</code> rather than inside the CSV feed.</li>
      <li><strong>Private portals, internal transfers &amp; WAF-blocked boards:</strong> Requisitions filled internally, confidential executive searches, or boards behind strict anti-bot walls are not fabricated; every audited company status is recorded explicitly in <code>fortune1000_receipts.csv</code>.</li>
      <li><strong>Row-level historical posting archives:</strong> The exported CSV and Atom files capture the current verified snapshot only. Multi-snapshot aggregate history is tracked in <code>data/history/*.json</code> and visualized on <a href="trends.html">Trends</a>.</li>
      <li><strong>Equity, RSUs &amp; bonus compensation:</strong> The <code>salary_min</code> and <code>salary_max</code> fields represent employer-disclosed annual base salary bounds only and exclude stock grants, sign-on bonuses, and variable incentives.</li>
    </ul>
    <p class="colophon">
      Signal Desk · Zero-CDN Static Build · Generated deterministically from <code>docs/exports/feed_manifest.json</code> and <code>STATE.json</code> ·
      <a href="exports/feed_manifest.json">feed_manifest.json</a> ·
      <a href="{_esc(repo_url)}" target="_blank" rel="noopener noreferrer">{_esc(GITHUB_OWNER)}/{_esc(REPO_NAME)} ↗</a>
    </p>
  </footer>
</main>
<div id="copy-status" class="sr-live" aria-live="polite"></div>

<script>
(function () {{
  var liveStatus = document.getElementById("copy-status");

  function fallbackCopy(text) {{
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try {{
      document.execCommand("copy");
    }} catch (err) {{
      /* ignore */
    }}
    document.body.removeChild(ta);
  }}

  function copyText(text, btn) {{
    var done = function () {{
      var orig = btn.getAttribute("data-label") || btn.textContent;
      btn.textContent = "Copied";
      btn.classList.add("copied");
      if (liveStatus) {{
        liveStatus.textContent = "Copied to clipboard.";
      }}
      window.setTimeout(function () {{
        btn.textContent = orig;
        btn.classList.remove("copied");
      }}, 1600);
    }};

    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(text).then(done, function () {{
        fallbackCopy(text);
        done();
      }});
    }} else {{
      fallbackCopy(text);
      done();
    }}
  }}

  var copyButtons = Array.prototype.slice.call(document.querySelectorAll(".copy-btn"));
  copyButtons.forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      var targetId = btn.getAttribute("data-copy-target");
      var text = "";
      if (targetId) {{
        var el = document.getElementById(targetId);
        text = el ? (el.textContent || "") : "";
      }} else {{
        text = btn.getAttribute("data-copy") || "";
      }}
      if (text) {{
        copyText(text, btn);
      }}
    }});
  }});

  var filterBtns = Array.prototype.slice.call(document.querySelectorAll("[data-schema-filter]"));
  var schemaRows = Array.prototype.slice.call(document.querySelectorAll("#schema-tbody tr"));
  filterBtns.forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      var chosen = btn.getAttribute("data-schema-filter") || "all";
      filterBtns.forEach(function (b) {{
        b.classList.toggle("active", b === btn);
      }});
      schemaRows.forEach(function (row) {{
        var ds = row.getAttribute("data-schema") || "";
        row.style.display = (chosen === "all" || ds === chosen) ? "" : "none";
      }});
    }});
  }});
}})();
</script>
</body>
</html>
"""


def build_open_data_page(
    manifest_path: Path = DEFAULT_MANIFEST,
    state_path: Path = DEFAULT_STATE,
    out_path: Path = DEFAULT_OUT,
) -> Path:
    ctx = load_open_data_context(manifest_path=manifest_path, state_path=state_path)
    html_doc = render_html(ctx)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc, encoding="utf-8", newline="\n")
    print(
        f"[OK] Built {out_path} ({len(html_doc.encode('utf-8')):,} bytes, "
        f"{len(ctx['feeds'])} artifacts)"
    )
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build the zero-CDN Signal Desk Open-Data & SHA-256 Reproducibility Hub."
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    build_open_data_page(
        manifest_path=args.manifest,
        state_path=args.state,
        out_path=args.out,
    )


if __name__ == "__main__":
    main()
