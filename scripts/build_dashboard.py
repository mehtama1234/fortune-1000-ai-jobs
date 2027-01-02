"""Build the self-contained, zero-CDN Fortune 1000 Live AI Hiring Dashboard (docs/index.html)."""
from __future__ import annotations

import html
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_PATH = REPO_ROOT / "data" / "fortune1000_analytics.json"
DB_PATH = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
TRENDS_PATH = REPO_ROOT / "data" / "trend_deltas.json"
AUDIT_PATH = REPO_ROOT / "data" / "ecosystem_audit.json"
SCORECARD_PATH = REPO_ROOT / "data" / "sector_scorecard.json"
MANIFEST_PATH = REPO_ROOT / "docs" / "exports" / "feed_manifest.json"
OUT_PATH = REPO_ROOT / "docs" / "index.html"

STATUS_LABELS: dict[str, str] = {
    "indexed": "Indexed (Hiring AI)",
    "zero_ai_roles": "Verified ATS (0 AI Roles)",
    "unsupported_ats": "Unsupported Legacy ATS",
    "blocked_antibot": "Anti-Bot / WAF Blocked",
    "no_public_ats_found": "Custom / Private Portal",
    "workday_maintenance": "Workday Maintenance",
    "http_error": "HTTP Error",
}

ATS_LABELS: dict[str, tuple[str, str]] = {
    "workday": ("Workday CXS", "verified"),
    "oracle_orc": ("Oracle Recruiting Cloud", "verified"),
    "smartrecruiters": ("SmartRecruiters", "verified"),
    "greenhouse": ("Greenhouse", "verified"),
    "lever": ("Lever", "verified"),
    "ashby": ("Ashby", "verified"),
    "successfactors": ("SAP SuccessFactors", "legacy"),
    "phenom": ("Phenom People", "legacy"),
    "icims": ("iCIMS", "legacy"),
    "taleo": ("Oracle Taleo", "legacy"),
    "unknown": ("Custom / Blocked / Unresolved", "other"),
}

PROVIDER_COLORS: dict[str, str] = {
    "workday": "#0f766e",
    "oracle_orc": "#0369a1",
    "smartrecruiters": "#1d4ed8",
    "greenhouse": "#15803d",
    "successfactors": "#b45309",
    "phenom": "#c2410c",
    "icims": "#a16207",
    "taleo": "#9a3412",
    "unknown": "#64748b",
}


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_int(n: int | None) -> str:
    if n is None:
        return "—"
    return f"{int(n):,}"


def _fmt_usd(n: int | None) -> str:
    if n is None:
        return "—"
    return f"${int(n):,}"


def _fmt_delta(n: int | None, *, usd: bool = False) -> str:
    if n is None:
        return "—"
    val = int(n)
    sign = "+" if val > 0 else ("-" if val < 0 else "")
    body = f"${abs(val):,}" if usd else f"{abs(val):,}"
    return f"{sign}{body}"


def _render_trend_and_integrity_section(
    trends: dict[str, Any] | None,
    audit: dict[str, Any] | None,
) -> str:
    # Left panel: Longitudinal Hiring Trend
    if not trends or not trends.get("series"):
        trend_body = '<p class="empty-note">No longitudinal snapshots recorded yet. Run <code>python scripts/record_snapshot.py</code>.</p>'
        trend_kicker = "Awaiting First Snapshot"
    else:
        mode = str(trends.get("mode") or "baseline_established")
        snap_count = int(trends.get("snapshot_count") or len(trends.get("series") or []))
        latest_date = str(trends.get("latest_date") or "")
        prev_date = trends.get("previous_date")
        series = trends.get("series") or []
        deltas = trends.get("deltas")

        if mode == "week_over_week" and isinstance(deltas, dict):
            trend_kicker = f"WoW Delta · {prev_date} → {latest_date} ({snap_count} Snapshots)"
            p_delta = deltas.get("postings_delta")
            c_delta = deltas.get("indexed_companies_delta")
            m_delta = deltas.get("median_usd_delta")

            def _delta_cls(v: int | None) -> str:
                if v is None or v == 0:
                    return ""
                return "delta-pos" if v > 0 else "delta-neg"

            movers_html_parts: list[str] = []
            for label, key in (
                ("Rising Stacks", "rising_stacks"),
                ("Rising Legacy Systems", "rising_legacy_systems"),
                ("Rising Compliance", "rising_compliance"),
            ):
                items = (deltas.get(key) or [])[:4]
                if items:
                    pills = " ".join(
                        f'<span class="badge">{_esc(it["name"])} (+{int(it["delta"])})</span>'
                        for it in items
                    )
                    movers_html_parts.append(f'<div class="mover-row"><strong>{label}:</strong> {pills}</div>')
            movers_block = "".join(movers_html_parts) or '<p class="empty-note">No upward tag shifts between latest two snapshots.</p>'

            delta_summary_html = f"""
            <div class="delta-grid">
              <div class="delta-card">
                <div class="kpi-label">Postings Delta</div>
                <div class="delta-val {_delta_cls(p_delta)}">{_esc(_fmt_delta(p_delta))}</div>
              </div>
              <div class="delta-card">
                <div class="kpi-label">Hiring Companies Delta</div>
                <div class="delta-val {_delta_cls(c_delta)}">{_esc(_fmt_delta(c_delta))}</div>
              </div>
              <div class="delta-card">
                <div class="kpi-label">Median USD Delta</div>
                <div class="delta-val {_delta_cls(m_delta)}">{_esc(_fmt_delta(m_delta, usd=True))}</div>
              </div>
            </div>
            {movers_block}
            """
        else:
            latest = series[-1]
            trend_kicker = f"Baseline Established · {latest_date} ({snap_count} Snapshot)"
            delta_summary_html = f"""
            <div class="delta-grid">
              <div class="delta-card">
                <div class="kpi-label">Baseline AI Postings</div>
                <div class="delta-val">{_fmt_int(latest.get("total_ai_postings"))}</div>
              </div>
              <div class="delta-card">
                <div class="kpi-label">Hiring Enterprises</div>
                <div class="delta-val">{_fmt_int(latest.get("companies_with_ai_postings"))}</div>
              </div>
              <div class="delta-card">
                <div class="kpi-label">Baseline Median USD</div>
                <div class="delta-val">{_fmt_usd(latest.get("median_midpoint_usd"))}</div>
              </div>
            </div>
            <p class="empty-note">
              Longitudinal baseline locked on <strong>{_esc(latest_date)}</strong>. Week-over-week posting, salary, stack,
              and compliance deltas populate automatically on the next weekly scheduled sweep.
            </p>
            """

        series_rows = "".join(
            f"<tr>"
            f'<td class="num">{_esc(pt.get("date"))}</td>'
            f'<td class="num">{_fmt_int(pt.get("total_companies_audited"))}</td>'
            f'<td class="num">{_fmt_int(pt.get("companies_with_verified_public_ats"))}</td>'
            f'<td class="num">{_fmt_int(pt.get("companies_with_ai_postings"))}</td>'
            f'<td class="num">{_fmt_int(pt.get("total_ai_postings"))}</td>'
            f'<td class="num">{_fmt_usd(pt.get("median_midpoint_usd"))}</td>'
            f"</tr>"
            for pt in series[-8:]
        )
        trend_body = f"""
        {delta_summary_html}
        <div class="table-wrap" style="margin-top:12px;">
          <table class="mini-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Audited</th>
                <th>Verified ATS</th>
                <th>Hiring AI</th>
                <th>Postings</th>
                <th>Median USD</th>
              </tr>
            </thead>
            <tbody>{series_rows}</tbody>
          </table>
        </div>
        """

    # Right panel: Ecosystem Integrity Receipt
    if not audit or not audit.get("checks"):
        audit_kicker = "Not Yet Audited"
        audit_body = '<p class="empty-note">No ecosystem audit receipt found. Run <code>python scripts/verify_ecosystem.py --local-only</code>.</p>'
    else:
        overall = str(audit.get("overall_status") or "fail").upper()
        overall_cls = "status-pass" if overall == "PASS" else "status-fail"
        mode_label = str(audit.get("mode") or "local_only")
        passed = int(audit.get("passed_checks") or 0)
        failed = int(audit.get("failed_checks") or 0)
        skipped = int(audit.get("skipped_checks") or 0)
        audit_date = str(audit.get("generated_at_utc") or "")[:19].replace("T", " ") + " UTC"
        audit_kicker = f"{mode_label} · {passed} pass / {failed} fail / {skipped} skip"

        check_items: list[str] = []
        for chk in audit.get("checks") or []:
            st = str(chk.get("status") or "fail").lower()
            st_cls = "status-pass" if st == "pass" else ("status-skip" if st == "skipped" else "status-fail")
            check_items.append(
                f"""
                <li class="audit-item">
                  <div class="audit-item-head">
                    <span class="bar-label">{_esc(chk.get("label") or chk.get("id"))}</span>
                    <span class="status-pill {st_cls}">{_esc(st.upper())}</span>
                  </div>
                  <div class="audit-item-detail">{_esc(chk.get("detail") or "")}</div>
                </li>
                """
            )
        audit_body = f"""
        <div class="audit-summary-row">
          <span class="status-pill {overall_cls}">INTEGRITY {overall}</span>
          <span class="bar-meta">Audited {_esc(audit_date)}</span>
        </div>
        <ul class="audit-list">{"".join(check_items)}</ul>
        """

    return f"""
    <div class="grid-2" aria-label="Longitudinal Enterprise Trend and Integrity Receipt">
      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Longitudinal Enterprise Trend</h2>
          <span class="panel-kicker">{_esc(trend_kicker)}</span>
        </div>
        {trend_body}
      </section>

      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Ecosystem Integrity Receipt</h2>
          <span class="panel-kicker">{_esc(audit_kicker)}</span>
        </div>
        {audit_body}
      </section>
    </div>
    """


def _safe_json_for_script(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _load_sqlite_payload(
    db_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, int], list[dict[str, Any]]]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        posting_rows = conn.execute(
            """
            SELECT
                rank,
                company_name,
                sector,
                industry,
                ats_provider,
                title,
                location,
                work_mode,
                posted_at,
                url,
                job_family,
                seniority,
                salary_min,
                salary_max,
                length(COALESCE(description_text, '')) AS jd_len
            FROM job_postings
            ORDER BY rank ASC, company_name ASC, title ASC
            """
        ).fetchall()

        postings: list[dict[str, Any]] = []
        for r in posting_rows:
            s_min = int(r["salary_min"]) if r["salary_min"] is not None else None
            s_max = int(r["salary_max"]) if r["salary_max"] is not None else None
            s_mid = (s_min + s_max) // 2 if (s_min and s_max) else (s_min or s_max)
            postings.append(
                {
                    "rank": int(r["rank"]),
                    "company": str(r["company_name"]),
                    "sector": str(r["sector"]),
                    "industry": str(r["industry"]),
                    "ats": str(r["ats_provider"]),
                    "title": str(r["title"]),
                    "location": str(r["location"] or ""),
                    "work_mode": str(r["work_mode"] or "Unspecified"),
                    "posted_at": str(r["posted_at"] or ""),
                    "url": str(r["url"] or ""),
                    "family": str(r["job_family"] or ""),
                    "seniority": str(r["seniority"] or ""),
                    "salary_min": s_min,
                    "salary_max": s_max,
                    "salary_mid": s_mid,
                    "jd_len": int(r["jd_len"] or 0),
                }
            )

        receipt_rows = conn.execute(
            """
            SELECT
                company_slug,
                rank,
                company_name,
                sector,
                industry,
                domain,
                ats_provider,
                status,
                ai_jobs_found,
                jds_fetched
            FROM company_receipts
            ORDER BY rank ASC, company_name ASC
            """
        ).fetchall()

        receipts: list[dict[str, Any]] = []
        receipt_statuses: dict[str, int] = {}
        for r in receipt_rows:
            st = str(r["status"] or "")
            receipt_statuses[st] = receipt_statuses.get(st, 0) + 1
            receipts.append(
                {
                    "slug": str(r["company_slug"] or ""),
                    "rank": int(r["rank"]),
                    "name": str(r["company_name"]),
                    "sector": str(r["sector"]),
                    "industry": str(r["industry"] or ""),
                    "domain": str(r["domain"] or ""),
                    "ats_provider": str(r["ats_provider"]),
                    "status": st,
                    "ai_jobs_found": int(r["ai_jobs_found"] or 0),
                    "jds_fetched": int(r["jds_fetched"] or 0),
                }
            )
    finally:
        conn.close()
    return postings, receipt_statuses, receipts


def _render_hbar_rows(
    items: list[tuple[str, int, str]],
    *,
    bar_class: str = "bar-fill-primary",
    total_denom: int | None = None,
) -> str:
    if not items:
        return '<p class="empty-note">No records in current snapshot.</p>'
    max_val = max((v for _, v, _ in items), default=1) or 1
    rows: list[str] = []
    for label, count, meta in items:
        pct_width = max(2.0, (count / max_val) * 100.0)
        share_str = f" ({count / total_denom * 100:.1f}%)" if total_denom else ""
        meta_html = f'<span class="bar-meta">{_esc(meta)}</span>' if meta else ""
        rows.append(
            f"""
            <div class="bar-row">
              <div class="bar-head">
                <span class="bar-label">{_esc(label)}</span>
                <span class="bar-value">{_fmt_int(count)}{_esc(share_str)}{meta_html}</span>
              </div>
              <div class="bar-track" role="presentation">
                <div class="bar-fill {bar_class}" style="width:{pct_width:.1f}%"></div>
              </div>
            </div>
            """
        )
    return "\n".join(rows)


def _render_ats_topology_svg(by_provider: dict[str, int], total: int) -> str:
    order = [
        "workday",
        "oracle_orc",
        "smartrecruiters",
        "greenhouse",
        "successfactors",
        "phenom",
        "icims",
        "taleo",
        "unknown",
    ]
    segments: list[tuple[str, int, str]] = []
    seen: set[str] = set()
    for key in order:
        if key in by_provider and by_provider[key] > 0:
            segments.append((key, by_provider[key], PROVIDER_COLORS.get(key, "#64748b")))
            seen.add(key)
    for key, val in by_provider.items():
        if key not in seen and val > 0:
            segments.append((key, val, PROVIDER_COLORS.get(key, "#64748b")))

    width = 1000.0
    x = 0.0
    rects: list[str] = []
    denom = max(total, 1)
    for key, val, color in segments:
        w = (val / denom) * width
        label = ATS_LABELS.get(key, (key, "other"))[0]
        rects.append(
            f'<rect x="{x:.2f}" y="0" width="{max(w, 1.5):.2f}" height="28" fill="{color}">'
            f"<title>{_esc(label)}: {val:,} ({val / denom * 100:.1f}%)</title></rect>"
        )
        x += w

    return (
        '<svg class="stacked-svg" viewBox="0 0 1000 28" preserveAspectRatio="none" '
        'role="img" aria-label="Fortune 1000 ATS provider distribution">'
        + "".join(rects)
        + "</svg>"
    )


