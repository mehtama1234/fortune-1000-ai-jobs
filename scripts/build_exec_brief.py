"""Build the C-Suite / VP Engineering Executive Briefing (reports/EXECUTIVE_BRIEFING.md & docs/briefing.html)."""
from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
ANALYTICS_PATH = REPO_ROOT / "data" / "fortune1000_analytics.json"
SCORECARD_PATH = REPO_ROOT / "data" / "sector_scorecard.json"
OUT_MD_PATH = REPO_ROOT / "reports" / "EXECUTIVE_BRIEFING.md"
OUT_HTML_PATH = REPO_ROOT / "docs" / "briefing.html"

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
    "unknown": "Custom / Private / Blocked",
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


def _extract_metrics(analytics: dict[str, Any], scorecard: dict[str, Any]) -> dict[str, Any]:
    cov = analytics["coverage"]
    sal = analytics.get("salary_summary", {})
    sal_by_fam = sal.get("by_job_family_median_usd", {})
    by_seniority: dict[str, int] = analytics.get("by_seniority", {})
    by_provider: dict[str, int] = analytics.get("by_ats_provider", {})
    by_family: dict[str, int] = analytics.get("by_job_family", {})
    cloud_mentions: dict[str, int] = analytics.get("cloud_ai_stack_mentions", {})
    legacy_mentions: dict[str, int] = analytics.get("legacy_enterprise_mentions", {})
    compliance_mentions: dict[str, int] = analytics.get("compliance_mandate_mentions", {})

    total_audited = int(cov["total_companies_audited"])
    verified_ats = int(cov["companies_with_verified_public_ats"])
    hiring_ai = int(cov["companies_with_ai_postings"])
    zero_ai = int(cov["companies_zero_ai_roles"])
    total_postings = int(cov["total_ai_postings"])
    full_jds = int(cov["postings_with_full_jd"])
    blocked = int(cov["companies_blocked_antibot"])
    unsupported = int(cov["companies_unsupported_ats"])
    no_ats = int(cov["companies_no_public_ats_found"])

    senior_cnt = int(by_seniority.get("Senior", 0))
    staff_cnt = int(by_seniority.get("Staff / Principal / Lead", 0))
    exec_cnt = int(by_seniority.get("Exec / VP / Director", 0))
    mid_cnt = int(by_seniority.get("Mid / IC", 0))
    entry_cnt = int(by_seniority.get("Intern / Entry", 0))
    senior_plus_cnt = senior_cnt + staff_cnt + exec_cnt
    senior_plus_pct = (senior_plus_cnt / max(total_postings, 1)) * 100.0
    senior_plus_non_entry_pct = (senior_plus_cnt / max(total_postings - entry_cnt, 1)) * 100.0

    jf05_key = "JF05 · Inference, Serving & AI Platform"
    jf03_key = "JF03 · Applied AI, RAG & Data Science"
    jf05_sal = sal_by_fam.get(jf05_key, {})
    jf03_sal = sal_by_fam.get(jf03_key, {})
    median_usd = int(sal.get("median_midpoint_usd") or 0)
    jf05_median_usd = int(jf05_sal.get("median_usd") or 0)
    jf05_premium_usd = jf05_median_usd - median_usd
    jf05_premium_pct = (jf05_premium_usd / max(median_usd, 1)) * 100.0

    sectors: list[dict[str, Any]] = list(scorecard.get("sectors") or [])
    high_signal_sectors = [s for s in sectors if s.get("opportunity_tier") == "High Signal"]
    tier_counts: dict[str, int] = scorecard.get("tier_counts") or {}

    top_companies: list[dict[str, Any]] = list(analytics.get("top_hiring_companies") or [])[:10]

    legacy_ats_breakdown = [
        (ATS_LABELS[k], int(by_provider.get(k, 0)))
        for k in ("successfactors", "phenom", "icims", "taleo")
        if int(by_provider.get(k, 0)) > 0
    ]

    generated_raw = analytics.get("generated_at_utc") or datetime.now(timezone.utc).isoformat()
    generated_date = generated_raw[:10]

    return {
        "generated_date": generated_date,
        "generated_raw": generated_raw,
        "total_audited": total_audited,
        "verified_ats": verified_ats,
        "hiring_ai": hiring_ai,
        "zero_ai": zero_ai,
        "total_postings": total_postings,
        "full_jds": full_jds,
        "full_jd_pct": (full_jds / max(total_postings, 1)) * 100.0,
        "blocked": blocked,
        "unsupported": unsupported,
        "no_ats": no_ats,
        "sal_n": int(sal.get("postings_with_salary") or 0),
        "median_usd": median_usd,
        "p25_usd": int(sal.get("p25_midpoint_usd") or 0),
        "p75_usd": int(sal.get("p75_midpoint_usd") or 0),
        "jf05_count": int(by_family.get(jf05_key, 0)),
        "jf05_median_usd": jf05_median_usd,
        "jf05_sal_n": int(jf05_sal.get("count") or 0),
        "jf05_premium_usd": jf05_premium_usd,
        "jf05_premium_pct": jf05_premium_pct,
        "jf03_count": int(by_family.get(jf03_key, 0)),
        "jf03_pct": (int(by_family.get(jf03_key, 0)) / max(total_postings, 1)) * 100.0,
        "jf03_median_usd": int(jf03_sal.get("median_usd") or 0),
        "senior_cnt": senior_cnt,
        "staff_cnt": staff_cnt,
        "exec_cnt": exec_cnt,
        "mid_cnt": mid_cnt,
        "entry_cnt": entry_cnt,
        "senior_plus_cnt": senior_plus_cnt,
        "senior_plus_pct": senior_plus_pct,
        "senior_plus_non_entry_pct": senior_plus_non_entry_pct,
        "azure_cnt": int(cloud_mentions.get("Azure / Azure OpenAI", 0)),
        "gcp_cnt": int(cloud_mentions.get("GCP / Vertex AI", 0)),
        "aws_cnt": int(cloud_mentions.get("AWS / Bedrock", 0)),
        "pytorch_cnt": int(cloud_mentions.get("PyTorch", 0)),
        "rag_cnt": int(cloud_mentions.get("RAG / Vector Search", 0)),
        "salesforce_cnt": int(legacy_mentions.get("Salesforce", 0)),
        "sap_cnt": int(legacy_mentions.get("SAP / S4HANA", 0)),
        "kafka_cnt": int(legacy_mentions.get("Kafka / Spark / Airflow", 0)),
        "servicenow_cnt": int(legacy_mentions.get("ServiceNow", 0)),
        "sharepoint_cnt": int(legacy_mentions.get("SharePoint / M365", 0)),
        "cloud_mentions": cloud_mentions,
        "legacy_mentions": legacy_mentions,
        "compliance_mentions": compliance_mentions,
        "high_signal_sectors": high_signal_sectors,
        "total_sectors": int(scorecard.get("total_sectors") or len(sectors)),
        "high_signal_count": int(tier_counts.get("High Signal", len(high_signal_sectors))),
        "emerging_count": int(tier_counts.get("Emerging", 0)),
        "opaque_count": int(tier_counts.get("Opaque / Low Public ATS", 0)),
        "top_companies": top_companies,
        "legacy_ats_breakdown": legacy_ats_breakdown,
    }