def _render_outcome_funnel_svg(coverage: dict[str, Any]) -> str:
    total = max(int(coverage.get("total_companies_audited", 1000)), 1)
    parts = [
        ("Hiring AI (Verified ATS)", int(coverage.get("companies_with_ai_postings", 0)), "#0f766e"),
        ("Verified ATS (0 AI Roles)", int(coverage.get("companies_zero_ai_roles", 0)), "#0284c7"),
        ("Unsupported Legacy ATS", int(coverage.get("companies_unsupported_ats", 0)), "#b45309"),
        ("Anti-Bot / WAF Blocked", int(coverage.get("companies_blocked_antibot", 0)), "#b91c1c"),
        ("Custom / Private / Unresolved", int(coverage.get("companies_no_public_ats_found", 0)), "#64748b"),
    ]
    width = 1000.0
    x = 0.0
    rects: list[str] = []
    for label, val, color in parts:
        if val <= 0:
            continue
        w = (val / total) * width
        rects.append(
            f'<rect x="{x:.2f}" y="0" width="{max(w, 2.0):.2f}" height="32" fill="{color}">'
            f"<title>{_esc(label)}: {val:,} ({val / total * 100:.1f}%)</title></rect>"
        )
        x += w
    return (
        '<svg class="stacked-svg" viewBox="0 0 1000 32" preserveAspectRatio="none" '
        'role="img" aria-label="1,000-company audit receipt breakdown">'
        + "".join(rects)
        + "</svg>"
    )


def _render_salary_range_svg(salary_summary: dict[str, Any]) -> str:
    p25 = salary_summary.get("p25_midpoint_usd") or 0
    med = salary_summary.get("median_midpoint_usd") or 0
    p75 = salary_summary.get("p75_midpoint_usd") or 0
    if not med:
        return ""
    axis_min = 80000
    axis_max = 300000
    span = axis_max - axis_min

    def _x(v: int) -> float:
        clamped = max(axis_min, min(axis_max, v))
        return 40.0 + ((clamped - axis_min) / span) * 520.0

    x25, xm, x75 = _x(p25), _x(med), _x(p75)
    ticks = [100000, 150000, 200000, 250000, 300000]
    tick_svg = "".join(
        f'<line x1="{_x(t):.1f}" y1="48" x2="{_x(t):.1f}" y2="56" stroke="currentColor" stroke-opacity="0.35" />'
        f'<text x="{_x(t):.1f}" y="70" text-anchor="middle" font-size="11" fill="currentColor" opacity="0.65">${t // 1000}k</text>'
        for t in ticks
    )
    return f"""
    <svg class="salary-svg" viewBox="0 0 600 84" role="img" aria-label="Disclosed USD base salary IQR and median">
      <line x1="40" y1="36" x2="560" y2="36" stroke="currentColor" stroke-opacity="0.2" stroke-width="2" />
      <rect x="{x25:.1f}" y="22" width="{max(x75 - x25, 6.0):.1f}" height="28" rx="4" fill="#0f766e" fill-opacity="0.22" stroke="#0f766e" stroke-width="2" />
      <line x1="{xm:.1f}" y1="16" x2="{xm:.1f}" y2="54" stroke="#c2410c" stroke-width="3" />
      <circle cx="{xm:.1f}" cy="36" r="5" fill="#c2410c" />
      <text x="{x25:.1f}" y="14" text-anchor="middle" font-size="11" fill="currentColor" opacity="0.75">P25 {_fmt_usd(p25)}</text>
      <text x="{xm:.1f}" y="11" text-anchor="middle" font-size="12" font-weight="700" fill="#c2410c">Median {_fmt_usd(med)}</text>
      <text x="{x75:.1f}" y="14" text-anchor="end" font-size="11" fill="currentColor" opacity="0.75">P75 {_fmt_usd(p75)}</text>
      {tick_svg}
    </svg>
    """


def _tier_badge_class(tier: str) -> str:
    if tier == "High Signal":
        return "tier-high"
    if tier == "Emerging":
        return "tier-emerging"
    return "tier-opaque"


def _render_scorecard_section(scorecard: dict[str, Any] | None) -> tuple[str, str]:
    if not scorecard or not scorecard.get("sectors"):
        empty_html = """
        <section class="panel" aria-label="21-Sector Enterprise Opportunity Scorecard">
          <div class="panel-header">
            <h2 class="panel-title">21-Sector Enterprise Opportunity Scorecard</h2>
            <span class="panel-kicker">Awaiting Scorecard</span>
          </div>
          <p class="empty-note">No sector scorecard found. Run <code>python scripts/build_scorecard.py</code>.</p>
        </section>
        """
        return empty_html, "[]"

    rows = scorecard["sectors"]
    tiers = ["High Signal", "Emerging", "Opaque / Low Public ATS"]
    proofs = sorted({str(r.get("recommended_flagship_proof") or "") for r in rows if r.get("recommended_flagship_proof")})
    tier_opts = "".join(f'<option value="{_esc(t)}">{_esc(t)}</option>' for t in tiers)
    proof_opts = "".join(f'<option value="{_esc(p)}">{_esc(p)}</option>' for p in proofs)

    tier_counts = scorecard.get("tier_counts") or {}
    kicker = (
        f"{len(rows)} Sectors · "
        f"{int(tier_counts.get('High Signal', 0))} High Signal · "
        f"{int(tier_counts.get('Emerging', 0))} Emerging · "
        f"{int(tier_counts.get('Opaque / Low Public ATS', 0))} Opaque"
    )

    static_trs: list[str] = []
    for r in rows:
        stacks = ", ".join(r.get("top_cloud_stacks") or []) or "—"
        legacy = ", ".join(r.get("top_legacy_systems") or []) or "—"
        comp = ", ".join(r.get("top_compliance") or []) or "—"
        fam = str(r.get("top_job_family") or "—")
        tier = str(r.get("opportunity_tier") or "Opaque / Low Public ATS")
        proof = str(r.get("recommended_flagship_proof") or "vericite-rag")
        static_trs.append(
            "<tr>"
            f"<td><strong>{_esc(r.get('sector'))}</strong>"
            f'<span class="subline">{_esc(fam)}</span></td>'
            f'<td class="num">{_fmt_int(r.get("total_f1000_companies"))}</td>'
            f'<td class="num">{float(r.get("ats_openness_pct") or 0.0):.1f}%'
            f'<span class="subline">{_fmt_int(r.get("public_ats_verified_companies"))} verified</span></td>'
            f'<td class="num">{_fmt_int(r.get("ai_postings"))}'
            f'<span class="subline">{float(r.get("postings_per_verified_company") or 0.0):.2f} / co</span></td>'
            f'<td><div><strong>Stack:</strong> {_esc(stacks)}</div>'
            f'<span class="subline"><strong>Legacy:</strong> {_esc(legacy)} · <strong>Compliance:</strong> {_esc(comp)}</span></td>'
            f'<td><span class="tier-badge {_tier_badge_class(tier)}">{_esc(tier)}</span></td>'
            f'<td><span class="badge proof-badge">{_esc(proof)}</span></td>'
            "</tr>"
        )

    section_html = f"""
    <section class="panel" id="sectorScorecardPanel" aria-label="21-Sector Enterprise Opportunity Scorecard">
      <div class="panel-header">
        <h2 class="panel-title">21-Sector Enterprise Opportunity Scorecard</h2>
        <span class="panel-kicker" id="scorecardCounter">{_esc(kicker)}</span>
      </div>

      <div class="scorecard-controls">
        <input class="input" id="scSearchInput" type="search" placeholder="Search sector, stack, legacy ERP, compliance, or flagship proof..." aria-label="Search sector scorecard" />
        <select class="select" id="scTierFilter" aria-label="Filter by opportunity tier">
          <option value="">All Opportunity Tiers</option>
          {tier_opts}
        </select>
        <select class="select" id="scProofFilter" aria-label="Filter by recommended flagship proof">
          <option value="">All Flagship Proofs</option>
          {proof_opts}
        </select>
        <button class="btn" id="scResetBtn" type="button">Reset</button>
      </div>

      <div class="table-meta">
        <span>Deterministic mapping from Fortune 1000 sector ATS openness, live AI hiring density, and stack/compliance surface to flagship proof systems.</span>
        <span>Click any column header to sort</span>
      </div>

      <div class="table-wrap">
        <table id="scorecardTable">
          <thead>
            <tr>
              <th data-sc-sort="sector">Sector &amp; Dominant Family</th>
              <th data-sc-sort="total_f1000_companies">F1000</th>
              <th data-sc-sort="ats_openness_pct">ATS Openness</th>
              <th data-sc-sort="ai_postings">Live AI Postings</th>
              <th data-sc-sort="top_cloud_stacks">Dominant Stack / Legacy / Compliance</th>
              <th data-sc-sort="opportunity_tier">Opportunity Tier</th>
              <th data-sc-sort="recommended_flagship_proof">Recommended Proof</th>
            </tr>
          </thead>
          <tbody id="scorecardBody">{"".join(static_trs)}</tbody>
        </table>
      </div>
    </section>
    """
    return section_html, _safe_json_for_script(rows)


def _fmt_bytes(num_bytes: int | None) -> str:
    if num_bytes is None:
        return "—"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    return f"{num_bytes / 1024:.1f} KB"


def _render_open_data_bar(manifest: dict[str, Any] | None) -> str:
    by_name: dict[str, dict[str, Any]] = {}
    if manifest and isinstance(manifest.get("files"), list):
        for entry in manifest["files"]:
            fname = str(entry.get("filename") or "")
            if fname:
                by_name[fname] = entry

    rec_meta = by_name.get("fortune1000_receipts.csv") or {}
    post_meta = by_name.get("fortune1000_ai_postings.csv") or {}
    sum_meta = by_name.get("fortune1000_summary.json") or {}
    atom_meta = by_name.get("fortune1000_ai_jobs_feed.xml") or {}

    def _meta_line(meta: dict[str, Any], fallback_label: str) -> str:
        parts: list[str] = []
        if meta.get("row_count") is not None and meta.get("format") == "csv":
            parts.append(f"{int(meta['row_count']):,} rows")
        elif meta.get("row_count") is not None and meta.get("format") == "xml":
            parts.append(f"{int(meta['row_count']):,} entries")
        else:
            parts.append(fallback_label)
        if meta.get("bytes") is not None:
            parts.append(_fmt_bytes(int(meta["bytes"])))
        sha = str(meta.get("sha256") or "")
        if sha:
            parts.append(f"sha256:{sha[:10]}")
        return " · ".join(parts)

    schema_kicker = str((manifest or {}).get("schema") or "fortune1000.feeds.v1")
    cards = [
        (
            "exports/fortune1000_receipts.csv",
            "CSV",
            "1,000 Company Receipts",
            _meta_line(rec_meta, "1,000 rows"),
        ),
        (
            "exports/fortune1000_ai_postings.csv",
            "CSV",
            "Live AI Postings",
            _meta_line(post_meta, "Live postings"),
        ),
        (
            "exports/fortune1000_summary.json",
            "JSON",
            "Analytics & Scorecard API",
            _meta_line(sum_meta, "Summary JSON"),
        ),
        (
            "exports/fortune1000_ai_jobs_feed.xml",
            "ATOM RSS",
            "Live AI Jobs Atom 1.0 Feed",
            _meta_line(atom_meta, "Atom 1.0 entries"),
        ),
        (
            "exports/feed_manifest.json",
            "SHA-256",
            "Feed Checksum Manifest",
            f"{schema_kicker} · {len(by_name) or 4} verified feeds",
        ),
    ]

    card_html = "".join(
        f"""
        <a class="export-card" href="{_esc(href)}" download>
          <div class="export-card-head">
            <span class="export-title">{_esc(title)}</span>
            <span class="badge">{_esc(fmt)}</span>
          </div>
          <div class="export-meta">{_esc(meta_str)}</div>
        </a>
        """
        for href, fmt, title, meta_str in cards
    )

    return f"""
    <section class="panel open-data-bar" id="openDataDownloads" aria-label="Open Data Downloads">
      <div class="panel-header">
        <h2 class="panel-title">Open Data Downloads (CSV / JSON / Atom RSS / SHA-256 Manifest)</h2>
        <span class="panel-kicker">Public Static Feeds · {_esc(schema_kicker)}</span>
      </div>
      <div class="export-grid">
        {card_html}
      </div>
    </section>
    """


def _render_readiness_section(
    analytics: dict[str, Any],
    scorecard: dict[str, Any] | None,
) -> str:
    sectors = (scorecard or {}).get("sectors") or []
    sector_opts = "".join(
        f'<option value="{_esc(r.get("sector"))}">'
        f'{_esc(r.get("sector"))} ({int(r.get("ai_postings") or 0)} live AI roles)</option>'
        for r in sectors
    )

    cloud_skills = list((analytics.get("cloud_ai_stack_mentions") or {}).keys())
    legacy_skills = list((analytics.get("legacy_enterprise_mentions") or {}).keys())
    compliance_skills = list((analytics.get("compliance_mandate_mentions") or {}).keys())

    def _chips(skills: list[str], cat: str) -> str:
        return "".join(
            f'<label class="skill-chip">'
            f'<input type="checkbox" class="readiness-skill-cb" data-skill-cat="{cat}" value="{_esc(s)}" />'
            f"<span>{_esc(s)}</span>"
            f"</label>"
            for s in skills
        )

    return f"""
    <section class="panel readiness-panel" id="readiness" aria-label="Enterprise Readiness and Sector Fit Calculator">
      <div class="panel-header">
        <h2 class="panel-title">Enterprise Readiness &amp; Sector Fit Calculator</h2>
        <span class="panel-kicker">Interactive 21-Sector Deterministic Scorer</span>
      </div>

      <div class="readiness-top-bar">
        <div class="readiness-select-wrap">
          <label class="kpi-label" for="readinessSectorSelect">Target Fortune 1000 Sector (All 21 Sectors)</label>
          <select class="select" id="readinessSectorSelect" aria-label="Select target Fortune 1000 sector">
            {sector_opts}
          </select>
        </div>
        <div class="readiness-actions">
          <button class="btn" id="readinessLoadTargetBtn" type="button">Load Sector Target Stack</button>
          <button class="btn" id="readinessClearBtn" type="button">Clear Skills</button>
        </div>
      </div>

      <div class="readiness-skill-groups">
        <div class="skill-group">
          <div class="kpi-label">Cloud &amp; AI Infrastructure Stack (45% Weight)</div>
          <div class="skill-chips">{_chips(cloud_skills, "cloud")}</div>
        </div>
        <div class="skill-group">
          <div class="kpi-label">Legacy Enterprise &amp; ERP Integration (25% Weight)</div>
          <div class="skill-chips">{_chips(legacy_skills, "legacy")}</div>
        </div>
        <div class="skill-group">
          <div class="kpi-label">Compliance &amp; Governance Mandates (30% Weight)</div>
          <div class="skill-chips">{_chips(compliance_skills, "compliance")}</div>
        </div>
      </div>

      <div class="readiness-results-grid">
        <div class="readiness-card">
          <div class="readiness-score-head">
            <div>
              <div class="kpi-label">Sector Readiness Score</div>
              <div class="readiness-score-num" id="readinessScoreNum">0%</div>
            </div>
            <div class="readiness-badges">
              <span class="status-pill status-skip" id="readinessBandPill">Select Skills</span>
              <span class="tier-badge tier-high" id="readinessTierPill">High Signal</span>
            </div>
          </div>
          <div class="bar-track" style="height:10px;margin:8px 0 10px;" role="presentation">
            <div class="bar-fill bar-fill-primary" id="readinessScoreBar" style="width:0%"></div>
          </div>
          <div class="subline" id="readinessBasisNote"></div>

          <div class="readiness-proof-box" id="readinessProofCard">
            <div class="kpi-label">Recommended Flagship Proof Repo</div>
            <div class="readiness-proof-head">
              <span class="badge proof-badge" id="readinessProofBadge">—</span>
              <span class="subline" id="readinessFamilyNote" style="margin:0;"></span>
            </div>
            <p class="readiness-proof-desc" id="readinessProofDesc"></p>
          </div>

          <div class="readiness-gaps-box">
            <div class="gap-section">
              <div class="kpi-label">Required Compliance &amp; Legacy Gaps</div>
              <div class="gap-pills" id="readinessComplianceLegacyGaps"></div>
            </div>
            <div class="gap-section">
              <div class="kpi-label">Cloud &amp; AI Stack Gaps</div>
              <div class="gap-pills" id="readinessCloudGaps"></div>
            </div>
            <div class="gap-section">
              <div class="kpi-label">Matched Target Skills</div>
              <div class="gap-pills" id="readinessMatchedList"></div>
            </div>
          </div>
        </div>

        <div class="readiness-card">
          <div class="readiness-postings-head">
            <div>
              <div class="kpi-label">Live F1000 Postings in Selected Sector</div>
              <div class="readiness-postings-sub" id="readinessPostingsCount">0 live postings</div>
            </div>
            <button class="btn" id="readinessJumpBtn" type="button">Filter in Explorer ↓</button>
          </div>
          <div class="readiness-postings-list" id="readinessPostingsList"></div>
        </div>
      </div>
    </section>
    """