def render_markdown(m: dict[str, Any]) -> str:
    legacy_ats_str = ", ".join(f"{name} ({cnt})" for name, cnt in m["legacy_ats_breakdown"])
    top_compliance_str = ", ".join(
        f"{k} ({v})" for k, v in list(m["compliance_mentions"].items())[:4]
    )

    sector_rows = "\n".join(
        f"| {s['sector']} | {int(s['total_f1000_companies'])} | "
        f"{int(s['public_ats_verified_companies'])} ({float(s['ats_openness_pct']):.1f}%) | "
        f"{int(s['ai_postings'])} | {', '.join(s.get('top_cloud_stacks') or []) or '—'} | "
        f"`{s['recommended_flagship_proof']}` |"
        for s in m["high_signal_sectors"]
    )

    company_rows = "\n".join(
        f"| #{int(c['rank'])} | {c['company']} | {c['sector']} | "
        f"{ATS_LABELS.get(c['ats_provider'], c['ats_provider'])} | {int(c['ai_postings'])} |"
        for c in m["top_companies"]
    )

    return f"""# Fortune 1000 AI Hiring — C-Suite & VP Engineering Executive Briefing

**Snapshot:** {m['generated_date']} UTC · **Universe:** {m['total_audited']:,}/{m['total_audited']:,} Fortune 1000 enterprises audited · **Source:** Deterministic multi-ATS JSON audit (`data/fortune1000_analytics.json` + `data/sector_scorecard.json`)

> **Executive Takeaway:** Enterprise AI hiring in the Fortune 1000 is concentrated in senior production-engineering roles (`{m['senior_plus_cnt']}/{m['total_postings']}`, `{m['senior_plus_pct']:.1f}%` overall and `{m['senior_plus_non_entry_pct']:.1f}%` of non-entry roles), priced at a `{_fmt_usd(m['median_usd'])}` median USD base — rising to `{_fmt_usd(m['jf05_median_usd'])}` for `JF05` Inference, Serving & AI Platform engineers. Cloud adoption shows near-three-way parity across Azure (`{m['azure_cnt']}`), GCP (`{m['gcp_cnt']}`), and AWS (`{m['aws_cnt']}`), while legacy ERP connectors (`Salesforce {m['salesforce_cnt']}`, `SAP {m['sap_cnt']}`, `ServiceNow {m['servicenow_cnt']}`, `SharePoint {m['sharepoint_cnt']}`) and compliance controls drive the real delivery bottleneck.

---

## 1. Headline Metrics

| Metric | Audited Value | Executive Context |
|---|---:|---|
| **Fortune 1000 Audited** | **{m['total_audited']:,} / {m['total_audited']:,}** | 100% receipt-backed audit stored in SQLite; zero silent drops |
| **Verified Public JSON ATS** | **{m['verified_ats']:,}** | {m['hiring_ai']} enterprises actively hiring AI · {m['zero_ai']} verified with 0 open AI roles |
| **Live AI Postings** | **{m['total_postings']:,}** | Deduplicated across Workday CXS, Oracle ORC, SmartRecruiters, and Greenhouse |
| **Full Job Descriptions Parsed** | **{m['full_jds']:,} ({m['full_jd_pct']:.1f}%)** | Deterministic extraction of cloud stack, ERP surface, compliance, and salary |
| **Median USD Base Salary** | **{_fmt_usd(m['median_usd'])}** | `n = {m['sal_n']}` disclosed ranges · Interquartile range {_fmt_usd(m['p25_usd'])}–{_fmt_usd(m['p75_usd'])} |
| **`JF05` Platform / Inference Median** | **{_fmt_usd(m['jf05_median_usd'])}** | `n = {m['jf05_sal_n']}` · +{_fmt_usd(m['jf05_premium_usd'])} (+{m['jf05_premium_pct']:.1f}%) premium over overall median |

**Role Mix:** `JF03 · Applied AI, RAG & Data Science` accounts for **{m['jf03_count']} of {m['total_postings']} postings ({m['jf03_pct']:.1f}%)** at a `{_fmt_usd(m['jf03_median_usd'])}` median base, while `JF05 · Inference, Serving & AI Platform` (`{m['jf05_count']}` roles) commands the highest compensation band (`{_fmt_usd(m['jf05_median_usd'])}`) because platform engineers unblock every downstream application team.

---

## 2. Build-vs.-Buy Reality: Seniority Skew & The Enterprise Integration Tax

1. **Senior-Heavy Hiring Profile (`{m['senior_plus_pct']:.1f}%` overall / `{m['senior_plus_non_entry_pct']:.1f}%` of non-entry roles):** Across all {m['total_postings']} live postings, **{m['senior_plus_cnt']}** are Senior (`{m['senior_cnt']}`), Staff/Principal/Lead (`{m['staff_cnt']}`), or Exec/VP/Director (`{m['exec_cnt']}`), compared to `{m['mid_cnt']}` Mid/IC and only `{m['entry_cnt']}` Intern/Entry roles. Fortune 1000 buyers are past proof-of-concept experimentation; they are hiring senior engineers who can take models through security review, identity boundaries, and production SLAs.
2. **Three-Cloud Parity Blocks Single-Vendor Lock-In:** Within the {m['full_jds']} full JDs, hyperscaler demand is balanced across **Azure / Azure OpenAI (`{m['azure_cnt']}`)**, **GCP / Vertex AI (`{m['gcp_cnt']}`)**, and **AWS / Bedrock (`{m['aws_cnt']}`)**, alongside **PyTorch (`{m['pytorch_cnt']}`)** and **RAG / Vector Search (`{m['rag_cnt']}`)**. Architectures tied to one cloud's proprietary orchestration layer create immediate friction across acquired business units.
3. **The Legacy ERP & Compliance Integration Tax:** Model calls are the easy part. Live JDs repeatedly require integration with **Salesforce (`{m['salesforce_cnt']}`)**, **SAP / S4HANA (`{m['sap_cnt']}`)**, **Kafka / Spark / Airflow (`{m['kafka_cnt']}`)**, **ServiceNow (`{m['servicenow_cnt']}`)**, and **SharePoint / M365 (`{m['sharepoint_cnt']}`)** under strict governance regimes: {top_compliance_str}. Buying a standalone AI SaaS tool without solving ERP permissions, lineage, and audit logging simply shifts work back onto internal platform teams.

---

## 3. Top High-Signal Sectors & Hiring Enterprises

Across all **{m['total_sectors']} Fortune 1000 sectors**, our deterministic opportunity scorecard classifies **{m['high_signal_count']} High Signal**, **{m['emerging_count']} Emerging**, and **{m['opaque_count']} Opaque / Low Public ATS** sectors.

### High-Signal Sectors ({m['high_signal_count']} of {m['total_sectors']})

| Sector | F1000 Cos | Verified ATS (Openness) | Live AI Postings | Dominant Cloud / AI Stack | Recommended Proof |
|---|---:|---:|---:|---|---|
{sector_rows}

### Top Hiring Fortune 1000 Enterprises (Top 10)

| Rank | Enterprise | Sector | Verified ATS | Live AI Postings |
|---:|---|---|---|---:|
{company_rows}

---

## 4. Honest Blind-Spot Accounting (All {m['total_audited']:,} Companies)

Public ATS counts represent a **verified lower bound**, not a census of every private enterprise requisition. Every non-indexed Fortune 1000 company is accounted for by exact root cause — with zero WAF/anti-bot bypasses:

| Audit Outcome | Companies | Share | Operational Meaning |
|---|---:|---:|---|
| **Verified Public ATS — Hiring AI** | **{m['hiring_ai']}** | {m['hiring_ai'] / m['total_audited'] * 100:.1f}% | Active AI postings extracted and deduplicated from public JSON endpoints |
| **Verified Public ATS — 0 AI Roles** | **{m['zero_ai']}** | {m['zero_ai'] / m['total_audited'] * 100:.1f}% | Live JSON ATS verified reachable; zero open AI/ML/LLM roles at audit time |
| **Unsupported Legacy ATS** | **{m['unsupported']}** | {m['unsupported'] / m['total_audited'] * 100:.1f}% | HTML/JS-gated suites without public JSON APIs: {legacy_ats_str} |
| **Anti-Bot / WAF Blocked** | **{m['blocked']}** | {m['blocked'] / m['total_audited'] * 100:.1f}% | HTTP 403/503, Cloudflare, or Akamai challenges respected with zero bypass |
| **Custom / Private Portals** | **{m['no_ats']}** | {m['no_ats'] / m['total_audited'] * 100:.1f}% | In-house career portals, acquired subsidiaries, or domains without public ATS feeds |
| **Total Audited** | **{m['total_audited']:,}** | **100.0%** | **Complete 1,000-company receipt ledger** |

---

## 5. 90-Day Hiring & Architecture Action Plan for Enterprise AI Leaders

### Days 1–30 · Audit Boundaries & Calibrate Comp
- **Map the integration tax first:** Inventory every AI candidate workflow's read/write touchpoints across Salesforce, SAP, ServiceNow, and SharePoint plus applicable compliance gates (`GDPR/CCPA`, `FedRAMP`, `HIPAA`, `SR 11-7`, `EU AI Act`) before approving vendor pilots.
- **Price senior talent realistically:** Anchor hiring bands to live Fortune 1000 disclosures — `{_fmt_usd(m['median_usd'])}` overall median base and `{_fmt_usd(m['jf05_median_usd'])}` for `JF05` Platform/Inference roles — so critical requisitions do not stall for two quarters.

### Days 31–60 · Build the Platform Spine Before Scaling App Headcount
- **Hire `JF05` Platform/Serving before `JF03` volume:** Fund a small Staff/Principal platform core to own model routing, evaluation harnesses, PII redaction, and cost telemetry before expanding applied RAG/agent teams.
- **Enforce multi-cloud portability:** Standardize on an OpenAI-compatible inference gateway and containerized serving (`PyTorch`, `Kubernetes/Docker`) so workloads move cleanly across Azure (`{m['azure_cnt']}`), GCP (`{m['gcp_cnt']}`), and AWS (`{m['aws_cnt']}`) as enterprise cloud commitments shift.

### Days 61–90 · Ship One Governed Workflow & Institutionalize Telemetry
- **Ship one end-to-end ERP-connected system:** Deliver a single production workflow with grounded citations, role-based access control inherited from the source ERP, and deterministic audit logs suitable for internal risk review.
- **Track peer hiring quarterly:** Use the live dashboard (`docs/index.html`) and open CSV/Atom feeds to benchmark sector hiring velocity, stack convergence, and compensation shifts against peer Fortune 1000 enterprises.
"""