def _render_ats_lookup_section(receipts: list[dict[str, Any]]) -> str:
    ats_values = sorted({r["ats_provider"] for r in receipts if r.get("ats_provider")})
    status_values = sorted({r["status"] for r in receipts if r.get("status")})

    ats_opts = "".join(
        f'<option value="{_esc(a)}">{_esc(ATS_LABELS.get(a, (a, ""))[0])}</option>' for a in ats_values
    )
    status_opts = "".join(
        f'<option value="{_esc(s)}">{_esc(STATUS_LABELS.get(s, s))}</option>' for s in status_values
    )

    return f"""
    <section class="panel" id="atsLookupPanel" aria-label="All 1,000 Fortune 1000 Companies ATS Lookup">
      <div class="panel-header">
        <h2 class="panel-title">All 1,000 Fortune 1000 Companies ATS Lookup</h2>
        <span class="panel-kicker" id="lookupCounter">Showing 1–25 of {len(receipts):,} companies</span>
      </div>

      <div class="lookup-controls">
        <input class="input" id="lookupSearchInput" type="search" placeholder="Search company name, rank (#1–#1000), or sector..." aria-label="Search all 1,000 Fortune 1000 companies" />
        <select class="select" id="lookupAtsFilter" aria-label="Filter companies by ATS provider">
          <option value="">All ATS Providers</option>
          {ats_opts}
        </select>
        <select class="select" id="lookupStatusFilter" aria-label="Filter companies by audit status">
          <option value="">All Audit Statuses</option>
          {status_opts}
        </select>
        <select class="select" id="lookupPageSize" aria-label="Rows per page">
          <option value="25" selected>25 / page</option>
          <option value="50">50 / page</option>
          <option value="100">100 / page</option>
        </select>
        <button class="btn" id="lookupResetBtn" type="button">Reset</button>
      </div>

      <div class="table-meta">
        <span>Complete 1,000-company audit receipt index. Click any column header to sort; download full fields in <a href="exports/fortune1000_receipts.csv" download>fortune1000_receipts.csv</a>.</span>
        <div class="pager-controls">
          <button class="btn" id="lookupPrevBtn" type="button">Prev</button>
          <span class="pager-label" id="lookupPageInfo">Page 1 of 40</span>
          <button class="btn" id="lookupNextBtn" type="button">Next</button>
        </div>
      </div>

      <div class="table-wrap">
        <table id="atsLookupTable">
          <thead>
            <tr>
              <th data-lu-sort="rank">Rank</th>
              <th data-lu-sort="name">Company</th>
              <th data-lu-sort="sector">Sector</th>
              <th data-lu-sort="ats_provider">ATS Provider</th>
              <th data-lu-sort="status">Audit Status</th>
              <th data-lu-sort="ai_jobs_found">AI Roles</th>
              <th>Target Brief</th>
            </tr>
          </thead>
          <tbody id="lookupBody"></tbody>
        </table>
      </div>
    </section>
    """


def build_dashboard(
    analytics_path: Path = ANALYTICS_PATH,
    db_path: Path = DB_PATH,
    out_path: Path = OUT_PATH,
    trends_path: Path = TRENDS_PATH,
    audit_path: Path = AUDIT_PATH,
    scorecard_path: Path = SCORECARD_PATH,
    manifest_path: Path = MANIFEST_PATH,
) -> Path:
    analytics = json.loads(analytics_path.read_text(encoding="utf-8"))
    postings, receipt_statuses, receipts = _load_sqlite_payload(db_path)
    trends = json.loads(trends_path.read_text(encoding="utf-8")) if trends_path.is_file() else None
    audit = json.loads(audit_path.read_text(encoding="utf-8")) if audit_path.is_file() else None
    scorecard = json.loads(scorecard_path.read_text(encoding="utf-8")) if scorecard_path.is_file() else None
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else None

    cov = analytics["coverage"]
    total_audited = int(cov["total_companies_audited"])
    verified_ats = int(cov["companies_with_verified_public_ats"])
    hiring_ai = int(cov["companies_with_ai_postings"])
    zero_ai = int(cov["companies_zero_ai_roles"])
    total_postings = int(cov["total_ai_postings"])
    full_jds = int(cov["postings_with_full_jd"])
    blocked = int(cov["companies_blocked_antibot"])
    unsupported = int(cov["companies_unsupported_ats"])
    no_ats = int(cov["companies_no_public_ats_found"])

    sal = analytics.get("salary_summary", {})
    median_usd = sal.get("median_midpoint_usd")
    p25_usd = sal.get("p25_midpoint_usd")
    p75_usd = sal.get("p75_midpoint_usd")
    sal_n = int(sal.get("postings_with_salary", 0))
    sal_by_fam = sal.get("by_job_family_median_usd", {})

    generated_raw = analytics.get("generated_at_utc") or datetime.now(timezone.utc).isoformat()
    generated_date = generated_raw[:10]

    # ATS topology rows
    by_provider: dict[str, int] = analytics.get("by_ats_provider", {})
    ats_items: list[tuple[str, int, str]] = []
    for prov, cnt in by_provider.items():
        label, tier = ATS_LABELS.get(prov, (prov, "other"))
        tag = "Verified JSON API" if tier == "verified" else ("Legacy / Unsupported" if tier == "legacy" else "Custom / Blocked")
        ats_items.append((label, int(cnt), tag))

    # Job family rows with salary annotations
    family_items: list[tuple[str, int, str]] = []
    for fam, cnt in analytics.get("by_job_family", {}).items():
        fam_sal = sal_by_fam.get(fam)
        meta = f"Median {_fmt_usd(fam_sal['median_usd'])} (n={fam_sal['count']})" if fam_sal else ""
        family_items.append((fam, int(cnt), meta))

    # Cloud / AI stack rows
    cloud_items = [
        (k, int(v), f"{v / max(full_jds, 1) * 100:.0f}% of full JDs")
        for k, v in list(analytics.get("cloud_ai_stack_mentions", {}).items())[:14]
    ]

    # Legacy ERP rows
    legacy_items = [
        (k, int(v), "")
        for k, v in analytics.get("legacy_enterprise_mentions", {}).items()
    ]

    # Compliance mandate rows
    compliance_items = [
        (k, int(v), "")
        for k, v in analytics.get("compliance_mandate_mentions", {}).items()
    ]

    # Seniority rows
    seniority_items = [
        (k, int(v), "")
        for k, v in analytics.get("by_seniority", {}).items()
    ]

    # Top hiring F1000 companies (top 15)
    top_companies = analytics.get("top_hiring_companies", [])[:15]
    top_company_items = [
        (
            f"#{c['rank']} {c['company']}",
            int(c["ai_postings"]),
            f"{c['sector']} · {ATS_LABELS.get(c['ats_provider'], (c['ats_provider'], ''))[0]}",
        )
        for c in top_companies
    ]

    # Filter options for interactive table
    sectors = sorted({p["sector"] for p in postings if p["sector"]})
    ats_list = sorted({p["ats"] for p in postings if p["ats"]})
    families = sorted({p["family"] for p in postings if p["family"]})
    seniorities = sorted({p["seniority"] for p in postings if p["seniority"]})

    sector_opts = "".join(f'<option value="{_esc(s)}">{_esc(s)}</option>' for s in sectors)
    ats_opts = "".join(
        f'<option value="{_esc(a)}">{_esc(ATS_LABELS.get(a, (a, ""))[0])}</option>' for a in ats_list
    )
    family_opts = "".join(f'<option value="{_esc(f)}">{_esc(f)}</option>' for f in families)
    seniority_opts = "".join(f'<option value="{_esc(s)}">{_esc(s)}</option>' for s in seniorities)

    # Unsupported legacy breakdown
    legacy_breakdown = ", ".join(
        f"{by_provider.get(k, 0)} {ATS_LABELS[k][0]}"
        for k in ("successfactors", "phenom", "icims", "taleo")
        if by_provider.get(k, 0) > 0
    )

    postings_json = _safe_json_for_script(postings)
    receipts_json = _safe_json_for_script(receipts)
    ats_labels_json = _safe_json_for_script({k: v[0] for k, v in ATS_LABELS.items()})
    status_labels_json = _safe_json_for_script(STATUS_LABELS)
    scorecard_html, scorecard_json = _render_scorecard_section(scorecard)
    open_data_html = _render_open_data_bar(manifest)
    readiness_html = _render_readiness_section(analytics, scorecard)
    ats_lookup_html = _render_ats_lookup_section(receipts)

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Fortune 1000 Live AI Hiring Dashboard — Signal Desk Audit</title>
<meta name="description" content="Full-universe multi-ATS audit of all 1,000 Fortune 1000 companies tracking live AI job postings, cloud stacks, legacy ERP integration, compliance mandates, and disclosed base salaries." />
<link rel="alternate" type="application/atom+xml" title="Fortune 1000 Live AI Jobs Feed" href="exports/fortune1000_ai_jobs_feed.xml" />
<style>
  :root {{
    --bg: #f6f4ef;
    --surface: #ffffff;
    --surface-alt: #f0ede6;
    --ink: #14171f;
    --ink-muted: #525968;
    --border: #ddd8cc;
    --border-strong: #bdb6a7;
    --accent: #0f766e;
    --accent-soft: rgba(15, 118, 110, 0.12);
    --signal: #c2410c;
    --signal-soft: rgba(194, 65, 12, 0.12);
    --blue: #0369a1;
    --amber: #b45309;
    --danger: #b91c1c;
    --slate: #64748b;
    --shadow: 0 1px 2px rgba(20, 23, 31, 0.05), 0 6px 20px rgba(20, 23, 31, 0.04);
    --font-serif: Georgia, "Iowan Old Style", "Palatino Linotype", "Times New Roman", serif;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  }}

  [data-theme="dark"] {{
    --bg: #0c0f14;
    --surface: #141922;
    --surface-alt: #1b2230;
    --ink: #eceae4;
    --ink-muted: #98a2b3;
    --border: #252e3d;
    --border-strong: #374357;
    --accent: #2dd4bf;
    --accent-soft: rgba(45, 212, 191, 0.14);
    --signal: #fb923c;
    --signal-soft: rgba(251, 146, 60, 0.14);
    --blue: #38bdf8;
    --amber: #f59e0b;
    --danger: #f87171;
    --slate: #94a3b8;
    --shadow: 0 1px 2px rgba(0, 0, 0, 0.3), 0 8px 24px rgba(0, 0, 0, 0.28);
  }}

  * {{ box-sizing: border-box; }}

  html, body {{
    margin: 0;
    padding: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--font-sans);
    line-height: 1.5;
    -webkit-font-smoothing: antialiased;
  }}

  a {{ color: var(--accent); text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}

  .container {{
    max-width: 1340px;
    margin: 0 auto;
    padding: 24px 20px 64px;
  }}

  /* Masthead */
  .masthead {{
    border-top: 3px solid var(--ink);
    border-bottom: 1px solid var(--border-strong);
    padding: 18px 0 20px;
    margin-bottom: 24px;
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 16px;
  }}

  .eyebrow {{
    font-family: var(--font-mono);
    font-size: 11px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--signal);
    font-weight: 700;
    margin-bottom: 6px;
  }}

  .masthead h1 {{
    font-family: var(--font-serif);
    font-size: clamp(1.65rem, 3vw, 2.35rem);
    font-weight: 700;
    line-height: 1.15;
    margin: 0 0 8px;
    letter-spacing: -0.02em;
  }}

  .subtitle {{
    color: var(--ink-muted);
    font-size: 0.96rem;
    max-width: 780px;
    margin: 0;
  }}

  .masthead-controls {{
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }}

  .pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-family: var(--font-mono);
    font-size: 12px;
    padding: 6px 10px;
    border: 1px solid var(--border-strong);
    border-radius: 999px;
    background: var(--surface);
    color: var(--ink-muted);
  }}

  .pill-dot {{
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--accent);
  }}

  .btn {{
    display: inline-flex;
    align-items: center;
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    padding: 7px 12px;
    border-radius: 6px;
    border: 1px solid var(--border-strong);
    background: var(--surface);
    color: var(--ink);
    cursor: pointer;
    text-decoration: none;
    transition: border-color 0.15s ease, background 0.15s ease;
  }}

  .btn:hover {{
    border-color: var(--accent);
    background: var(--surface-alt);
    text-decoration: none;
  }}

  /* KPI Strip */
  .kpi-strip {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 24px;
  }}

  @media (max-width: 1020px) {{
    .kpi-strip {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .kpi-strip {{ grid-template-columns: 1fr; }}
  }}

  .kpi-card {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-top: 3px solid var(--accent);
    border-radius: 8px;
    padding: 16px 18px;
    box-shadow: var(--shadow);
  }}

  .kpi-card.kpi-signal {{ border-top-color: var(--signal); }}
  .kpi-card.kpi-blue {{ border-top-color: var(--blue); }}

  .kpi-label {{
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    margin-bottom: 6px;
  }}

  .kpi-value {{
    font-family: var(--font-serif);
    font-size: 2rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.1;
    margin-bottom: 6px;
  }}

  .kpi-sub {{
    font-size: 12px;
    color: var(--ink-muted);
  }}

  /* Section Grid */
  .grid-2 {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
    margin-bottom: 20px;
  }}

  .grid-3 {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 18px;
    margin-bottom: 20px;
  }}

  @media (max-width: 980px) {{
    .grid-2, .grid-3 {{ grid-template-columns: 1fr; }}
  }}

  .panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 20px 22px;
    box-shadow: var(--shadow);
    margin-bottom: 20px;
  }}

  .grid-2 .panel, .grid-3 .panel {{
    margin-bottom: 0;
  }}

  .panel-header {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 12px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 10px;
    margin-bottom: 16px;
  }}

  .panel-title {{
    font-family: var(--font-serif);
    font-size: 1.15rem;
    font-weight: 700;
    margin: 0;
  }}

  .panel-kicker {{
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
  }}

  /* Pure CSS / SVG Bars */
  .stacked-svg {{
    width: 100%;
    height: 28px;
    border-radius: 5px;
    overflow: hidden;
    display: block;
    margin-bottom: 14px;
    border: 1px solid var(--border);
  }}

  .salary-svg {{
    width: 100%;
    height: auto;
    display: block;
    margin-top: 8px;
  }}

  .bar-row {{
    margin-bottom: 11px;
  }}

  .bar-row:last-child {{ margin-bottom: 0; }}

  .bar-head {{
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    gap: 10px;
    font-size: 13px;
    margin-bottom: 4px;
  }}

  .bar-label {{
    font-weight: 600;
    color: var(--ink);
  }}

  .bar-value {{
    font-family: var(--font-mono);
    font-size: 12px;
    font-variant-numeric: tabular-nums;
    color: var(--ink);
    white-space: nowrap;
  }}

  .bar-meta {{
    color: var(--ink-muted);
    font-family: var(--font-sans);
    font-size: 11.5px;
    margin-left: 6px;
  }}

  .bar-track {{
    height: 8px;
    background: var(--surface-alt);
    border-radius: 4px;
    overflow: hidden;
  }}

  .bar-fill {{
    height: 100%;
    border-radius: 4px;
  }}

  .bar-fill-primary {{ background: var(--accent); }}
  .bar-fill-signal {{ background: var(--signal); }}
  .bar-fill-blue {{ background: var(--blue); }}
  .bar-fill-amber {{ background: var(--amber); }}
  .bar-fill-slate {{ background: var(--slate); }}

  /* Negative Evidence Panel */
  .neg-panel {{
    border-left: 4px solid var(--signal);
  }}

  .neg-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
    margin: 14px 0 16px;
  }}

  @media (max-width: 900px) {{
    .neg-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 520px) {{
    .neg-grid {{ grid-template-columns: 1fr; }}
  }}

  .neg-stat {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px 14px;
  }}

  .neg-stat-num {{
    font-family: var(--font-serif);
    font-size: 1.45rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }}

  .neg-stat-label {{
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    color: var(--ink-muted);
    margin-top: 2px;
  }}

  .neg-stat-desc {{
    font-size: 12px;
    color: var(--ink-muted);
    margin-top: 5px;
    line-height: 1.4;
  }}

  .ethics-note {{
    font-size: 13px;
    color: var(--ink-muted);
    border-top: 1px solid var(--border);
    padding-top: 12px;
    margin: 0;
  }}

  /* Interactive Table */
  .controls-bar {{
    display: grid;
    grid-template-columns: 2fr repeat(4, 1fr) auto;
    gap: 10px;
    margin-bottom: 14px;
    align-items: center;
  }}

  @media (max-width: 1080px) {{
    .controls-bar {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 580px) {{
    .controls-bar {{ grid-template-columns: 1fr; }}
  }}

  .input, .select {{
    width: 100%;
    padding: 8px 10px;
    font-size: 13px;
    font-family: var(--font-sans);
    background: var(--bg);
    color: var(--ink);
    border: 1px solid var(--border-strong);
    border-radius: 6px;
  }}

  .input:focus, .select:focus {{
    outline: 2px solid var(--accent);
    outline-offset: -1px;
  }}

  .table-meta {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    margin-bottom: 10px;
    font-size: 12.5px;
    color: var(--ink-muted);
  }}

  .checkbox-group {{
    display: flex;
    align-items: center;
    gap: 14px;
    flex-wrap: wrap;
  }}

  .checkbox-group label {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    cursor: pointer;
    font-size: 12.5px;
    color: var(--ink);
  }}

  .table-wrap {{
    overflow-x: auto;
    border: 1px solid var(--border);
    border-radius: 6px;
  }}

  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
  }}

  thead th {{
    text-align: left;
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
    background: var(--surface-alt);
    padding: 10px 12px;
    border-bottom: 1px solid var(--border-strong);
    white-space: nowrap;
    cursor: pointer;
    user-select: none;
  }}

  thead th:hover {{ color: var(--ink); }}

  tbody td {{
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
  }}

  tbody tr:hover {{ background: var(--surface-alt); }}

  .num {{
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  .badge {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 2px 7px;
    border-radius: 4px;
    background: var(--accent-soft);
    color: var(--accent);
    white-space: nowrap;
  }}

  .badge-signal {{
    background: var(--signal-soft);
    color: var(--signal);
  }}

  .subline {{
    display: block;
    font-size: 11.5px;
    color: var(--ink-muted);
    margin-top: 2px;
  }}

  .empty-note {{
    color: var(--ink-muted);
    font-size: 13px;
    margin: 8px 0;
  }}

  /* Longitudinal Trend & Ecosystem Integrity */
  .delta-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 12px;
  }}

  @media (max-width: 600px) {{
    .delta-grid {{ grid-template-columns: 1fr; }}
  }}

  .delta-card {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
  }}

  .delta-val {{
    font-family: var(--font-serif);
    font-size: 1.35rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }}

  .delta-pos {{ color: var(--accent); }}
  .delta-neg {{ color: var(--danger); }}

  .mover-row {{
    font-size: 12.5px;
    margin: 6px 0;
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
  }}

  .mini-table th, .mini-table td {{
    padding: 7px 10px;
    font-size: 12px;
  }}

  .mini-table thead th {{
    cursor: default;
  }}

  .audit-summary-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 12px;
  }}

  .audit-list {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}

  .audit-item {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 9px 12px;
  }}

  .audit-item-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    font-size: 13px;
  }}

  .audit-item-detail {{
    font-family: var(--font-mono);
    font-size: 11.5px;
    color: var(--ink-muted);
    margin-top: 3px;
  }}

  .status-pill {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.05em;
    padding: 2px 8px;
    border-radius: 999px;
  }}

  .status-pass {{ background: var(--accent-soft); color: var(--accent); }}
  .status-fail {{ background: rgba(185, 28, 28, 0.14); color: var(--danger); }}
  .status-skip {{ background: var(--surface); color: var(--ink-muted); border: 1px solid var(--border-strong); }}

  /* 21-Sector Enterprise Opportunity Scorecard */
  .scorecard-controls {{
    display: grid;
    grid-template-columns: 2fr 1fr 1fr auto;
    gap: 10px;
    margin-bottom: 14px;
    align-items: center;
  }}

  @media (max-width: 920px) {{
    .scorecard-controls {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .scorecard-controls {{ grid-template-columns: 1fr; }}
  }}

  .tier-badge {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 700;
    padding: 3px 8px;
    border-radius: 999px;
    white-space: nowrap;
  }}

  .tier-high {{
    background: var(--accent-soft);
    color: var(--accent);
  }}

  .tier-emerging {{
    background: var(--signal-soft);
    color: var(--signal);
  }}

  .tier-opaque {{
    background: var(--surface-alt);
    color: var(--ink-muted);
    border: 1px solid var(--border-strong);
  }}

  .proof-badge {{
    font-weight: 600;
  }}

  /* Open Data Downloads Bar */
  .open-data-bar {{
    border-left: 4px solid var(--accent);
  }}

  .export-grid {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 12px;
  }}

  @media (max-width: 1120px) {{
    .export-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .export-grid {{ grid-template-columns: 1fr; }}
  }}

  /* Enterprise Readiness & Sector Fit Calculator */
  .readiness-panel {{
    border-top: 3px solid var(--signal);
  }}

  .readiness-top-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 16px;
  }}

  .readiness-select-wrap {{
    flex: 1 1 320px;
    max-width: 520px;
  }}

  .readiness-actions {{
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }}

  .readiness-skill-groups {{
    display: grid;
    grid-template-columns: 1.4fr 1fr 1fr;
    gap: 14px;
    margin-bottom: 18px;
  }}

  @media (max-width: 980px) {{
    .readiness-skill-groups {{ grid-template-columns: 1fr; }}
  }}

  .skill-group {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px 14px;
  }}

  .skill-chips {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 8px;
  }}

  .skill-chip {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 9px;
    border-radius: 999px;
    border: 1px solid var(--border-strong);
    background: var(--surface);
    font-size: 12px;
    color: var(--ink);
    cursor: pointer;
    user-select: none;
    transition: border-color 0.12s ease, background 0.12s ease;
  }}

  .skill-chip:hover {{
    border-color: var(--accent);
  }}

  .skill-chip input {{
    margin: 0;
    accent-color: var(--accent);
  }}

  .skill-chip.is-checked {{
    border-color: var(--accent);
    background: var(--accent-soft);
    color: var(--accent);
    font-weight: 600;
  }}

  .readiness-results-grid {{
    display: grid;
    grid-template-columns: 1.1fr 1fr;
    gap: 16px;
  }}

  @media (max-width: 980px) {{
    .readiness-results-grid {{ grid-template-columns: 1fr; }}
  }}

  .readiness-card {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 16px;
  }}

  .readiness-score-head {{
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
  }}

  .readiness-score-num {{
    font-family: var(--font-serif);
    font-size: 2.25rem;
    font-weight: 700;
    line-height: 1.05;
    font-variant-numeric: tabular-nums;
  }}

  .readiness-badges {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    justify-content: flex-end;
  }}

  .readiness-proof-box {{
    margin-top: 14px;
    padding: 12px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-left: 3px solid var(--accent);
    border-radius: 6px;
  }}

  .readiness-proof-head {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 4px;
  }}

  .readiness-proof-desc {{
    margin: 6px 0 0;
    font-size: 12.5px;
    color: var(--ink-muted);
    line-height: 1.45;
  }}

  .readiness-gaps-box {{
    margin-top: 14px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}

  .gap-pills {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 4px;
  }}

  .gap-pill {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 2px 8px;
    border-radius: 4px;
  }}

  .gap-pill-alert {{
    background: var(--signal-soft);
    color: var(--signal);
  }}

  .gap-pill-cloud {{
    background: rgba(3, 105, 161, 0.13);
    color: var(--blue);
  }}

  .gap-pill-match {{
    background: var(--accent-soft);
    color: var(--accent);
  }}

  .readiness-postings-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 12px;
  }}

  .readiness-postings-sub {{
    font-family: var(--font-serif);
    font-size: 1.05rem;
    font-weight: 700;
  }}

  .readiness-postings-list {{
    display: flex;
    flex-direction: column;
    gap: 8px;
  }}

  .readiness-posting-item {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
  }}

  .readiness-posting-title {{
    font-weight: 600;
    font-size: 13px;
    margin-bottom: 3px;
  }}

  .readiness-posting-meta {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    align-items: center;
    font-size: 11.5px;
    color: var(--ink-muted);
  }}

  .export-card {{
    display: block;
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px 14px;
    color: var(--ink);
    text-decoration: none;
    transition: border-color 0.15s ease, transform 0.12s ease;
  }}

  .export-card:hover {{
    border-color: var(--accent);
    text-decoration: none;
    transform: translateY(-1px);
  }}

  .export-card-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 6px;
  }}

  .export-title {{
    font-weight: 600;
    font-size: 13px;
    color: var(--ink);
  }}

  .export-meta {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
    word-break: break-word;
  }}

  /* All 1,000 Companies ATS Lookup */
  .lookup-controls {{
    display: grid;
    grid-template-columns: 2fr 1fr 1fr 0.7fr auto;
    gap: 10px;
    margin-bottom: 14px;
    align-items: center;
  }}

  @media (max-width: 1020px) {{
    .lookup-controls {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .lookup-controls {{ grid-template-columns: 1fr; }}
  }}

  .pager-controls {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
  }}

  .pager-label {{
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--ink-muted);
    min-width: 96px;
    text-align: center;
  }}

  .btn:disabled {{
    opacity: 0.45;
    cursor: not-allowed;
  }}

  .status-indexed {{ background: var(--accent-soft); color: var(--accent); }}
  .status-zero {{ background: rgba(3, 105, 161, 0.13); color: var(--blue); }}
  .status-legacy {{ background: rgba(180, 83, 9, 0.14); color: var(--amber); }}
  .status-blocked {{ background: rgba(185, 28, 28, 0.14); color: var(--danger); }}
  .status-other {{ background: var(--surface-alt); color: var(--ink-muted); border: 1px solid var(--border-strong); }}

  .btn-brief {{
    padding: 4px 10px;
    font-size: 11.5px;
    font-family: var(--font-mono);
    border-color: var(--accent);
    color: var(--accent);
    background: var(--accent-soft);
  }}
  .btn-brief:hover {{
    background: var(--accent);
    color: #ffffff;
  }}

  /* 1-Page Enterprise Target Brief Modal */
  .brief-modal-backdrop {{
    position: fixed;
    inset: 0;
    z-index: 1000;
    background: rgba(12, 15, 20, 0.62);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
  }}
  .brief-modal-backdrop[hidden] {{
    display: none;
  }}
  .brief-modal {{
    background: var(--surface);
    color: var(--ink);
    border: 1px solid var(--border-strong);
    border-radius: 10px;
    box-shadow: var(--shadow);
    width: 100%;
    max-width: 820px;
    max-height: 88vh;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }}
  .brief-modal-head {{
    padding: 18px 22px 14px;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 14px;
    background: var(--surface-alt);
  }}
  .brief-modal-kicker {{
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--accent);
    margin-bottom: 4px;
  }}
  .brief-modal-title {{
    margin: 0;
    font-family: var(--font-serif);
    font-size: 1.45rem;
    line-height: 1.2;
  }}
  .brief-modal-sub {{
    margin: 4px 0 0;
    font-size: 12.5px;
    color: var(--ink-muted);
    font-family: var(--font-mono);
  }}
  .brief-modal-actions {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-shrink: 0;
  }}
  .brief-modal-body {{
    padding: 18px 22px 22px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 16px;
  }}
  .brief-meta-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
  }}
  @media (max-width: 720px) {{
    .brief-meta-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
    .brief-modal-head {{ flex-direction: column; }}
  }}
  .brief-meta-card {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 10px 12px;
  }}
  .brief-meta-val {{
    margin-top: 4px;
    font-size: 13px;
    font-weight: 600;
  }}
  .brief-section {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 12px 14px;
  }}
  .brief-section-title {{
    margin: 0 0 8px;
    font-size: 12px;
    font-family: var(--font-mono);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
  }}
  .brief-angles {{
    margin: 0;
    padding-left: 18px;
    display: flex;
    flex-direction: column;
    gap: 8px;
    font-size: 13px;
    line-height: 1.5;
  }}
  .brief-postings-list {{
    display: flex;
    flex-direction: column;
    gap: 8px;
    max-height: 220px;
    overflow-y: auto;
  }}
  .brief-posting-item {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 9px 11px;
  }}
  .brief-modal-foot {{
    padding: 12px 22px;
    border-top: 1px solid var(--border);
    background: var(--surface-alt);
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    font-size: 11.5px;
    font-family: var(--font-mono);
    color: var(--ink-muted);
  }}

  .footer {{
    margin-top: 32px;
    padding-top: 16px;
    border-top: 1px solid var(--border-strong);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 12px;
    font-size: 12px;
    color: var(--ink-muted);
    font-family: var(--font-mono);
  }}