def _render_bar_rows(items: list[tuple[str, int, str]], *, bar_cls: str = "bar-accent") -> str:
    max_val = max((v for _, v, _ in items), default=1) or 1
    out: list[str] = []
    for label, val, note in items:
        pct = max(3.0, (val / max_val) * 100.0)
        note_html = f'<span class="bar-note">{_esc(note)}</span>' if note else ""
        out.append(
            f'<div class="bar-row">'
            f'<div class="bar-head"><span>{_esc(label)}</span>'
            f'<span class="num">{val:,}{note_html}</span></div>'
            f'<div class="bar-track"><div class="bar-fill {bar_cls}" style="width:{pct:.1f}%"></div></div>'
            f"</div>"
        )
    return "\n".join(out)


def render_html(m: dict[str, Any]) -> str:
    cloud_bars = _render_bar_rows(
        [
            ("Azure / Azure OpenAI", m["azure_cnt"], ""),
            ("GCP / Vertex AI", m["gcp_cnt"], ""),
            ("PyTorch", m["pytorch_cnt"], ""),
            ("AWS / Bedrock", m["aws_cnt"], ""),
            ("RAG / Vector Search", m["rag_cnt"], ""),
        ],
        bar_cls="bar-accent",
    )

    erp_bars = _render_bar_rows(
        [
            ("Salesforce", m["salesforce_cnt"], ""),
            ("SAP / S4HANA", m["sap_cnt"], ""),
            ("Kafka / Spark / Airflow", m["kafka_cnt"], ""),
            ("ServiceNow", m["servicenow_cnt"], ""),
            ("SharePoint / M365", m["sharepoint_cnt"], ""),
        ],
        bar_cls="bar-signal",
    )

    seniority_bars = _render_bar_rows(
        [
            ("Senior", m["senior_cnt"], f" ({m['senior_cnt'] / max(m['total_postings'], 1) * 100:.0f}%)"),
            ("Mid / IC", m["mid_cnt"], f" ({m['mid_cnt'] / max(m['total_postings'], 1) * 100:.0f}%)"),
            ("Staff / Principal / Lead", m["staff_cnt"], f" ({m['staff_cnt'] / max(m['total_postings'], 1) * 100:.0f}%)"),
            ("Exec / VP / Director", m["exec_cnt"], f" ({m['exec_cnt'] / max(m['total_postings'], 1) * 100:.0f}%)"),
            ("Intern / Entry", m["entry_cnt"], f" ({m['entry_cnt'] / max(m['total_postings'], 1) * 100:.0f}%)"),
        ],
        bar_cls="bar-blue",
    )

    sector_trs = "".join(
        "<tr>"
        f"<td><strong>{_esc(s['sector'])}</strong></td>"
        f'<td class="num">{int(s["total_f1000_companies"])}</td>'
        f'<td class="num">{int(s["public_ats_verified_companies"])} ({float(s["ats_openness_pct"]):.1f}%)</td>'
        f'<td class="num"><strong>{int(s["ai_postings"])}</strong></td>'
        f"<td>{_esc(', '.join(s.get('top_cloud_stacks') or []) or '—')}</td>"
        f'<td><span class="badge">{_esc(s["recommended_flagship_proof"])}</span></td>'
        "</tr>"
        for s in m["high_signal_sectors"]
    )

    company_trs = "".join(
        "<tr>"
        f'<td class="num">#{int(c["rank"])}</td>'
        f"<td><strong>{_esc(c['company'])}</strong></td>"
        f"<td>{_esc(c['sector'])}</td>"
        f"<td>{_esc(ATS_LABELS.get(c['ats_provider'], c['ats_provider']))}</td>"
        f'<td class="num"><strong>{int(c["ai_postings"])}</strong></td>'
        "</tr>"
        for c in m["top_companies"]
    )

    legacy_ats_str = ", ".join(f"{name} ({cnt})" for name, cnt in m["legacy_ats_breakdown"])
    top_compliance_badges = " ".join(
        f'<span class="badge badge-signal">{_esc(k)}: {int(v)}</span>'
        for k, v in list(m["compliance_mentions"].items())[:5]
    )

    # Stacked SVG for 1,000-company blind-spot breakdown
    denom = max(m["total_audited"], 1)
    funnel_parts = [
        ("Hiring AI", m["hiring_ai"], "#0f766e"),
        ("Verified ATS (0 AI)", m["zero_ai"], "#0369a1"),
        ("Unsupported Legacy ATS", m["unsupported"], "#b45309"),
        ("WAF / Anti-Bot Blocked", m["blocked"], "#b91c1c"),
        ("Custom / Private Portals", m["no_ats"], "#64748b"),
    ]
    fx = 0.0
    funnel_rects: list[str] = []
    for lbl, val, color in funnel_parts:
        if val <= 0:
            continue
        w = (val / denom) * 1000.0
        funnel_rects.append(
            f'<rect x="{fx:.2f}" y="0" width="{max(w, 2.0):.2f}" height="24" fill="{color}">'
            f"<title>{_esc(lbl)}: {val:,} ({val / denom * 100:.1f}%)</title></rect>"
        )
        fx += w
    funnel_svg = (
        '<svg class="stacked-svg" viewBox="0 0 1000 24" preserveAspectRatio="none" '
        'role="img" aria-label="1,000 Fortune 1000 company audit coverage breakdown">'
        + "".join(funnel_rects)
        + "</svg>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Executive Briefing — Fortune 1000 AI Hiring Audit | Signal Desk</title>
<meta name="description" content="Print-ready C-Suite and VP Engineering executive briefing grounded in the 1,000-company Fortune 1000 multi-ATS AI hiring audit." />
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
    max-width: 1080px;
    margin: 0 auto;
    padding: 24px 20px 56px;
  }}

  .masthead {{
    border-top: 3px solid var(--ink);
    border-bottom: 1px solid var(--border-strong);
    padding: 16px 0 18px;
    margin-bottom: 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 14px;
  }}

  .eyebrow {{
    font-family: var(--font-mono);
    font-size: 11px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--signal);
    font-weight: 700;
    margin-bottom: 5px;
  }}

  .masthead h1 {{
    font-family: var(--font-serif);
    font-size: clamp(1.55rem, 2.8vw, 2.15rem);
    font-weight: 700;
    line-height: 1.15;
    margin: 0 0 6px;
    letter-spacing: -0.02em;
  }}

  .subtitle {{
    color: var(--ink-muted);
    font-size: 0.92rem;
    max-width: 680px;
    margin: 0;
  }}

  .controls {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}

  .btn {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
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

  .btn-primary {{
    background: var(--accent);
    border-color: var(--accent);
    color: #ffffff;
  }}

  [data-theme="dark"] .btn-primary {{
    color: #0c0f14;
  }}

  .btn-primary:hover {{
    opacity: 0.92;
    background: var(--accent);
  }}

  .callout {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-left: 4px solid var(--signal);
    border-radius: 8px;
    padding: 14px 18px;
    margin-bottom: 18px;
    font-size: 0.93rem;
    box-shadow: var(--shadow);
  }}

  .callout strong {{ color: var(--ink); }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 18px;
  }}

  @media (max-width: 960px) {{
    .kpi-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}

  .kpi {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-top: 3px solid var(--accent);
    border-radius: 8px;
    padding: 12px 14px;
    box-shadow: var(--shadow);
  }}

  .kpi.kpi-signal {{ border-top-color: var(--signal); }}
  .kpi.kpi-blue {{ border-top-color: var(--blue); }}

  .kpi-label {{
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.07em;
    color: var(--ink-muted);
    margin-bottom: 4px;
  }}

  .kpi-val {{
    font-family: var(--font-serif);
    font-size: 1.45rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.1;
    margin-bottom: 4px;
  }}

  .kpi-sub {{
    font-size: 11px;
    color: var(--ink-muted);
    line-height: 1.3;
  }}

  .panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px 18px;
    box-shadow: var(--shadow);
    margin-bottom: 16px;
  }}

  .panel-header {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 8px;
    margin-bottom: 12px;
  }}

  .panel-title {{
    font-family: var(--font-serif);
    font-size: 1.08rem;
    font-weight: 700;
    margin: 0;
  }}

  .panel-kicker {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
  }}

  .grid-2 {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 16px;
    margin-bottom: 16px;
  }}

  .grid-3 {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    margin-bottom: 16px;
  }}

  @media (max-width: 860px) {{
    .grid-2, .grid-3 {{ grid-template-columns: 1fr; }}
  }}

  .grid-2 .panel, .grid-3 .panel {{ margin-bottom: 0; }}

  .bar-row {{ margin-bottom: 8px; }}
  .bar-row:last-child {{ margin-bottom: 0; }}

  .bar-head {{
    display: flex;
    justify-content: space-between;
    gap: 8px;
    font-size: 12.5px;
    margin-bottom: 3px;
  }}

  .bar-note {{
    color: var(--ink-muted);
    font-family: var(--font-sans);
    font-size: 11px;
  }}

  .bar-track {{
    height: 7px;
    background: var(--surface-alt);
    border-radius: 4px;
    overflow: hidden;
  }}

  .bar-fill {{ height: 100%; border-radius: 4px; }}
  .bar-accent {{ background: var(--accent); }}
  .bar-signal {{ background: var(--signal); }}
  .bar-blue {{ background: var(--blue); }}

  .num {{
    font-family: var(--font-mono);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  .badge {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 10.5px;
    padding: 2px 6px;
    border-radius: 4px;
    background: var(--accent-soft);
    color: var(--accent);
    white-space: nowrap;
  }}

  .badge-signal {{
    background: var(--signal-soft);
    color: var(--signal);
  }}

  .badge-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 10px;
  }}

  .prose {{
    font-size: 13px;
    color: var(--ink-muted);
    margin: 0 0 10px;
  }}

  .table-wrap {{
    overflow-x: auto;
    border: 1px solid var(--border);
    border-radius: 6px;
  }}

  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 12px;
  }}

  thead th {{
    text-align: left;
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
    background: var(--surface-alt);
    padding: 7px 9px;
    border-bottom: 1px solid var(--border-strong);
    white-space: nowrap;
  }}

  tbody td {{
    padding: 6px 9px;
    border-bottom: 1px solid var(--border);
    vertical-align: top;
  }}

  tbody tr:last-child td {{ border-bottom: none; }}

  .stacked-svg {{
    width: 100%;
    height: 24px;
    border-radius: 4px;
    display: block;
    margin-bottom: 12px;
    border: 1px solid var(--border);
  }}

  .blind-grid {{
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 10px;
  }}

  @media (max-width: 780px) {{
    .blind-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}

  .blind-card {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 9px 11px;
  }}

  .blind-num {{
    font-family: var(--font-serif);
    font-size: 1.25rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }}

  .blind-lbl {{
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    color: var(--ink-muted);
    margin: 2px 0 4px;
  }}

  .blind-desc {{
    font-size: 11.5px;
    color: var(--ink-muted);
    line-height: 1.35;
  }}

  .plan-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 12px;
  }}

  @media (max-width: 820px) {{
    .plan-grid {{ grid-template-columns: 1fr; }}
  }}

  .plan-card {{
    background: var(--surface-alt);
    border: 1px solid var(--border);
    border-top: 3px solid var(--accent);
    border-radius: 6px;
    padding: 12px 14px;
  }}

  .plan-card.plan-mid {{ border-top-color: var(--blue); }}
  .plan-card.plan-late {{ border-top-color: var(--signal); }}

  .plan-phase {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    margin-bottom: 4px;
  }}

  .plan-title {{
    font-family: var(--font-serif);
    font-size: 0.98rem;
    font-weight: 700;
    margin: 0 0 8px;
  }}

  .plan-list {{
    margin: 0;
    padding-left: 16px;
    font-size: 12px;
    color: var(--ink-muted);
    line-height: 1.45;
  }}

  .plan-list li {{ margin-bottom: 5px; }}
  .plan-list li:last-child {{ margin-bottom: 0; }}

  .footer {{
    margin-top: 22px;
    padding-top: 12px;
    border-top: 1px solid var(--border-strong);
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 10px;
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
  }}

  .page-break {{
    margin-top: 0;
  }}

  /* 2-Page Print / PDF Stylesheet */
  @page {{
    size: letter;
    margin: 0.42in 0.48in;
  }}

  @media print {{
    * {{
      -webkit-print-color-adjust: exact !important;
      print-color-adjust: exact !important;
    }}

    html, body, [data-theme="dark"] {{
      --bg: #ffffff;
      --surface: #ffffff;
      --surface-alt: #f5f4f0;
      --ink: #111418;
      --ink-muted: #454c59;
      --border: #d5d1c7;
      --border-strong: #9e988c;
      --accent: #0f766e;
      --accent-soft: #e6f4f1;
      --signal: #c2410c;
      --signal-soft: #fcece4;
      --blue: #0369a1;
      --shadow: none;
      background: #ffffff !important;
      color: #111418 !important;
      font-size: 11px;
      line-height: 1.38;
    }}

    .no-print {{ display: none !important; }}

    .container {{
      max-width: none;
      padding: 0;
      margin: 0;
    }}

    .masthead {{
      padding: 6px 0 8px;
      margin-bottom: 10px;
    }}

    .masthead h1 {{ font-size: 1.45rem; margin-bottom: 3px; }}
    .subtitle {{ font-size: 0.8rem; max-width: none; }}

    .callout {{
      padding: 8px 12px;
      margin-bottom: 10px;
      font-size: 0.8rem;
      box-shadow: none;
    }}

    .kpi-grid {{
      grid-template-columns: repeat(6, minmax(0, 1fr)) !important;
      gap: 7px;
      margin-bottom: 10px;
    }}

    .kpi {{ padding: 7px 9px; box-shadow: none; }}
    .kpi-val {{ font-size: 1.15rem; }}
    .kpi-sub {{ font-size: 9.5px; }}

    .grid-2 {{
      grid-template-columns: repeat(2, minmax(0, 1fr)) !important;
      gap: 10px;
      margin-bottom: 10px;
    }}

    .grid-3 {{
      grid-template-columns: repeat(3, minmax(0, 1fr)) !important;
      gap: 10px;
      margin-bottom: 10px;
    }}

    .panel {{
      padding: 10px 12px;
      margin-bottom: 10px;
      box-shadow: none;
      break-inside: avoid;
      page-break-inside: avoid;
    }}

    .panel-header {{ padding-bottom: 5px; margin-bottom: 8px; }}
    .panel-title {{ font-size: 0.94rem; }}

    .bar-head {{ font-size: 10.5px; margin-bottom: 2px; }}
    .bar-row {{ margin-bottom: 5px; }}
    .bar-track {{ height: 5px; }}

    table {{ font-size: 10px; }}
    thead th {{ padding: 4px 6px; font-size: 9px; }}
    tbody td {{ padding: 4px 6px; }}

    .blind-grid {{
      grid-template-columns: repeat(4, minmax(0, 1fr)) !important;
      gap: 7px;
      margin-bottom: 7px;
    }}
    .blind-card {{ padding: 6px 8px; }}
    .blind-num {{ font-size: 1.05rem; }}
    .blind-desc {{ font-size: 9.5px; }}

    .plan-grid {{
      grid-template-columns: repeat(3, minmax(0, 1fr)) !important;
      gap: 8px;
    }}
    .plan-card {{ padding: 8px 10px; }}
    .plan-title {{ font-size: 0.86rem; margin-bottom: 5px; }}
    .plan-list {{ font-size: 10px; line-height: 1.35; }}

    .page-break {{
      break-before: page;
      page-break-before: always;
    }}

    .footer {{
      margin-top: 10px;
      padding-top: 6px;
      font-size: 9.5px;
    }}
  }}
</style>
</head>
<body>
  <div class="container">
    <header class="masthead">
      <div>
        <div class="eyebrow">Signal Desk · C-Suite &amp; VP Engineering Briefing · {_esc(m['generated_date'])} UTC</div>
        <h1>Fortune 1000 AI Hiring — Executive Briefing</h1>
        <p class="subtitle">
          Board-ready synthesis of our deterministic {m['total_audited']:,}-company multi-ATS audit: live compensation benchmarks,
          multi-cloud parity, legacy ERP integration tax, high-signal sectors, and honest blind-spot boundaries.
        </p>
      </div>
      <div class="controls no-print">
        <a class="btn" href="index.html">&larr; Live Dashboard</a>
        <button class="btn btn-primary" id="printBtn" type="button">Print / Save as PDF</button>
        <button class="btn" id="themeToggle" type="button" aria-label="Toggle light or dark theme">Dark Mode</button>
      </div>
    </header>

    <div class="callout">
      <strong>Bottom Line:</strong> Fortune 1000 AI hiring is dominated by senior production builders
      (<strong>{m['senior_plus_cnt']}/{m['total_postings']}</strong> roles, <strong>{m['senior_plus_pct']:.1f}%</strong> overall /
      <strong>{m['senior_plus_non_entry_pct']:.1f}%</strong> of non-entry roles) at a <strong>{_fmt_usd(m['median_usd'])}</strong>
      median USD base — rising to <strong>{_fmt_usd(m['jf05_median_usd'])}</strong> for <code>JF05</code> Inference &amp; AI Platform leads.
      Three-cloud parity (Azure {m['azure_cnt']}, GCP {m['gcp_cnt']}, AWS {m['aws_cnt']}) and legacy ERP hooks
      (Salesforce {m['salesforce_cnt']}, SAP {m['sap_cnt']}, ServiceNow {m['servicenow_cnt']}, SharePoint {m['sharepoint_cnt']})
      make platform integration — not model access — the primary execution bottleneck.
    </div>

    <section class="kpi-grid" aria-label="Headline Audit Metrics">
      <div class="kpi">
        <div class="kpi-label">F1000 Audited</div>
        <div class="kpi-val">{m['total_audited']:,}</div>
        <div class="kpi-sub">100% SQLite receipt ledger</div>
      </div>
      <div class="kpi kpi-blue">
        <div class="kpi-label">Verified Public ATS</div>
        <div class="kpi-val">{m['verified_ats']:,}</div>
        <div class="kpi-sub">{m['hiring_ai']} hiring AI · {m['zero_ai']} at 0 roles</div>
      </div>
      <div class="kpi kpi-signal">
        <div class="kpi-label">Live AI Postings</div>
        <div class="kpi-val">{m['total_postings']:,}</div>
        <div class="kpi-sub">{m['jf03_count']} in JF03 Applied AI ({m['jf03_pct']:.0f}%)</div>
      </div>
      <div class="kpi">
        <div class="kpi-label">Full JDs Parsed</div>
        <div class="kpi-val">{m['full_jds']:,}</div>
        <div class="kpi-sub">{m['full_jd_pct']:.1f}% full text extracted</div>
      </div>
      <div class="kpi kpi-signal">
        <div class="kpi-label">Median USD Base</div>
        <div class="kpi-val">{_fmt_usd(m['median_usd'])}</div>
        <div class="kpi-sub">n={m['sal_n']} · IQR {_fmt_usd(m['p25_usd'])}–{_fmt_usd(m['p75_usd'])}</div>
      </div>
      <div class="kpi kpi-blue">
        <div class="kpi-label">JF05 Platform Median</div>
        <div class="kpi-val">{_fmt_usd(m['jf05_median_usd'])}</div>
        <div class="kpi-sub">+{_fmt_usd(m['jf05_premium_usd'])} (+{m['jf05_premium_pct']:.1f}%) premium</div>
      </div>
    </section>

    <section class="panel" aria-label="Build versus Buy Reality">
      <div class="panel-header">
        <h2 class="panel-title">1. Build-vs.-Buy Reality: Seniority Skew &amp; The Integration Tax</h2>
        <span class="panel-kicker">{m['full_jds']} Full JDs · {m['total_postings']} Postings</span>
      </div>
      <p class="prose">
        Enterprises are not staffing junior experimentation pods (only <strong>{m['entry_cnt']}</strong> Intern/Entry roles across the entire corpus).
        Instead, demand clusters in Senior, Staff, and Director+ engineers who can wire multi-cloud inference into legacy systems of record under strict regulatory controls.
      </p>
      <div class="grid-3">
        <div>
          <div class="kpi-label" style="margin-bottom:6px;">3-Cloud Parity &amp; Core AI Stack</div>
          {cloud_bars}
        </div>
        <div>
          <div class="kpi-label" style="margin-bottom:6px;">Legacy ERP Integration Tax</div>
          {erp_bars}
        </div>
        <div>
          <div class="kpi-label" style="margin-bottom:6px;">Seniority Distribution ({m['senior_plus_pct']:.1f}% Sr+)</div>
          {seniority_bars}
        </div>
      </div>
      <div class="badge-row" aria-label="Top Compliance Mandates">
        <span class="kpi-label" style="margin:3px 4px 0 0;">Compliance Surface:</span>
        {top_compliance_badges}
      </div>
    </section>

    <section class="panel" aria-label="Honest Blind-Spot Accounting">
      <div class="panel-header">
        <h2 class="panel-title">2. Honest Blind-Spot Accounting (All {m['total_audited']:,} Enterprises)</h2>
        <span class="panel-kicker">Verified Lower Bound · Zero WAF Bypass</span>
      </div>
      {funnel_svg}
      <div class="blind-grid">
        <div class="blind-card">
          <div class="blind-num">{m['no_ats']:,}</div>
          <div class="blind-lbl">Custom / Private Portals ({m['no_ats'] / denom * 100:.1f}%)</div>
          <div class="blind-desc">In-house career portals or subsidiaries with no public JSON ATS endpoint.</div>
        </div>
        <div class="blind-card">
          <div class="blind-num">{m['blocked']:,}</div>
          <div class="blind-lbl">WAF / Anti-Bot Blocked ({m['blocked'] / denom * 100:.1f}%)</div>
          <div class="blind-desc">HTTP 403/503, Cloudflare, or Akamai walls respected without bypass.</div>
        </div>
        <div class="blind-card">
          <div class="blind-num">{m['unsupported']:,}</div>
          <div class="blind-lbl">Unsupported Legacy ATS ({m['unsupported'] / denom * 100:.1f}%)</div>
          <div class="blind-desc">{_esc(legacy_ats_str)}.</div>
        </div>
        <div class="blind-card">
          <div class="blind-num">{m['verified_ats']:,}</div>
          <div class="blind-lbl">Verified Public ATS ({m['verified_ats'] / denom * 100:.1f}%)</div>
          <div class="blind-desc">{m['hiring_ai']} actively hiring AI ({m['total_postings']} roles); {m['zero_ai']} verified with 0 AI roles.</div>
        </div>
      </div>
    </section>

    <div class="page-break"></div>

    <div class="grid-2">
      <section class="panel" aria-label="Top High-Signal Sectors">
        <div class="panel-header">
          <h2 class="panel-title">3. Top High-Signal Sectors ({m['high_signal_count']} of {m['total_sectors']})</h2>
          <span class="panel-kicker">High Signal={m['high_signal_count']} · Emerging={m['emerging_count']} · Opaque={m['opaque_count']}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Sector</th>
                <th>F1000</th>
                <th>Verified ATS</th>
                <th>AI Roles</th>
                <th>Dominant Stack</th>
                <th>Proof Repo</th>
              </tr>
            </thead>
            <tbody>{sector_trs}</tbody>
          </table>
        </div>
      </section>

      <section class="panel" aria-label="Top Hiring Enterprises">
        <div class="panel-header">
          <h2 class="panel-title">4. Top Hiring Enterprises (Top {len(m['top_companies'])})</h2>
          <span class="panel-kicker">Verified Public ATS</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Rank</th>
                <th>Enterprise</th>
                <th>Sector</th>
                <th>ATS</th>
                <th>AI Roles</th>
              </tr>
            </thead>
            <tbody>{company_trs}</tbody>
          </table>
        </div>
      </section>
    </div>

    <section class="panel" aria-label="90-Day Executive Action Plan">
      <div class="panel-header">
        <h2 class="panel-title">5. 90-Day Hiring &amp; Architecture Action Plan</h2>
        <span class="panel-kicker">For C-Suite &amp; VP Engineering</span>
      </div>
      <div class="plan-grid">
        <div class="plan-card">
          <div class="plan-phase">Days 1–30 · Audit &amp; Anchor</div>
          <h3 class="plan-title">Price Talent &amp; Map the Integration Tax</h3>
          <ul class="plan-list">
            <li>Inventory ERP read/write boundaries (Salesforce, SAP, ServiceNow, SharePoint) and compliance gates (GDPR/CCPA, FedRAMP, SR 11-7, HIPAA) before approving vendor pilots.</li>
            <li>Benchmark req bands to live Fortune 1000 disclosures: <strong>{_fmt_usd(m['median_usd'])}</strong> overall median and <strong>{_fmt_usd(m['jf05_median_usd'])}</strong> for <code>JF05</code> Platform/Inference leads.</li>
          </ul>
        </div>
        <div class="plan-card plan-mid">
          <div class="plan-phase">Days 31–60 · Platform Spine</div>
          <h3 class="plan-title">Hire JF05 Platform Before JF03 Volume</h3>
          <ul class="plan-list">
            <li>Staff a lean Staff/Principal platform core to own serving, evaluation harnesses, PII redaction, and cost telemetry before scaling applied RAG headcount.</li>
            <li>Standardize on an OpenAI-compatible gateway and containerized serving so workloads stay portable across Azure ({m['azure_cnt']}), GCP ({m['gcp_cnt']}), and AWS ({m['aws_cnt']}).</li>
          </ul>
        </div>
        <div class="plan-card plan-late">
          <div class="plan-phase">Days 61–90 · Ship &amp; Govern</div>
          <h3 class="plan-title">Deploy One Governed ERP Workflow</h3>
          <ul class="plan-list">
            <li>Ship one production workflow with grounded citations, ERP-inherited RBAC, and deterministic audit trails ready for model-risk sign-off.</li>
            <li>Track peer sector hiring velocity and stack shifts quarterly via the <a href="index.html">Live Dashboard</a> and SHA-256 verified CSV/Atom feeds.</li>
          </ul>
        </div>
      </div>
    </section>

    <footer class="footer">
      <span>Signal Desk · Fortune 1000 AI Jobs Audit ({_esc(m['generated_date'])} UTC)</span>
      <span>Zero External CDNs · Deterministic Data · <a href="index.html">Return to Interactive Dashboard</a></span>
    </footer>
  </div>