</style>
</head>
<body>
  <div class="container">
    <header class="masthead">
      <div>
        <div class="eyebrow">Signal Desk · Fortune 1000 Multi-ATS Audit</div>
        <h1>Fortune 1000 Live AI Hiring Dashboard</h1>
        <p class="subtitle">
          Deterministic, receipt-backed audit of all 1,000 Fortune 1000 enterprises across public JSON ATS endpoints
          (Workday CXS, Oracle Recruiting Cloud, Greenhouse, Lever, Ashby, SmartRecruiters). Zero external CDNs;
          every blind spot is accounted for alongside active hiring.
        </p>
      </div>
      <div class="masthead-controls">
        <span class="pill"><span class="pill-dot"></span>Snapshot {_esc(generated_date)} UTC</span>
        <a class="btn" href="briefing.html">Executive Briefing</a>
        <a class="btn" href="target-briefs.html">Target Briefs</a>
        <a class="btn" href="sectors.html">Sector Matrix</a>
        <a class="btn" href="company-lookup.html">1,000-Company Lookup</a>
        <a class="btn" href="trends.html">Trends</a>
        <a class="btn" href="open-data.html">Open Data</a>
        <a class="btn" href="roles.html">Role Explorer</a>
        <button class="btn" id="themeToggle" type="button" aria-label="Toggle light or dark theme">Dark Mode</button>
      </div>
    </header>

    <section class="kpi-strip" aria-label="Headline Audit Metrics">
      <div class="kpi-card">
        <div class="kpi-label">Companies Audited</div>
        <div class="kpi-value">{_fmt_int(total_audited)}</div>
        <div class="kpi-sub">100% receipt coverage in SQLite</div>
      </div>
      <div class="kpi-card kpi-blue">
        <div class="kpi-label">Verified Public ATS</div>
        <div class="kpi-value">{_fmt_int(verified_ats)}</div>
        <div class="kpi-sub">{_fmt_int(hiring_ai)} hiring AI · {_fmt_int(zero_ai)} with 0 AI roles</div>
      </div>
      <div class="kpi-card kpi-signal">
        <div class="kpi-label">Live AI Postings</div>
        <div class="kpi-value">{_fmt_int(total_postings)}</div>
        <div class="kpi-sub">Deduplicated across {_fmt_int(hiring_ai)} enterprises</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Full JDs Parsed</div>
        <div class="kpi-value">{_fmt_int(full_jds)}</div>
        <div class="kpi-sub">{full_jds / max(total_postings, 1) * 100:.1f}% with full description text</div>
      </div>
      <div class="kpi-card kpi-signal">
        <div class="kpi-label">Median USD Base</div>
        <div class="kpi-value">{_fmt_usd(median_usd)}</div>
        <div class="kpi-sub">n = {sal_n} · IQR {_fmt_usd(p25_usd)}–{_fmt_usd(p75_usd)}</div>
      </div>
    </section>

    {open_data_html}

    <div class="grid-2">
      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">ATS Provider Topology (1,000 Companies)</h2>
          <span class="panel-kicker">Receipt-Backed</span>
        </div>
        {_render_ats_topology_svg(by_provider, total_audited)}
        {_render_hbar_rows(ats_items, bar_class="bar-fill-blue", total_denom=total_audited)}
      </section>

      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">AI Job Families &amp; Disclosed Base Median</h2>
          <span class="panel-kicker">{_fmt_int(total_postings)} Postings</span>
        </div>
        {_render_hbar_rows(family_items, bar_class="bar-fill-primary", total_denom=total_postings)}
        {_render_salary_range_svg(sal)}
      </section>
    </div>

    <div class="grid-2">
      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Top Hiring Fortune 1000 Enterprises</h2>
          <span class="panel-kicker">Top {len(top_company_items)} by Open AI Roles</span>
        </div>
        {_render_hbar_rows(top_company_items, bar_class="bar-fill-signal")}
      </section>

      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Cloud &amp; AI Infrastructure Stack Mentions</h2>
          <span class="panel-kicker">{_fmt_int(full_jds)} Full JDs</span>
        </div>
        {_render_hbar_rows(cloud_items, bar_class="bar-fill-primary")}
      </section>
    </div>

    <div class="grid-3">
      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Legacy Enterprise &amp; ERP Systems</h2>
          <span class="panel-kicker">Integration Surface</span>
        </div>
        {_render_hbar_rows(legacy_items, bar_class="bar-fill-amber")}
      </section>

      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Compliance &amp; Governance Mandates</h2>
          <span class="panel-kicker">Regulatory Surface</span>
        </div>
        {_render_hbar_rows(compliance_items, bar_class="bar-fill-signal")}
      </section>

      <section class="panel">
        <div class="panel-header">
          <h2 class="panel-title">Seniority Distribution</h2>
          <span class="panel-kicker">{_fmt_int(total_postings)} Roles</span>
        </div>
        {_render_hbar_rows(seniority_items, bar_class="bar-fill-slate", total_denom=total_postings)}
      </section>
    </div>

    <section class="panel neg-panel" aria-label="Negative Evidence and Audit Blind Spots">
      <div class="panel-header">
        <h2 class="panel-title">Negative Evidence &amp; Coverage Boundaries</h2>
        <span class="panel-kicker">Honest Accounting of All 1,000 Companies</span>
      </div>
      {_render_outcome_funnel_svg(cov)}
      <div class="neg-grid">
        <div class="neg-stat">
          <div class="neg-stat-num">{_fmt_int(no_ats)}</div>
          <div class="neg-stat-label">Custom / Private Portals ({no_ats / max(total_audited, 1) * 100:.1f}%)</div>
          <div class="neg-stat-desc">In-house career apps, acquired subsidiaries, or domains without a public JSON ATS feed.</div>
        </div>
        <div class="neg-stat">
          <div class="neg-stat-num">{_fmt_int(blocked)}</div>
          <div class="neg-stat-label">Anti-Bot / WAF Blocked ({blocked / max(total_audited, 1) * 100:.1f}%)</div>
          <div class="neg-stat-desc">HTTP 403/503, Cloudflare, or Akamai challenges logged faithfully with zero bypass attempts.</div>
        </div>
        <div class="neg-stat">
          <div class="neg-stat-num">{_fmt_int(unsupported)}</div>
          <div class="neg-stat-label">Unsupported Legacy ATS ({unsupported / max(total_audited, 1) * 100:.1f}%)</div>
          <div class="neg-stat-desc">HTML-only or JS-gated legacy suites ({_esc(legacy_breakdown)}).</div>
        </div>
        <div class="neg-stat">
          <div class="neg-stat-num">{_fmt_int(zero_ai)}</div>
          <div class="neg-stat-label">Verified ATS, 0 AI Roles ({zero_ai / max(total_audited, 1) * 100:.1f}%)</div>
          <div class="neg-stat-desc">Public JSON ATS endpoint verified live, with zero open AI/ML/LLM requisitions at audit time.</div>
        </div>
      </div>
      <p class="ethics-note">
        <strong>Methodological note:</strong> Public JSON ATS counts represent a verified lower bound on Fortune 1000 AI hiring,
        not a census of hidden or WAF-gated job boards. Every HTTP 403, 429, 503, or CAPTCHA interstitial is respected and recorded
        verbatim in <code>data/fortune1000_jobs.sqlite</code> (statuses: {_esc(", ".join(f"{k}={v}" for k, v in sorted(receipt_statuses.items())))}).
      </p>
    </section>

    {_render_trend_and_integrity_section(trends, audit)}

    {scorecard_html}

    {readiness_html}

    <section class="panel" aria-label="Live Fortune 1000 AI Job Postings Explorer">
      <div class="panel-header">
        <h2 class="panel-title">Live Fortune 1000 AI Postings Explorer</h2>
        <span class="panel-kicker" id="rowCounter">Showing {len(postings)} of {len(postings)} postings</span>
      </div>

      <div class="controls-bar">
        <input class="input" id="searchInput" type="search" placeholder="Search title, company, location, sector, or family..." aria-label="Search postings" />
        <select class="select" id="sectorFilter" aria-label="Filter by sector">
          <option value="">All Sectors</option>
          {sector_opts}
        </select>
        <select class="select" id="atsFilter" aria-label="Filter by ATS provider">
          <option value="">All ATS Providers</option>
          {ats_opts}
        </select>
        <select class="select" id="familyFilter" aria-label="Filter by job family">
          <option value="">All Job Families</option>
          {family_opts}
        </select>
        <select class="select" id="seniorityFilter" aria-label="Filter by seniority">
          <option value="">All Seniorities</option>
          {seniority_opts}
        </select>
        <button class="btn" id="resetBtn" type="button">Reset</button>
      </div>

      <div class="table-meta">
        <div class="checkbox-group">
          <label><input type="checkbox" id="onlySalary" /> Disclosed salary only</label>
          <label><input type="checkbox" id="onlyFullJd" /> Full JD (&ge;120 chars) only</label>
        </div>
        <span>Click any column header to sort</span>
      </div>

      <div class="table-wrap">
        <table id="postingsTable">
          <thead>
            <tr>
              <th data-sort="rank">Rank</th>
              <th data-sort="company">Company</th>
              <th data-sort="sector">Sector</th>
              <th data-sort="title">Role Title &amp; Location</th>
              <th data-sort="ats">ATS</th>
              <th data-sort="family">Job Family</th>
              <th data-sort="seniority">Seniority</th>
              <th data-sort="salary_mid">Base USD</th>
              <th data-sort="jd_len">JD Len</th>
            </tr>
          </thead>
          <tbody id="postingsBody"></tbody>
        </table>
      </div>
    </section>

    {ats_lookup_html}

    <footer class="footer">
      <span>fortune-1000-ai-jobs · Zero-CDN Static Build</span>
      <span>Data: fortune1000_analytics.json + fortune1000_jobs.sqlite · Generated {_esc(generated_raw)}</span>
    </footer>
  </div>

  <div class="brief-modal-backdrop" id="companyBriefModal" role="dialog" aria-modal="true" aria-labelledby="briefModalTitle" hidden>
    <div class="brief-modal">
      <div class="brief-modal-head">
        <div>
          <div class="brief-modal-kicker" id="briefModalKicker">1-Page Enterprise Target Brief</div>
          <h2 class="brief-modal-title" id="briefModalTitle">Company Target Brief</h2>
          <p class="brief-modal-sub" id="briefModalSub"></p>
        </div>
        <div class="brief-modal-actions">
          <button class="btn btn-brief" id="briefDownloadBtn" type="button">Download Brief (.md)</button>
          <button class="btn" id="briefCloseBtn" type="button" aria-label="Close company brief">Close</button>
        </div>
      </div>
      <div class="brief-modal-body">
        <div class="brief-meta-grid">
          <div class="brief-meta-card">
            <div class="kpi-label">ATS Provider</div>
            <div class="brief-meta-val" id="briefAtsVal">—</div>
          </div>
          <div class="brief-meta-card">
            <div class="kpi-label">Audit Status</div>
            <div class="brief-meta-val" id="briefStatusVal">—</div>
          </div>
          <div class="brief-meta-card">
            <div class="kpi-label">Sector Tier</div>
            <div class="brief-meta-val" id="briefTierVal">—</div>
          </div>
          <div class="brief-meta-card">
            <div class="kpi-label">Live AI Roles</div>
            <div class="brief-meta-val" id="briefJobsVal">0</div>
          </div>
        </div>

        <div class="brief-section">
          <h3 class="brief-section-title">Recommended Flagship Proof Repo</h3>
          <div class="readiness-proof-head">
            <span class="badge proof-badge" id="briefProofBadge">—</span>
            <span class="subline" id="briefSectorMeta" style="margin:0;"></span>
          </div>
          <p class="readiness-proof-desc" id="briefProofDesc"></p>
        </div>

        <div class="brief-section">
          <h3 class="brief-section-title">Sector Technical &amp; Compliance Surface</h3>
          <div class="gap-pills" id="briefSurfacePills"></div>
        </div>

        <div class="brief-section">
          <h3 class="brief-section-title" id="briefPostingsTitle">Live AI Postings</h3>
          <div class="brief-postings-list" id="briefPostingsList"></div>
        </div>

        <div class="brief-section">
          <h3 class="brief-section-title">3 Tailored Outreach Pitch Angles</h3>
          <ol class="brief-angles" id="briefAnglesList"></ol>
        </div>
      </div>
      <div class="brief-modal-foot">
        <span>Deterministic brief generated from SQLite receipts &amp; 21-sector scorecard</span>
        <span id="briefFootDomain"></span>
      </div>
    </div>
  </div>