<script>
(function() {{
  const root = document.documentElement;
  const toggleBtn = document.getElementById("themeToggle");
  const printBtn = document.getElementById("printBtn");

  const savedTheme = localStorage.getItem("f1000-theme");
  if (savedTheme === "dark") {{
    root.setAttribute("data-theme", "dark");
    toggleBtn.textContent = "Light Mode";
  }}

  toggleBtn.addEventListener("click", function() {{
    const isDark = root.getAttribute("data-theme") === "dark";
    if (isDark) {{
      root.removeAttribute("data-theme");
      localStorage.setItem("f1000-theme", "light");
      toggleBtn.textContent = "Dark Mode";
    }} else {{
      root.setAttribute("data-theme", "dark");
      localStorage.setItem("f1000-theme", "dark");
      toggleBtn.textContent = "Light Mode";
    }}
  }});

  printBtn.addEventListener("click", function() {{
    window.print();
  }});
}})();
</script>
</body>
</html>
"""


def build_exec_brief(
    analytics_path: Path = ANALYTICS_PATH,
    scorecard_path: Path = SCORECARD_PATH,
    out_md_path: Path = OUT_MD_PATH,
    out_html_path: Path = OUT_HTML_PATH,
) -> tuple[Path, Path]:
    analytics = json.loads(analytics_path.read_text(encoding="utf-8"))
    scorecard = json.loads(scorecard_path.read_text(encoding="utf-8"))
    metrics = _extract_metrics(analytics, scorecard)

    out_md_path.parent.mkdir(parents=True, exist_ok=True)
    out_html_path.parent.mkdir(parents=True, exist_ok=True)

    md_text = render_markdown(metrics)
    html_text = render_html(metrics)

    out_md_path.write_text(md_text, encoding="utf-8", newline="\n")
    out_html_path.write_text(html_text, encoding="utf-8", newline="\n")
    return out_md_path, out_html_path


def main() -> None:
    md_path, html_path = build_exec_brief()
    print(f"Wrote {md_path} ({md_path.stat().st_size:,} bytes)")
    print(f"Wrote {html_path} ({html_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