<script>
(function () {{
  const POSTINGS = {postings_json};
  const RECEIPTS = {receipts_json};
  const ATS_LABELS = {ats_labels_json};
  const STATUS_LABELS = {status_labels_json};
  const SCORECARD = {scorecard_json};

  const root = document.documentElement;
  const themeBtn = document.getElementById("themeToggle");
  const savedTheme = localStorage.getItem("f1000_theme");
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;

  function applyTheme(theme) {{
    root.setAttribute("data-theme", theme);
    themeBtn.textContent = theme === "dark" ? "Light Mode" : "Dark Mode";
  }}

  applyTheme(savedTheme || (prefersDark ? "dark" : "light"));
  themeBtn.addEventListener("click", function () {{
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    localStorage.setItem("f1000_theme", next);
    applyTheme(next);
  }});

  const searchInput = document.getElementById("searchInput");
  const sectorFilter = document.getElementById("sectorFilter");
  const atsFilter = document.getElementById("atsFilter");
  const familyFilter = document.getElementById("familyFilter");
  const seniorityFilter = document.getElementById("seniorityFilter");
  const onlySalary = document.getElementById("onlySalary");
  const onlyFullJd = document.getElementById("onlyFullJd");
  const resetBtn = document.getElementById("resetBtn");
  const tbody = document.getElementById("postingsBody");
  const rowCounter = document.getElementById("rowCounter");

  let sortKey = "rank";
  let sortAsc = true;

  function esc(str) {{
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }}

  function fmtSalary(p) {{
    if (p.salary_min && p.salary_max) {{
      return "$" + Math.round(p.salary_min / 1000) + "k–$" + Math.round(p.salary_max / 1000) + "k";
    }}
    if (p.salary_min) return "$" + Math.round(p.salary_min / 1000) + "k";
    if (p.salary_max) return "$" + Math.round(p.salary_max / 1000) + "k";
    return "—";
  }}

  function fmtJd(len) {{
    if (!len || len < 120) return "Title only";
    return len.toLocaleString() + " ch";
  }}

  function safeUrl(url) {{
    if (!url) return "";
    return /^https?:\\/\\//i.test(url) ? url : "";
  }}

  function render() {{
    const q = searchInput.value.trim().toLowerCase();
    const sec = sectorFilter.value;
    const ats = atsFilter.value;
    const fam = familyFilter.value;
    const sen = seniorityFilter.value;
    const reqSal = onlySalary.checked;
    const reqJd = onlyFullJd.checked;

    const filtered = POSTINGS.filter(function (p) {{
      if (sec && p.sector !== sec) return false;
      if (ats && p.ats !== ats) return false;
      if (fam && p.family !== fam) return false;
      if (sen && p.seniority !== sen) return false;
      if (reqSal && !p.salary_mid) return false;
      if (reqJd && p.jd_len < 120) return false;
      if (q) {{
        const hay = (p.company + " " + p.title + " " + p.sector + " " + p.location + " " + p.family + " " + p.ats).toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }}
      return true;
    }});

    filtered.sort(function (a, b) {{
      const va = a[sortKey];
      const vb = b[sortKey];
      if (va == null && vb == null) return 0;
      if (va == null) return 1;
      if (vb == null) return -1;
      if (typeof va === "number" && typeof vb === "number") {{
        return sortAsc ? va - vb : vb - va;
      }}
      return sortAsc ? String(va).localeCompare(String(vb)) : String(vb).localeCompare(String(va));
    }});

    rowCounter.textContent = "Showing " + filtered.length + " of " + POSTINGS.length + " postings";

    if (!filtered.length) {{
      tbody.innerHTML = '<tr><td colspan="9" class="empty-note">No postings match the active filters.</td></tr>';
      return;
    }}

    const htmlRows = filtered.map(function (p) {{
      const href = safeUrl(p.url);
      const titleHtml = href
        ? '<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + esc(p.title) + "</a>"
        : esc(p.title);
      const locLine = p.location ? '<span class="subline">' + esc(p.location) + "</span>" : "";
      const atsLabel = ATS_LABELS[p.ats] || p.ats;
      const salText = fmtSalary(p);
      const salBadge = p.salary_mid ? '<span class="badge badge-signal">' + esc(salText) + "</span>" : "—";
      return (
        "<tr>" +
          '<td class="num">#' + p.rank + "</td>" +
          "<td><strong>" + esc(p.company) + "</strong></td>" +
          "<td>" + esc(p.sector) + "</td>" +
          "<td>" + titleHtml + locLine + "</td>" +
          '<td><span class="badge">' + esc(atsLabel) + "</span></td>" +
          "<td>" + esc(p.family) + "</td>" +
          "<td>" + esc(p.seniority) + "</td>" +
          '<td class="num">' + salBadge + "</td>" +
          '<td class="num">' + esc(fmtJd(p.jd_len)) + "</td>" +
        "</tr>"
      );
    }});

    tbody.innerHTML = htmlRows.join("");
  }}

  [searchInput, sectorFilter, atsFilter, familyFilter, seniorityFilter, onlySalary, onlyFullJd].forEach(function (el) {{
    el.addEventListener("input", render);
    el.addEventListener("change", render);
  }});

  resetBtn.addEventListener("click", function () {{
    searchInput.value = "";
    sectorFilter.value = "";
    atsFilter.value = "";
    familyFilter.value = "";
    seniorityFilter.value = "";
    onlySalary.checked = false;
    onlyFullJd.checked = false;
    sortKey = "rank";
    sortAsc = true;
    render();
  }});

  document.querySelectorAll("#postingsTable thead th[data-sort]").forEach(function (th) {{
    th.addEventListener("click", function () {{
      const key = th.getAttribute("data-sort");
      if (sortKey === key) {{
        sortAsc = !sortAsc;
      }} else {{
        sortKey = key;
        sortAsc = key === "rank" || key === "company" || key === "title";
      }}
      render();
    }});
  }});

  render();

  /* 21-Sector Enterprise Opportunity Scorecard interactions */
  const scSearch = document.getElementById("scSearchInput");
  const scTier = document.getElementById("scTierFilter");
  const scProof = document.getElementById("scProofFilter");
  const scReset = document.getElementById("scResetBtn");
  const scBody = document.getElementById("scorecardBody");
  const scCounter = document.getElementById("scorecardCounter");

  if (scBody && SCORECARD.length) {{
    let scSortKey = "ai_postings";
    let scSortAsc = false;

    function tierClass(tier) {{
      if (tier === "High Signal") return "tier-high";
      if (tier === "Emerging") return "tier-emerging";
      return "tier-opaque";
    }}

    function renderScorecard() {{
      const q = scSearch.value.trim().toLowerCase();
      const tier = scTier.value;
      const proof = scProof.value;

      const filtered = SCORECARD.filter(function (r) {{
        if (tier && r.opportunity_tier !== tier) return false;
        if (proof && r.recommended_flagship_proof !== proof) return false;
        if (q) {{
          const hay = [
            r.sector,
            r.top_job_family || "",
            (r.top_cloud_stacks || []).join(" "),
            (r.top_legacy_systems || []).join(" "),
            (r.top_compliance || []).join(" "),
            r.opportunity_tier || "",
            r.recommended_flagship_proof || ""
          ].join(" ").toLowerCase();
          if (hay.indexOf(q) === -1) return false;
        }}
        return true;
      }});

      filtered.sort(function (a, b) {{
        let va = a[scSortKey];
        let vb = b[scSortKey];
        if (Array.isArray(va)) va = va.join(", ");
        if (Array.isArray(vb)) vb = vb.join(", ");
        if (typeof va === "number" && typeof vb === "number") {{
          if (va !== vb) return scSortAsc ? va - vb : vb - va;
          return (b.ats_openness_pct || 0) - (a.ats_openness_pct || 0);
        }}
        return scSortAsc
          ? String(va || "").localeCompare(String(vb || ""))
          : String(vb || "").localeCompare(String(va || ""));
      }});

      scCounter.textContent = "Showing " + filtered.length + " of " + SCORECARD.length + " sectors";

      if (!filtered.length) {{
        scBody.innerHTML = '<tr><td colspan="7" class="empty-note">No sectors match the active filters.</td></tr>';
        return;
      }}

      scBody.innerHTML = filtered.map(function (r) {{
        const stacks = (r.top_cloud_stacks || []).length ? r.top_cloud_stacks.join(", ") : "—";
        const legacy = (r.top_legacy_systems || []).length ? r.top_legacy_systems.join(", ") : "—";
        const comp = (r.top_compliance || []).length ? r.top_compliance.join(", ") : "—";
        const fam = r.top_job_family || "—";
        const openPct = Number(r.ats_openness_pct || 0).toFixed(1) + "%";
        const perCo = Number(r.postings_per_verified_company || 0).toFixed(2) + " / co";
        return (
          "<tr>" +
            "<td><strong>" + esc(r.sector) + '</strong><span class="subline">' + esc(fam) + "</span></td>" +
            '<td class="num">' + Number(r.total_f1000_companies || 0).toLocaleString() + "</td>" +
            '<td class="num">' + esc(openPct) + '<span class="subline">' + Number(r.public_ats_verified_companies || 0).toLocaleString() + " verified</span></td>" +
            '<td class="num">' + Number(r.ai_postings || 0).toLocaleString() + '<span class="subline">' + esc(perCo) + "</span></td>" +
            "<td><div><strong>Stack:</strong> " + esc(stacks) + '</div><span class="subline"><strong>Legacy:</strong> ' + esc(legacy) + " · <strong>Compliance:</strong> " + esc(comp) + "</span></td>" +
            '<td><span class="tier-badge ' + tierClass(r.opportunity_tier) + '">' + esc(r.opportunity_tier) + "</span></td>" +
            '<td><span class="badge proof-badge">' + esc(r.recommended_flagship_proof) + "</span></td>" +
          "</tr>"
        );
      }}).join("");
    }}

    [scSearch, scTier, scProof].forEach(function (el) {{
      el.addEventListener("input", renderScorecard);
      el.addEventListener("change", renderScorecard);
    }});

    scReset.addEventListener("click", function () {{
      scSearch.value = "";
      scTier.value = "";
      scProof.value = "";
      scSortKey = "ai_postings";
      scSortAsc = false;
      renderScorecard();
    }});

    document.querySelectorAll("#scorecardTable thead th[data-sc-sort]").forEach(function (th) {{
      th.addEventListener("click", function () {{
        const key = th.getAttribute("data-sc-sort");
        if (scSortKey === key) {{
          scSortAsc = !scSortAsc;
        }} else {{
          scSortKey = key;
          scSortAsc = key === "sector" || key === "opportunity_tier" || key === "recommended_flagship_proof";
        }}
        renderScorecard();
      }});
    }});
  }}

  /* All 1,000 Fortune 1000 Companies ATS Lookup */
  const luSearch = document.getElementById("lookupSearchInput");
  const luAts = document.getElementById("lookupAtsFilter");
  const luStatus = document.getElementById("lookupStatusFilter");
  const luPageSize = document.getElementById("lookupPageSize");
  const luReset = document.getElementById("lookupResetBtn");
  const luPrev = document.getElementById("lookupPrevBtn");
  const luNext = document.getElementById("lookupNextBtn");
  const luPageInfo = document.getElementById("lookupPageInfo");
  const luCounter = document.getElementById("lookupCounter");
  const luBody = document.getElementById("lookupBody");

  if (luBody && RECEIPTS.length) {{
    let luSortKey = "rank";
    let luSortAsc = true;
    let luPage = 1;

    function statusPillClass(st) {{
      if (st === "indexed") return "status-indexed";
      if (st === "zero_ai_roles") return "status-zero";
      if (st === "unsupported_ats") return "status-legacy";
      if (st === "blocked_antibot") return "status-blocked";
      return "status-other";
    }}

    function renderLookup() {{
      const q = luSearch.value.trim().toLowerCase();
      const ats = luAts.value;
      const st = luStatus.value;
      const pageSize = Math.max(1, parseInt(luPageSize.value, 10) || 25);

      const filtered = RECEIPTS.filter(function (r) {{
        if (ats && r.ats_provider !== ats) return false;
        if (st && r.status !== st) return false;
        if (q) {{
          const atsLabel = ATS_LABELS[r.ats_provider] || r.ats_provider;
          const stLabel = STATUS_LABELS[r.status] || r.status;
          const hay = ("#" + r.rank + " " + r.name + " " + r.sector + " " + atsLabel + " " + stLabel).toLowerCase();
          if (hay.indexOf(q) === -1) return false;
        }}
        return true;
      }});

      filtered.sort(function (a, b) {{
        const va = a[luSortKey];
        const vb = b[luSortKey];
        if (typeof va === "number" && typeof vb === "number") {{
          if (va !== vb) return luSortAsc ? va - vb : vb - va;
          return a.rank - b.rank;
        }}
        const cmp = String(va || "").localeCompare(String(vb || ""));
        if (cmp !== 0) return luSortAsc ? cmp : -cmp;
        return a.rank - b.rank;
      }});

      const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
      if (luPage > totalPages) luPage = totalPages;
      if (luPage < 1) luPage = 1;

      const startIdx = (luPage - 1) * pageSize;
      const pageRows = filtered.slice(startIdx, startIdx + pageSize);

      if (!filtered.length) {{
        luCounter.textContent = "Showing 0 of " + RECEIPTS.length.toLocaleString() + " companies";
        luPageInfo.textContent = "Page 0 of 0";
        luPrev.disabled = true;
        luNext.disabled = true;
        luBody.innerHTML = '<tr><td colspan="7" class="empty-note">No companies match the active filters.</td></tr>';
        return;
      }}

      const endIdx = startIdx + pageRows.length;
      luCounter.textContent =
        "Showing " + (startIdx + 1).toLocaleString() + "–" + endIdx.toLocaleString() +
        " of " + filtered.length.toLocaleString() + " matching (" + RECEIPTS.length.toLocaleString() + " total)";
      luPageInfo.textContent = "Page " + luPage + " of " + totalPages;
      luPrev.disabled = luPage <= 1;
      luNext.disabled = luPage >= totalPages;

      luBody.innerHTML = pageRows.map(function (r) {{
        const atsLabel = ATS_LABELS[r.ats_provider] || r.ats_provider;
        const stLabel = STATUS_LABELS[r.status] || r.status;
        const jobsCell = r.ai_jobs_found > 0
          ? '<span class="badge badge-signal">' + r.ai_jobs_found.toLocaleString() + "</span>"
          : "0";
        return (
          "<tr>" +
            '<td class="num">#' + r.rank + "</td>" +
            "<td><strong>" + esc(r.name) + "</strong></td>" +
            "<td>" + esc(r.sector) + "</td>" +
            '<td><span class="badge">' + esc(atsLabel) + "</span></td>" +
            '<td><span class="status-pill ' + statusPillClass(r.status) + '">' + esc(stLabel) + "</span></td>" +
            '<td class="num">' + jobsCell + "</td>" +
            '<td><button class="btn btn-brief" type="button" data-brief-rank="' + r.rank + '">Brief</button></td>' +
          "</tr>"
        );
      }}).join("");
    }}

    [luSearch, luAts, luStatus, luPageSize].forEach(function (el) {{
      el.addEventListener("input", function () {{
        luPage = 1;
        renderLookup();
      }});
      el.addEventListener("change", function () {{
        luPage = 1;
        renderLookup();
      }});
    }});

    luPrev.addEventListener("click", function () {{
      if (luPage > 1) {{
        luPage -= 1;
        renderLookup();
      }}
    }});

    luNext.addEventListener("click", function () {{
      luPage += 1;
      renderLookup();
    }});

    luReset.addEventListener("click", function () {{
      luSearch.value = "";
      luAts.value = "";
      luStatus.value = "";
      luPageSize.value = "25";
      luSortKey = "rank";
      luSortAsc = true;
      luPage = 1;
      renderLookup();
    }});

    document.querySelectorAll("#atsLookupTable thead th[data-lu-sort]").forEach(function (th) {{
      th.addEventListener("click", function () {{
        const key = th.getAttribute("data-lu-sort");
        if (luSortKey === key) {{
          luSortAsc = !luSortAsc;
        }} else {{
          luSortKey = key;
          luSortAsc = key !== "ai_jobs_found";
        }}
        luPage = 1;
        renderLookup();
      }});
    }});

    renderLookup();

    /* 1-Page Enterprise Target Brief Modal */
    const briefModal = document.getElementById("companyBriefModal");
    const briefCloseBtn = document.getElementById("briefCloseBtn");
    const briefDownloadBtn = document.getElementById("briefDownloadBtn");
    const briefModalKicker = document.getElementById("briefModalKicker");
    const briefModalTitle = document.getElementById("briefModalTitle");
    const briefModalSub = document.getElementById("briefModalSub");
    const briefAtsVal = document.getElementById("briefAtsVal");
    const briefStatusVal = document.getElementById("briefStatusVal");
    const briefTierVal = document.getElementById("briefTierVal");
    const briefJobsVal = document.getElementById("briefJobsVal");
    const briefProofBadge = document.getElementById("briefProofBadge");
    const briefSectorMeta = document.getElementById("briefSectorMeta");
    const briefProofDesc = document.getElementById("briefProofDesc");
    const briefSurfacePills = document.getElementById("briefSurfacePills");
    const briefPostingsTitle = document.getElementById("briefPostingsTitle");
    const briefPostingsList = document.getElementById("briefPostingsList");
    const briefAnglesList = document.getElementById("briefAnglesList");
    const briefFootDomain = document.getElementById("briefFootDomain");

    const BRIEF_PROOF_DESC = {{
      "trustplane-firewall": "Policy-enforced LLM guardrails, PII redaction, and model-risk audit trails.",
      "clinical-audit-workbench": "Auditable clinical and regulatory AI verification aligned with HIPAA/PHI and GxP controls.",
      "ai-platform-mesh": "Multi-cloud LLM routing and enterprise ERP/data-bus integration across legacy systems.",
      "vericite-rag": "Citation-grounded retrieval and deterministic evaluation over internal enterprise corpora.",
      "dataforge-align": "Post-training dataset curation, fine-tuning/LoRA pipelines, and evaluation harnesses.",
      "inferlens-bench": "GPU inference latency/throughput benchmarking and cost-per-token serving optimization."
    }};

    const receiptsByRank = {{}};
    RECEIPTS.forEach(function (r) {{
      receiptsByRank[r.rank] = r;
    }});
    const scMapForBrief = {{}};
    SCORECARD.forEach(function (s) {{
      scMapForBrief[s.sector] = s;
    }});

    let activeBrief = null;

    function fmtBriefSalary(p) {{
      if (p.salary_min && p.salary_max) {{
        return "$" + Number(p.salary_min).toLocaleString() + " - $" + Number(p.salary_max).toLocaleString();
      }}
      if (p.salary_min) return "$" + Number(p.salary_min).toLocaleString() + "+";
      if (p.salary_max) return "Up to $" + Number(p.salary_max).toLocaleString();
      return "Not disclosed";
    }}

    function buildCompanyBriefData(rec) {{
      const sc = scMapForBrief[rec.sector] || {{}};
      const atsLabel = ATS_LABELS[rec.ats_provider] || rec.ats_provider;
      const statusLabel = STATUS_LABELS[rec.status] || rec.status;
      const tier = sc.opportunity_tier || "Opaque / Low Public ATS";
      const proof = sc.recommended_flagship_proof || "vericite-rag";
      const stacks = sc.top_cloud_stacks || [];
      const legacy = sc.top_legacy_systems || [];
      const compliance = sc.top_compliance || [];
      const livePostings = POSTINGS.filter(function (p) {{
        return p.rank === rec.rank;
      }}).map(function (p) {{
        return {{
          title: p.title,
          family: p.family,
          seniority: p.seniority,
          salary: fmtBriefSalary(p),
          salary_mid: p.salary_mid,
          url: p.url
        }};
      }});

      const angles = [];
      if (rec.status === "indexed" && livePostings.length) {{
        const fams = [];
        livePostings.forEach(function (p) {{
          if (p.family && fams.indexOf(p.family) === -1) fams.push(p.family);
        }});
        fams.sort();
        const leadFam = fams[0] || "Applied AI";
        const sampleTitles = livePostings.slice(0, 2).map(function (p) {{ return p.title; }}).join(", ");
        const disclosedCount = livePostings.filter(function (p) {{ return p.salary !== "Not disclosed"; }}).length;
        const compNote = disclosedCount ? " (" + disclosedCount + " of " + livePostings.length + " roles disclose base ranges)" : "";
        angles.push(
          "Active Public Hiring Signal: " + rec.name + " (Fortune #" + rec.rank + ") has " + livePostings.length +
          " live AI requisition" + (livePostings.length === 1 ? "" : "s") + " verified on " + atsLabel +
          ", led by " + leadFam + " — including " + sampleTitles + compNote + ". Anchor outreach directly to those open specs."
        );
      }} else if (rec.status === "zero_ai_roles") {{
        angles.push(
          "Early-Pipeline Entry Window: " + rec.name + " (Fortune #" + rec.rank + ") runs a verified public " + atsLabel +
          " endpoint with 0 open AI requisitions in the current audit snapshot. Engage engineering leadership early before headcount opens in " +
          rec.sector + " (" + tier + " sector)."
        );
      }} else if (rec.status === "blocked_antibot") {{
        angles.push(
          "WAF-Gated Careers Surface: " + rec.name + " (Fortune #" + rec.rank + ") returned an anti-bot/WAF challenge during passive ATS auditing (respected without bypass). " +
          "Use direct technical outreach and architecture artifacts rather than public job-board inbound channels."
        );
      }} else if (rec.status === "unsupported_ats") {{
        angles.push(
          "Legacy ATS Footprint (" + atsLabel + "): " + rec.name + " (Fortune #" + rec.rank + ") operates a non-JSON legacy recruiting portal outside public API feeds. " +
          "Pair direct engineering introductions with " + rec.sector + " peer benchmarks (" + tier + " tier)."
        );
      }} else {{
        angles.push(
          "Private / Custom Careers Portal: " + rec.name + " (Fortune #" + rec.rank + ") does not expose a public JSON ATS feed (" + statusLabel + "). " +
          "Approach via direct technical referrals backed by " + rec.sector + " hiring benchmarks (" + tier + " tier)."
        );
      }}

      const stackStr = stacks.length ? stacks.slice(0, 3).join(", ") : "cloud LLM inference and retrieval";
      const legacyStr = legacy.length ? legacy.slice(0, 2).join(", ") : "";
      const compStr = compliance.length ? compliance.slice(0, 3).join(", ") : "";
      if (compStr && legacyStr) {{
        angles.push(
          "Sector Stack & Governance Fit: Audited " + rec.sector + " AI JDs concentrate on " + stackStr +
          ", integrating with " + legacyStr + " under " + compStr + " mandates. Frame technical discussions around deterministic controls and enterprise integration depth."
        );
      }} else if (compStr) {{
        angles.push(
          "Sector Stack & Compliance Surface: Audited " + rec.sector + " AI JDs emphasize " + stackStr +
          " alongside " + compStr + " requirements. Highlight reproducible evaluation, audit logging, and policy enforcement from day one."
        );
      }} else if (legacyStr) {{
        angles.push(
          "Enterprise Integration Surface: Audited " + rec.sector + " AI JDs prioritize " + stackStr +
          " connected to " + legacyStr + ". Emphasize production data pipelines, schema reliability, and measurable latency."
        );
      }} else {{
        angles.push(
          "Sector Technical Baseline: In " + rec.sector + " (" + tier + " tier), position around " + stackStr +
          " with deterministic evaluation harnesses and clear production cost/latency telemetry."
        );
      }}

      const proofDesc = BRIEF_PROOF_DESC[proof] || "production AI architecture, deterministic evaluation, and governance controls.";
      const totalJobs = Math.max(rec.ai_jobs_found || 0, livePostings.length);
      const roleTie = totalJobs > 0
        ? "as a concrete walk-through for " + rec.name + "'s " + totalJobs + " open AI role" + (totalJobs === 1 ? "" : "s")
        : "as a concrete technical proof point for " + rec.name + "'s " + rec.sector + " engineering leaders";
      angles.push(
        "Lead With `" + proof + "`: Open the technical conversation with `" + proof + "`, which demonstrates " +
        proofDesc.charAt(0).toLowerCase() + proofDesc.slice(1).replace(/\\.$/, "") + " — tailored " + roleTie + "."
      );

      return {{
        rank: rec.rank,
        slug: rec.slug || ("rank-" + rec.rank),
        company_name: rec.name,
        sector: rec.sector,
        industry: rec.industry || "—",
        domain: rec.domain || "—",
        ats_provider: rec.ats_provider,
        ats_label: atsLabel,
        audit_status: rec.status,
        audit_status_label: statusLabel,
        ai_jobs_found: rec.ai_jobs_found || 0,
        jds_fetched: rec.jds_fetched || 0,
        sector_opportunity_tier: tier,
        sector_top_stacks: stacks,
        sector_top_legacy_systems: legacy,
        sector_compliance: compliance,
        recommended_flagship_proof: proof,
        live_postings: livePostings,
        outreach_pitch_angles: angles
      }};
    }}

    function formatCompanyBriefMarkdown(b) {{
      const lines = [
        "# Enterprise Target Brief: " + b.company_name + " (Fortune #" + b.rank + ")",
        "",
        "## Account & ATS Audit Snapshot",
        "",
        "| Field | Value |",
        "| --- | --- |",
        "| Fortune 1000 Rank | #" + b.rank + " |",
        "| Sector / Industry | " + b.sector + " · " + b.industry + " |",
        "| Primary Domain | `" + b.domain + "` |",
        "| ATS Provider | " + b.ats_label + " (`" + b.ats_provider + "`) |",
        "| Audit Status | " + b.audit_status_label + " (`" + b.audit_status + "`) |",
        "| Live AI Roles Indexed | " + b.ai_jobs_found + " (" + b.jds_fetched + " full JDs parsed) |",
        "| Sector Opportunity Tier | " + b.sector_opportunity_tier + " |",
        "| Recommended Flagship Proof | `" + b.recommended_flagship_proof + "` |",
        "",
        "## Sector Technical & Compliance Surface",
        "",
        "- **Top Cloud & AI Stacks:** " + (b.sector_top_stacks.length ? b.sector_top_stacks.join(", ") : "No public JD stack mentions in current snapshot")
      ];
      if (b.sector_top_legacy_systems.length) {{
        lines.push("- **Legacy / ERP Integration Surface:** " + b.sector_top_legacy_systems.join(", "));
      }}
      lines.push("- **Compliance & Governance Mandates:** " + (b.sector_compliance.length ? b.sector_compliance.join(", ") : "No explicit mandates parsed in current sector JDs"));
      lines.push("", "## Live AI Postings", "");
      if (b.live_postings.length) {{
        lines.push("| Role Title | Job Family | Seniority | Disclosed Base | Link |");
        lines.push("| --- | --- | --- | --- | --- |");
        b.live_postings.forEach(function (p) {{
          const link = safeUrl(p.url) ? "[View](" + p.url + ")" : "—";
          lines.push("| " + p.title.replace(/\\|/g, "\\\\|") + " | " + (p.family || "—") + " | " + (p.seniority || "—") + " | " + p.salary + " | " + link + " |");
        }});
      }} else {{
        lines.push(
          "0 live AI postings indexed via public JSON ATS endpoints for " + b.company_name +
          " (audit status: **" + b.audit_status_label + "**). Public JSON ATS counts represent a verified lower bound and do not attempt to bypass WAFs or private portals."
        );
      }}
      lines.push("", "## Tailored Outreach Pitch Angles", "");
      b.outreach_pitch_angles.forEach(function (a, i) {{
        lines.push((i + 1) + ". " + a);
      }});
      lines.push("", "---", "*Generated deterministically from `fortune1000_jobs.sqlite` and `sector_scorecard.json`.*", "");
      return lines.join("\\n");
    }}

    function openCompanyBrief(rank) {{
      const rec = receiptsByRank[rank];
      if (!rec || !briefModal) return;
      const b = buildCompanyBriefData(rec);
      activeBrief = b;

      briefModalKicker.textContent = "1-Page Enterprise Target Brief · Fortune #" + b.rank;
      briefModalTitle.textContent = b.company_name;
      briefModalSub.textContent = b.sector + " · " + b.industry + " · " + b.domain;
      briefAtsVal.innerHTML = '<span class="badge">' + esc(b.ats_label) + "</span>";
      briefStatusVal.innerHTML = '<span class="status-pill ' + statusPillClass(b.audit_status) + '">' + esc(b.audit_status_label) + "</span>";

      const tierCls = b.sector_opportunity_tier === "High Signal"
        ? "tier-high"
        : (b.sector_opportunity_tier === "Emerging" ? "tier-emerging" : "tier-opaque");
      briefTierVal.innerHTML = '<span class="tier-badge ' + tierCls + '">' + esc(b.sector_opportunity_tier) + "</span>";
      briefJobsVal.textContent = b.ai_jobs_found.toLocaleString() + " (" + b.jds_fetched.toLocaleString() + " full JDs)";

      briefProofBadge.textContent = b.recommended_flagship_proof;
      briefSectorMeta.textContent = b.sector + " · " + b.sector_opportunity_tier;
      briefProofDesc.textContent = BRIEF_PROOF_DESC[b.recommended_flagship_proof] || "Matches this sector's enterprise AI requirements.";

      const pills = [];
      b.sector_top_stacks.forEach(function (s) {{
        pills.push('<span class="gap-pill gap-pill-cloud">' + esc(s) + "</span>");
      }});
      b.sector_top_legacy_systems.forEach(function (s) {{
        pills.push('<span class="gap-pill gap-pill-match">Legacy: ' + esc(s) + "</span>");
      }});
      b.sector_compliance.forEach(function (s) {{
        pills.push('<span class="gap-pill gap-pill-alert">' + esc(s) + "</span>");
      }});
      briefSurfacePills.innerHTML = pills.length
        ? pills.join("")
        : '<span class="subline">No public JD stack or compliance mentions parsed in current snapshot for ' + esc(b.sector) + ".</span>";

      briefPostingsTitle.textContent = "Live AI Postings (" + b.live_postings.length + ")";
      if (b.live_postings.length) {{
        briefPostingsList.innerHTML = b.live_postings.map(function (p) {{
          const href = safeUrl(p.url);
          const titleHtml = href
            ? '<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + esc(p.title) + "</a>"
            : esc(p.title);
          const salHtml = p.salary !== "Not disclosed" ? '<span class="badge badge-signal">' + esc(p.salary) + "</span>" : "";
          return (
            '<div class="brief-posting-item">' +
              '<div class="readiness-posting-title">' + titleHtml + "</div>" +
              '<div class="readiness-posting-meta">' +
                "<span>" + esc(p.family) + "</span>" +
                "<span>· " + esc(p.seniority) + "</span>" +
                salHtml +
              "</div>" +
            "</div>"
          );
        }}).join("");
      }} else {{
        briefPostingsList.innerHTML =
          '<p class="empty-note">0 live AI postings indexed via public JSON ATS endpoints for ' + esc(b.company_name) +
          " (" + esc(b.audit_status_label) + "). Public ATS counts represent a verified lower bound.</p>";
      }}

      briefAnglesList.innerHTML = b.outreach_pitch_angles.map(function (a) {{
        return "<li>" + esc(a) + "</li>";
      }}).join("");
      briefFootDomain.textContent = b.domain;

      briefModal.hidden = false;
      document.body.style.overflow = "hidden";
      if (briefCloseBtn) briefCloseBtn.focus();
    }}

    function closeCompanyBrief() {{
      if (!briefModal) return;
      briefModal.hidden = true;
      document.body.style.overflow = "";
    }}

    luBody.addEventListener("click", function (ev) {{
      const btn = ev.target && ev.target.closest ? ev.target.closest(".btn-brief") : null;
      if (!btn) return;
      const rank = parseInt(btn.getAttribute("data-brief-rank"), 10);
      if (rank) openCompanyBrief(rank);
    }});

    if (briefCloseBtn) {{
      briefCloseBtn.addEventListener("click", closeCompanyBrief);
    }}
    if (briefModal) {{
      briefModal.addEventListener("click", function (ev) {{
        if (ev.target === briefModal) closeCompanyBrief();
      }});
    }}
    document.addEventListener("keydown", function (ev) {{
      if (ev.key === "Escape" && briefModal && !briefModal.hidden) {{
        closeCompanyBrief();
      }}
    }});
    if (briefDownloadBtn) {{
      briefDownloadBtn.addEventListener("click", function () {{
        if (!activeBrief) return;
        const md = formatCompanyBriefMarkdown(activeBrief);
        const blob = new Blob([md], {{ type: "text/markdown;charset=utf-8" }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = activeBrief.slug + "-f1000-brief.md";
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      }});
    }}
  }}

  /* Enterprise Readiness & Sector Fit Calculator */
  const rSelect = document.getElementById("readinessSectorSelect");
  const rLoadBtn = document.getElementById("readinessLoadTargetBtn");
  const rClearBtn = document.getElementById("readinessClearBtn");
  const rScoreNum = document.getElementById("readinessScoreNum");
  const rScoreBar = document.getElementById("readinessScoreBar");
  const rBandPill = document.getElementById("readinessBandPill");
  const rTierPill = document.getElementById("readinessTierPill");
  const rBasisNote = document.getElementById("readinessBasisNote");
  const rProofBadge = document.getElementById("readinessProofBadge");
  const rFamilyNote = document.getElementById("readinessFamilyNote");
  const rProofDesc = document.getElementById("readinessProofDesc");
  const rCompLegGaps = document.getElementById("readinessComplianceLegacyGaps");
  const rCloudGaps = document.getElementById("readinessCloudGaps");
  const rMatchedList = document.getElementById("readinessMatchedList");
  const rPostingsCount = document.getElementById("readinessPostingsCount");
  const rPostingsList = document.getElementById("readinessPostingsList");
  const rJumpBtn = document.getElementById("readinessJumpBtn");
  const rCheckboxes = Array.prototype.slice.call(document.querySelectorAll(".readiness-skill-cb"));

  if (rSelect && SCORECARD.length) {{
    const PROOF_DESCRIPTIONS = {{
      "trustplane-firewall": "Demonstrates policy-enforced LLM guardrails, PII/audit logging, and model-risk controls required by regulated finance, defense, and governance teams.",
      "clinical-audit-workbench": "Demonstrates auditable clinical/regulatory AI workflows aligned with HIPAA/PHI, FDA 21 CFR Part 11, and high-stakes verification protocols.",
      "ai-platform-mesh": "Demonstrates multi-cloud orchestration, enterprise ERP/data-bus integration (SAP, Kafka, OT/SCADA), and resilient production AI platform routing.",
      "vericite-rag": "Demonstrates citation-grounded enterprise retrieval and deterministic evaluation over proprietary operational and product knowledge bases.",
      "dataforge-align": "Demonstrates post-training data curation, fine-tuning/LoRA pipelines, and systematic alignment benchmarks for model engineering teams.",
      "inferlens-bench": "Demonstrates GPU inference latency/throughput benchmarking, vLLM/TensorRT serving optimization, and cost-per-token observability."
    }};

    const SECTOR_FALLBACKS = {{
      "Aerospace & Defense": {{
        cloud: ["AWS / Bedrock", "PyTorch"],
        legacy: ["SCADA / PLC / OT"],
        compliance: ["FedRAMP / Clearance / CMMC", "SOC 2 / ISO 27001"]
      }},
      "Food & Drug Stores": {{
        cloud: ["Azure / Azure OpenAI", "RAG / Vector Search"],
        legacy: ["SAP / S4HANA"],
        compliance: ["HIPAA / PHI", "GDPR / CCPA / Privacy"]
      }},
      "Energy": {{
        cloud: ["Azure / Azure OpenAI", "AWS / Bedrock", "LangChain / LangGraph / MCP"],
        legacy: ["SCADA / PLC / OT", "SAP / S4HANA"],
        compliance: ["SOC 2 / ISO 27001"]
      }},
      "Transportation": {{
        cloud: ["AWS / Bedrock", "Kubernetes / Docker"],
        legacy: ["Kafka / Spark / Airflow", "SAP / S4HANA"],
        compliance: ["SOC 2 / ISO 27001"]
      }},
      "Telecommunications": {{
        cloud: ["PyTorch", "Kubernetes / Docker", "vLLM / SGLang / TensorRT"],
        legacy: ["Kafka / Spark / Airflow", "ServiceNow"],
        compliance: ["GDPR / CCPA / Privacy", "SOC 2 / ISO 27001"]
      }},
      "Media": {{
        cloud: ["PyTorch", "Fine-Tuning / LoRA / RLHF", "AWS / Bedrock"],
        legacy: ["Salesforce"],
        compliance: ["GDPR / CCPA / Privacy"]
      }},
      "Business Services": {{
        cloud: ["Azure / Azure OpenAI", "RAG / Vector Search"],
        legacy: ["Salesforce", "ServiceNow"],
        compliance: ["SOC 2 / ISO 27001", "GDPR / CCPA / Privacy"]
      }}
    }};

    const DEFAULT_FALLBACK = {{
      cloud: ["Azure / Azure OpenAI", "AWS / Bedrock", "RAG / Vector Search"],
      legacy: ["SAP / S4HANA"],
      compliance: ["GDPR / CCPA / Privacy", "SOC 2 / ISO 27001"]
    }};

    const scBySector = {{}};
    SCORECARD.forEach(function (row) {{
      scBySector[row.sector] = row;
    }});

    function getTargetProfile(sectorName) {{
      const row = scBySector[sectorName] || SCORECARD[0];
      const obsCloud = row.top_cloud_stacks || [];
      const obsLegacy = row.top_legacy_systems || [];
      const obsComp = row.top_compliance || [];
      const hasObserved = obsCloud.length > 0 || obsLegacy.length > 0 || obsComp.length > 0;
      if (hasObserved) {{
        return {{
          row: row,
          cloud: obsCloud,
          legacy: obsLegacy,
          compliance: obsComp,
          basis: "Observed F1000 JD Signal (" + (row.ai_postings || 0) + " live postings audited in " + row.sector + ")"
        }};
      }}
      const fb = SECTOR_FALLBACKS[row.sector] || DEFAULT_FALLBACK;
      return {{
        row: row,
        cloud: fb.cloud,
        legacy: fb.legacy,
        compliance: fb.compliance,
        basis: "Sector Baseline Profile (0 full JDs parsed in current public ATS snapshot for " + row.sector + ")"
      }};
    }}

    function syncChipStyles() {{
      rCheckboxes.forEach(function (cb) {{
        const lbl = cb.closest(".skill-chip");
        if (lbl) lbl.classList.toggle("is-checked", cb.checked);
      }});
    }}

    function renderReadiness() {{
      syncChipStyles();
      const sectorName = rSelect.value || SCORECARD[0].sector;
      const profile = getTargetProfile(sectorName);
      const row = profile.row;

      const selected = {{}};
      rCheckboxes.forEach(function (cb) {{
        if (cb.checked) selected[cb.value] = true;
      }});

      const cats = [
        {{ key: "cloud", req: profile.cloud, weight: 45 }},
        {{ key: "legacy", req: profile.legacy, weight: 25 }},
        {{ key: "compliance", req: profile.compliance, weight: 30 }}
      ];

      let activeWeightSum = 0;
      cats.forEach(function (c) {{
        if (c.req.length > 0) activeWeightSum += c.weight;
      }});

      let score = 0;
      const matched = [];
      const cloudGaps = [];
      const compLegGaps = [];

      cats.forEach(function (c) {{
        if (!c.req.length) return;
        let hits = 0;
        c.req.forEach(function (skill) {{
          if (selected[skill]) {{
            hits += 1;
            matched.push(skill);
          }} else if (c.key === "cloud") {{
            cloudGaps.push(skill);
          }} else {{
            compLegGaps.push((c.key === "compliance" ? "[Compliance] " : "[Legacy] ") + skill);
          }}
        }});
        const normWeight = (c.weight / Math.max(activeWeightSum, 1)) * 100;
        score += (hits / c.req.length) * normWeight;
      }});

      const rounded = Math.round(score);
      rScoreNum.textContent = rounded + "%";
      rScoreBar.style.width = rounded + "%";

      if (rounded >= 80) {{
        rBandPill.className = "status-pill status-pass";
        rBandPill.textContent = "High Sector Fit";
      }} else if (rounded >= 45) {{
        rBandPill.className = "status-pill status-legacy";
        rBandPill.textContent = "Partial Fit";
      }} else {{
        rBandPill.className = "status-pill status-fail";
        rBandPill.textContent = "Skill Gaps Detected";
      }}

      const tier = row.opportunity_tier || "Opaque / Low Public ATS";
      rTierPill.textContent = tier;
      rTierPill.className =
        "tier-badge " +
        (tier === "High Signal" ? "tier-high" : (tier === "Emerging" ? "tier-emerging" : "tier-opaque"));
      rBasisNote.textContent = profile.basis;

      const proof = row.recommended_flagship_proof || "vericite-rag";
      rProofBadge.textContent = proof;
      rFamilyNote.textContent = row.top_job_family ? "Dominant Family: " + row.top_job_family : "ATS Openness: " + Number(row.ats_openness_pct || 0).toFixed(1) + "%";
      rProofDesc.textContent = PROOF_DESCRIPTIONS[proof] || "Matches this sector's enterprise AI architecture requirements.";

      rCompLegGaps.innerHTML = compLegGaps.length
        ? compLegGaps.map(function (g) {{ return '<span class="gap-pill gap-pill-alert">' + esc(g) + "</span>"; }}).join("")
        : '<span class="subline">No unresolved compliance or legacy ERP gaps for this sector.</span>';

      rCloudGaps.innerHTML = cloudGaps.length
        ? cloudGaps.map(function (g) {{ return '<span class="gap-pill gap-pill-cloud">' + esc(g) + "</span>"; }}).join("")
        : '<span class="subline">All target cloud &amp; AI stack requirements covered.</span>';

      rMatchedList.innerHTML = matched.length
        ? matched.map(function (m) {{ return '<span class="gap-pill gap-pill-match">' + esc(m) + "</span>"; }}).join("")
        : '<span class="subline">Toggle skills above to compute deterministic fit.</span>';

      const sectorPostings = POSTINGS.filter(function (p) {{ return p.sector === row.sector; }});
      rPostingsCount.textContent = sectorPostings.length + " live posting" + (sectorPostings.length === 1 ? "" : "s") + " in " + row.sector;
      rJumpBtn.disabled = sectorPostings.length === 0;

      if (!sectorPostings.length) {{
        rPostingsList.innerHTML =
          '<p class="empty-note">0 live AI postings indexed via public JSON ATS endpoints in ' + esc(row.sector) +
          " (" + Number(row.public_ats_verified_companies || 0) + " of " + Number(row.total_f1000_companies || 0) +
          " companies expose a verified public ATS). Lead with <strong>" + esc(proof) + "</strong> for direct enterprise outreach.</p>";
      }} else {{
        rPostingsList.innerHTML = sectorPostings.slice(0, 6).map(function (p) {{
          const href = safeUrl(p.url);
          const titleHtml = href
            ? '<a href="' + esc(href) + '" target="_blank" rel="noopener noreferrer">' + esc(p.title) + "</a>"
            : esc(p.title);
          const atsLabel = ATS_LABELS[p.ats] || p.ats;
          const salText = p.salary_mid ? '<span class="badge badge-signal">' + esc(fmtSalary(p)) + "</span>" : "";
          return (
            '<div class="readiness-posting-item">' +
              '<div class="readiness-posting-title">' + titleHtml + "</div>" +
              '<div class="readiness-posting-meta">' +
                "<strong>#" + p.rank + " " + esc(p.company) + "</strong>" +
                '<span class="badge">' + esc(atsLabel) + "</span>" +
                "<span>" + esc(p.seniority) + "</span>" +
                salText +
              "</div>" +
            "</div>"
          );
        }}).join("");
      }}
    }}

    rSelect.addEventListener("change", renderReadiness);
    rCheckboxes.forEach(function (cb) {{
      cb.addEventListener("change", renderReadiness);
    }});

    rLoadBtn.addEventListener("click", function () {{
      const profile = getTargetProfile(rSelect.value || SCORECARD[0].sector);
      const targetSet = {{}};
      profile.cloud.concat(profile.legacy, profile.compliance).forEach(function (s) {{
        targetSet[s] = true;
      }});
      rCheckboxes.forEach(function (cb) {{
        cb.checked = !!targetSet[cb.value];
      }});
      renderReadiness();
    }});

    rClearBtn.addEventListener("click", function () {{
      rCheckboxes.forEach(function (cb) {{
        cb.checked = false;
      }});
      renderReadiness();
    }});

    rJumpBtn.addEventListener("click", function () {{
      const sec = rSelect.value;
      if (!sec) return;
      sectorFilter.value = sec;
      render();
      const tbl = document.getElementById("postingsTable");
      if (tbl && tbl.scrollIntoView) tbl.scrollIntoView({{ behavior: "smooth", block: "start" }});
    }});

    renderReadiness();
  }}
}})();
</script>
</body>
</html>
"""

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_doc, encoding="utf-8", newline="\n")
    print(f"[OK] Wrote {out_path} ({len(postings)} postings, {len(html_doc):,} bytes)")
    return out_path


if __name__ == "__main__":
    build_dashboard()
