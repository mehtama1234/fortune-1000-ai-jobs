"""Build the zero-CDN Signal Desk Longitudinal Hiring Trends Dashboard (docs/trends.html).

Reads all dated snapshots in data/history/*.json, data/trend_deltas.json, and
data/sector_scorecard.json, then emits a self-contained Ink-and-Paper HTML page
with pure inline SVG/CSS longitudinal charts (zero CDN, zero green), interactive
metric and snapshot comparison selectors, Job Families (JF01-JF12) delta table,
Top Sectors breakdown, stack/legacy/compliance movers, and an explicit
"What This Does Not Show" boundary.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_HISTORY_DIR = REPO_ROOT / "data" / "history"
DEFAULT_TRENDS = REPO_ROOT / "data" / "trend_deltas.json"
DEFAULT_SCORECARD = REPO_ROOT / "data" / "sector_scorecard.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "trends.html"

GITHUB_OWNER = "mehtama1234"
REPO_NAME = "fortune-1000-ai-jobs"

JOB_FAMILY_ORDER: tuple[str, ...] = (
    "JF01 \u00b7 Frontier Research & Pre-Training",
    "JF02 \u00b7 Post-Training, RL & Alignment",
    "JF03 \u00b7 Applied AI, RAG & Data Science",
    "JF04 \u00b7 Agents & Autonomous Coding",
    "JF05 \u00b7 Inference, Serving & AI Platform",
    "JF06 \u00b7 GPU Kernels, Compilers & Training Infra",
    "JF07 \u00b7 AI Hardware & Custom Silicon",
    "JF08 \u00b7 Robotics & Physical AI",
    "JF09 \u00b7 Security, Safety & Model Risk",
    "JF10 \u00b7 Clinical, Bio & Regulated AI",
    "JF11 \u00b7 Forward-Deployed & AI Solutions/GTM",
    "JF12 \u00b7 AI Product, Design & Governance Ops",
)


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_int(n: int | None) -> str:
    if n is None:
        return "\u2014"
    return f"{int(n):,}"


def _fmt_usd(n: int | None) -> str:
    if n is None:
        return "\u2014"
    return f"${int(n):,}"


def _fmt_delta(n: int | None, *, usd: bool = False) -> str:
    if n is None:
        return "\u2014"
    val = int(n)
    if val == 0:
        return "$0" if usd else "0"
    sign = "+" if val > 0 else "-"
    body = f"${abs(val):,}" if usd else f"{abs(val):,}"
    return f"{sign}{body}"


def _safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for inline <script> embedding."""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return raw.replace("</", "<\\/")


def load_trends_data(
    history_dir: Path,
    trends_path: Path,
    scorecard_path: Path,
) -> dict[str, Any]:
    snap_files = sorted(history_dir.glob("*.json"))
    if not snap_files:
        raise FileNotFoundError(f"No dated snapshots found in {history_dir}")

    snapshots: list[dict[str, Any]] = []
    for path in snap_files:
        raw = json.loads(path.read_text(encoding="utf-8"))
        cov = raw.get("coverage") or {}
        sal = raw.get("salary_summary") or {}
        total_postings = int(cov.get("total_ai_postings") or 0)
        full_jds = int(cov.get("postings_with_full_jd") or 0)
        sal_count = int(sal.get("postings_with_salary") or 0)

        snapshots.append(
            {
                "date": str(raw.get("date") or path.stem),
                "generated_at_utc": str(raw.get("generated_at_utc") or ""),
                "total_companies_audited": int(cov.get("total_companies_audited") or 0),
                "companies_with_verified_public_ats": int(
                    cov.get("companies_with_verified_public_ats") or 0
                ),
                "companies_with_ai_postings": int(cov.get("companies_with_ai_postings") or 0),
                "total_ai_postings": total_postings,
                "postings_with_full_jd": full_jds,
                "full_jd_pct": round((full_jds / total_postings) * 100.0, 1)
                if total_postings
                else 0.0,
                "postings_with_salary": sal_count,
                "salary_pct": round((sal_count / total_postings) * 100.0, 1)
                if total_postings
                else 0.0,
                "median_midpoint_usd": sal.get("median_midpoint_usd"),
                "p25_midpoint_usd": sal.get("p25_midpoint_usd"),
                "p75_midpoint_usd": sal.get("p75_midpoint_usd"),
                "by_job_family": dict(raw.get("by_job_family") or {}),
                "by_job_family_median_usd": dict(sal.get("by_job_family_median_usd") or {}),
                "cloud_ai_stack_mentions": dict(raw.get("cloud_ai_stack_mentions") or {}),
                "legacy_enterprise_mentions": dict(raw.get("legacy_enterprise_mentions") or {}),
                "compliance_mandate_mentions": dict(raw.get("compliance_mandate_mentions") or {}),
            }
        )

    snapshots.sort(key=lambda s: s["date"])

    trends_meta: dict[str, Any] = {}
    if trends_path.exists():
        trends_meta = json.loads(trends_path.read_text(encoding="utf-8"))

    sectors: list[dict[str, Any]] = []
    scorecard_date = snapshots[-1]["date"]
    if scorecard_path.exists():
        sc = json.loads(scorecard_path.read_text(encoding="utf-8"))
        if sc.get("generated_at_utc"):
            scorecard_date = str(sc["generated_at_utc"])[:10]
        latest_total = max(snapshots[-1]["total_ai_postings"], 1)
        for entry in sc.get("sectors") or []:
            posts = int(entry.get("ai_postings") or 0)
            sectors.append(
                {
                    "sector": str(entry.get("sector") or ""),
                    "tier": str(entry.get("opportunity_tier") or "Emerging"),
                    "total_f1000_companies": int(entry.get("total_f1000_companies") or 0),
                    "ai_postings": posts,
                    "share_pct": round((posts / latest_total) * 100.0, 1),
                    "postings_per_verified_company": float(
                        entry.get("postings_per_verified_company") or 0.0
                    ),
                    "top_job_family": str(entry.get("top_job_family") or "\u2014"),
                    "top_cloud_stacks": list(entry.get("top_cloud_stacks") or [])[:3],
                }
            )
        sectors.sort(key=lambda x: (-x["ai_postings"], x["sector"]))

    return {
        "snapshots": snapshots,
        "trends_meta": trends_meta,
        "sectors": sectors,
        "scorecard_date": scorecard_date,
        "first_date": snapshots[0]["date"],
        "latest_date": snapshots[-1]["date"],
        "prev_date": snapshots[-2]["date"] if len(snapshots) >= 2 else snapshots[0]["date"],
    }


def _build_initial_svg(snapshots: list[dict[str, Any]]) -> str:
    """Build deterministic inline SVG plotting all 3 longitudinal series (zero green)."""
    width = 860
    height = 310
    pad_l = 66
    pad_r = 34
    pad_t = 28
    pad_b = 52
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    max_val = max(
        (
            max(
                s["total_ai_postings"],
                s["postings_with_full_jd"],
                s["postings_with_salary"],
            )
            for s in snapshots
        ),
        default=100,
    )
    # Round ceiling up to a clean step
    y_max = max(200, ((max_val + 199) // 200) * 200)
    n = len(snapshots)

    def x_pos(idx: int) -> float:
        if n <= 1:
            return pad_l + plot_w / 2.0
        return pad_l + (plot_w * idx) / (n - 1)

    def y_pos(val: int) -> float:
        return pad_t + plot_h - (plot_h * (val / y_max))

    parts: list[str] = [
        f'<svg id="trends-svg" viewBox="0 0 {width} {height}" width="100%" '
        f'role="img" aria-label="Longitudinal AI hiring trends across dated snapshots">',
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#faf6ee" rx="6" />',
    ]

    # Horizontal gridlines and Y-axis ticks
    for step in range(5):
        val = int(round((y_max * step) / 4))
        y = y_pos(val)
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
            f'stroke="#d5c9b6" stroke-width="1" stroke-dasharray="3,3" />'
        )
        parts.append(
            f'<text x="{pad_l - 10}" y="{y + 4:.1f}" text-anchor="end" '
            f'font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="11" '
            f'fill="#5a5148">{val:,}</text>'
        )

    # X-axis baseline & date labels
    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" '
        f'y2="{pad_t + plot_h}" stroke="#b9aa93" stroke-width="1.5" />'
    )
    for idx, s in enumerate(snapshots):
        x = x_pos(idx)
        parts.append(
            f'<line x1="{x:.1f}" y1="{pad_t + plot_h}" x2="{x:.1f}" '
            f'y2="{pad_t + plot_h + 6}" stroke="#b9aa93" stroke-width="1.2" />'
        )
        parts.append(
            f'<text x="{x:.1f}" y="{pad_t + plot_h + 24}" text-anchor="middle" '
            f'font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="11.5" '
            f'font-weight="600" fill="#1f1b18">{_esc(s["date"])}</text>'
        )

    series_defs = (
        ("total_ai_postings", "Total AI Postings", "#1f1b18", "", 2.8, -12),
        ("postings_with_full_jd", "Full-JD Coverage", "#9a4a22", "", 2.6, 16),
        ("postings_with_salary", "Disclosed Salaries", "#783717", "6,4", 2.2, 16),
    )

    for key, _label, color, dash, stroke_w, dy in series_defs:
        pts = [(x_pos(i), y_pos(s[key]), s[key]) for i, s in enumerate(snapshots)]
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y, _ in pts)
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        parts.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="{stroke_w}"'
            f'{dash_attr} points="{poly}" />'
        )
        for x, y, val in pts:
            fill = "#faf6ee" if dash else color
            parts.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{fill}" '
                f'stroke="{color}" stroke-width="2.2" />'
            )
            label_y = max(pad_t + 12, min(pad_t + plot_h - 6, y + dy))
            parts.append(
                f'<text x="{x:.1f}" y="{label_y:.1f}" text-anchor="middle" '
                f'font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="11" '
                f'font-weight="700" fill="{color}">{val:,}</text>'
            )

    parts.append("</svg>")
    return "\n".join(parts)


def _render_initial_jf_rows(
    prev_snap: dict[str, Any],
    curr_snap: dict[str, Any],
) -> str:
    prev_map = prev_snap["by_job_family"]
    curr_map = curr_snap["by_job_family"]
    sal_map = curr_snap["by_job_family_median_usd"]
    total_curr = max(curr_snap["total_ai_postings"], 1)

    all_keys = list(JOB_FAMILY_ORDER)
    for k in sorted(set(prev_map) | set(curr_map)):
        if k not in all_keys:
            all_keys.append(k)

    rows_data = []
    max_abs_delta = 1
    for jf in all_keys:
        p = int(prev_map.get(jf, 0))
        c = int(curr_map.get(jf, 0))
        d = c - p
        if abs(d) > max_abs_delta:
            max_abs_delta = abs(d)
        sal_info = sal_map.get(jf) or {}
        rows_data.append(
            {
                "name": jf,
                "prev": p,
                "curr": c,
                "delta": d,
                "share": round((c / total_curr) * 100.0, 1),
                "median_usd": sal_info.get("median_usd"),
                "sal_count": sal_info.get("count", 0),
            }
        )

    rows_data.sort(key=lambda r: (-r["delta"], -r["curr"], r["name"]))
    out: list[str] = []
    for r in rows_data:
        bar_pct = round((abs(r["delta"]) / max_abs_delta) * 100.0, 1) if r["delta"] != 0 else 0.0
        delta_cls = "delta-up" if r["delta"] > 0 else ("delta-down" if r["delta"] < 0 else "delta-flat")
        bar_cls = "bar-rust" if r["delta"] >= 0 else "bar-ink"
        med_str = (
            f'{_fmt_usd(r["median_usd"])} <span class="muted-small">(n={r["sal_count"]})</span>'
            if r["median_usd"] is not None
            else '<span class="muted-small">Not disclosed</span>'
        )
        out.append(
            f"<tr>"
            f'<td class="jf-name">{_esc(r["name"])}</td>'
            f'<td class="num">{r["prev"]:,}</td>'
            f'<td class="num"><strong>{r["curr"]:,}</strong></td>'
            f'<td class="num {delta_cls}">{_esc(_fmt_delta(r["delta"]))}</td>'
            f'<td class="num">{r["share"]:.1f}%</td>'
            f'<td class="num">{med_str}</td>'
            f'<td class="bar-cell"><div class="bar-track">'
            f'<div class="bar-fill {bar_cls}" style="width:{bar_pct:.1f}%"></div>'
            f"</div></td>"
            f"</tr>"
        )
    return "\n".join(out)


def _render_sector_rows(sectors: list[dict[str, Any]]) -> str:
    if not sectors:
        return '<tr><td colspan="7" class="muted-small">Sector scorecard not available.</td></tr>'
    max_posts = max((s["ai_postings"] for s in sectors), default=1)
    out: list[str] = []
    for idx, s in enumerate(sectors[:12], start=1):
        bar_pct = round((s["ai_postings"] / max(max_posts, 1)) * 100.0, 1)
        tier_cls = "tier-high" if s["tier"] == "High Signal" else "tier-emerging"
        stacks = ", ".join(s["top_cloud_stacks"]) if s["top_cloud_stacks"] else "\u2014"
        out.append(
            f"<tr>"
            f'<td class="num muted-small">{idx:02d}</td>'
            f'<td><strong>{_esc(s["sector"])}</strong> '
            f'<span class="tier-badge {tier_cls}">{_esc(s["tier"])}</span></td>'
            f'<td class="num">{s["total_f1000_companies"]:,}</td>'
            f'<td class="num"><strong>{s["ai_postings"]:,}</strong></td>'
            f'<td class="num">{s["share_pct"]:.1f}%</td>'
            f'<td class="muted-small">{_esc(stacks)}</td>'
            f'<td class="bar-cell"><div class="bar-track">'
            f'<div class="bar-fill bar-rust" style="width:{bar_pct:.1f}%"></div>'
            f"</div></td>"
            f"</tr>"
        )
    return "\n".join(out)


def _render_snapshot_ledger_rows(snapshots: list[dict[str, Any]]) -> str:
    out: list[str] = []
    for idx, s in enumerate(snapshots):
        prev = snapshots[idx - 1] if idx > 0 else None
        p_delta = s["total_ai_postings"] - prev["total_ai_postings"] if prev else None
        jd_delta = s["postings_with_full_jd"] - prev["postings_with_full_jd"] if prev else None
        sal_delta = s["postings_with_salary"] - prev["postings_with_salary"] if prev else None

        p_badge = (
            f' <span class="muted-small">({_esc(_fmt_delta(p_delta))})</span>'
            if p_delta is not None
            else ' <span class="muted-small">(baseline)</span>'
        )
        jd_badge = (
            f' <span class="muted-small">({_esc(_fmt_delta(jd_delta))})</span>'
            if jd_delta is not None
            else ""
        )
        sal_badge = (
            f' <span class="muted-small">({_esc(_fmt_delta(sal_delta))})</span>'
            if sal_delta is not None
            else ""
        )
        out.append(
            f"<tr>"
            f'<td class="mono"><strong>{_esc(s["date"])}</strong></td>'
            f'<td class="num">{s["companies_with_verified_public_ats"]:,}</td>'
            f'<td class="num">{s["companies_with_ai_postings"]:,}</td>'
            f'<td class="num"><strong>{s["total_ai_postings"]:,}</strong>{p_badge}</td>'
            f'<td class="num">{s["postings_with_full_jd"]:,}{jd_badge}</td>'
            f'<td class="num">{s["full_jd_pct"]:.1f}%</td>'
            f'<td class="num">{s["postings_with_salary"]:,}{sal_badge}</td>'
            f'<td class="num">{_esc(_fmt_usd(s["median_midpoint_usd"]))}</td>'
            f"</tr>"
        )
    return "\n".join(out)


def render_html(data: dict[str, Any]) -> str:
    snapshots: list[dict[str, Any]] = data["snapshots"]
    sectors: list[dict[str, Any]] = data["sectors"]
    latest = snapshots[-1]
    prev = snapshots[-2] if len(snapshots) >= 2 else snapshots[0]
    first = snapshots[0]

    postings_delta = latest["total_ai_postings"] - prev["total_ai_postings"]
    full_jd_delta = latest["postings_with_full_jd"] - prev["postings_with_full_jd"]
    salary_delta = latest["postings_with_salary"] - prev["postings_with_salary"]
    median_delta = (
        int(latest["median_midpoint_usd"]) - int(prev["median_midpoint_usd"])
        if latest["median_midpoint_usd"] is not None and prev["median_midpoint_usd"] is not None
        else None
    )
    hiring_delta = latest["companies_with_ai_postings"] - prev["companies_with_ai_postings"]

    from_options = "\n".join(
        f'<option value="{idx}"{" selected" if idx == max(0, len(snapshots) - 2) else ""}>'
        f'{_esc(s["date"])}</option>'
        for idx, s in enumerate(snapshots)
    )
    to_options = "\n".join(
        f'<option value="{idx}"{" selected" if idx == len(snapshots) - 1 else ""}>'
        f'{_esc(s["date"])}</option>'
        for idx, s in enumerate(snapshots)
    )

    initial_svg = _build_initial_svg(snapshots)
    initial_jf_rows = _render_initial_jf_rows(prev, latest)
    sector_rows = _render_sector_rows(sectors)
    ledger_rows = _render_snapshot_ledger_rows(snapshots)

    embedded_payload = _safe_json_for_script(
        {
            "snapshots": snapshots,
            "jobFamilyOrder": list(JOB_FAMILY_ORDER),
        }
    )

    repo_url = f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}"
    trends_json_url = f"{repo_url}/blob/main/data/trend_deltas.json"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Fortune 1000 Longitudinal AI Hiring Trends — Signal Desk</title>
<meta name="description" content="Zero-CDN Signal Desk longitudinal tracker of Fortune 1000 AI postings, full-JD enrichment, disclosed salary coverage, and Job Family (JF01-JF12) deltas across dated snapshots." />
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

  .control-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    margin-bottom: 14px;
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

  .compare-controls {{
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
    font-size: 11.5px;
    color: var(--ink-muted);
  }}

  .snap-select {{
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    padding: 6px 10px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
  }}

  .snap-select:focus {{
    outline: 2px solid var(--rust);
    outline-offset: 1px;
  }}

  .legend-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    font-family: var(--font-mono);
    font-size: 11.5px;
    color: var(--ink-muted);
    margin-bottom: 10px;
  }}

  .legend-item {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
  }}

  .swatch {{
    display: inline-block;
    width: 18px;
    height: 3px;
    border-radius: 2px;
  }}

  .swatch-ink {{ background: var(--ink); }}
  .swatch-rust {{ background: var(--rust); }}
  .swatch-dashed {{
    background: repeating-linear-gradient(
      90deg,
      var(--rust-dark) 0,
      var(--rust-dark) 5px,
      transparent 5px,
      transparent 9px
    );
  }}

  .chart-frame {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-radius: 6px;
    padding: 8px;
    margin-bottom: 16px;
    overflow-x: auto;
  }}

  .chart-frame svg {{
    display: block;
    min-width: 580px;
    height: auto;
  }}

  .delta-strip {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 8px;
    margin-bottom: 16px;
  }}

  @media (max-width: 860px) {{
    .delta-strip {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  }}
  @media (max-width: 540px) {{
    .delta-strip {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}

  .delta-box {{
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 5px;
    padding: 9px 11px;
  }}

  .delta-box.delta-highlight {{
    border-color: rgba(154, 74, 34, 0.45);
    background: rgba(154, 74, 34, 0.06);
  }}

  .delta-lbl {{
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-muted);
    margin-bottom: 2px;
  }}

  .delta-val {{
    font-family: var(--font-serif);
    font-size: 1.2rem;
    font-weight: 700;
    color: var(--ink);
    font-variant-numeric: tabular-nums;
  }}

  .delta-sub {{
    font-family: var(--font-mono);
    font-size: 10.5px;
    color: var(--ink-faint);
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
    padding: 8px 10px;
    border-bottom: 2px solid var(--rule-strong);
    white-space: nowrap;
  }}

  th.num, td.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  td {{
    padding: 8px 10px;
    border-bottom: 1px solid var(--rule);
    vertical-align: middle;
  }}

  tbody tr:hover {{
    background: rgba(154, 74, 34, 0.05);
  }}

  .mono {{
    font-family: var(--font-mono);
    font-size: 12px;
  }}

  .jf-name {{
    font-weight: 600;
    color: var(--ink);
  }}

  .muted-small {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-faint);
  }}

  .delta-up {{
    color: var(--rust-dark);
    font-weight: 700;
    font-family: var(--font-mono);
  }}

  .delta-down {{
    color: var(--ink-muted);
    font-weight: 700;
    font-family: var(--font-mono);
  }}

  .delta-flat {{
    color: var(--ink-faint);
    font-family: var(--font-mono);
  }}

  .bar-cell {{
    width: 140px;
    min-width: 100px;
  }}

  .bar-track {{
    width: 100%;
    height: 8px;
    background: var(--paper-inset);
    border: 1px solid var(--rule);
    border-radius: 999px;
    overflow: hidden;
  }}

  .bar-fill {{
    height: 100%;
    border-radius: 999px;
  }}

  .bar-rust {{ background: var(--rust); }}
  .bar-ink {{ background: var(--ink); }}

  .tier-badge {{
    display: inline-block;
    font-family: var(--font-mono);
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    padding: 2px 6px;
    border-radius: 3px;
    margin-left: 6px;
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
      <div class="eyebrow">Signal Desk · Longitudinal Hiring Trends · {_esc(data['first_date'])} → {_esc(data['latest_date'])}</div>
      <h1>Fortune 1000 Longitudinal AI Hiring Trends</h1>
      <p class="subtitle">
        Dated snapshot ledger across {len(snapshots)} Fortune 1000 audit checkpoints ({_esc(data['first_date'])} through {_esc(data['latest_date'])}),
        tracking {latest['total_ai_postings']:,} live AI postings, {latest['postings_with_full_jd']:,} full job descriptions ({latest['full_jd_pct']:.1f}%),
        and {latest['postings_with_salary']:,} disclosed USD salary bands. Zero external CDNs.
      </p>
    </div>
    <nav class="nav-links" aria-label="Desk navigation">
      <a class="btn" href="index.html">← Live Dashboard</a>
      <a class="btn" href="briefing.html">Executive Briefing</a>
      <a class="btn" href="target-briefs.html">Target Briefs</a>
      <a class="btn" href="sectors.html">Sector Matrix</a>
      <a class="btn" href="company-lookup.html">1,000-Company Lookup</a>
    </nav>
  </header>

  <section class="kpi-grid" aria-label="Latest longitudinal metrics">
    <div class="kpi">
      <div class="kpi-label">Dated Snapshots</div>
      <div class="kpi-val">{len(snapshots)}</div>
      <div class="kpi-sub">{_esc(first['date'])} → {_esc(latest['date'])}</div>
    </div>
    <div class="kpi kpi-rust">
      <div class="kpi-label">Total AI Postings</div>
      <div class="kpi-val">{latest['total_ai_postings']:,}</div>
      <div class="kpi-sub">{_esc(_fmt_delta(postings_delta))} vs {_esc(prev['date'])}</div>
    </div>
    <div class="kpi kpi-rust">
      <div class="kpi-label">Full-JD Coverage</div>
      <div class="kpi-val">{latest['postings_with_full_jd']:,}</div>
      <div class="kpi-sub">{latest['full_jd_pct']:.1f}% · {_esc(_fmt_delta(full_jd_delta))} vs prev</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Disclosed Salaries</div>
      <div class="kpi-val">{latest['postings_with_salary']:,}</div>
      <div class="kpi-sub">{latest['salary_pct']:.1f}% · {_esc(_fmt_delta(salary_delta))} vs prev</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Disclosed Median Base</div>
      <div class="kpi-val">{_esc(_fmt_usd(latest['median_midpoint_usd']))}</div>
      <div class="kpi-sub">{_esc(_fmt_delta(median_delta, usd=True))} vs {_esc(prev['date'])}</div>
    </div>
  </section>

  <section class="panel" aria-label="Longitudinal trajectory chart">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 1 · Multi-Snapshot Trajectory</div>
        <h2>Postings, Full-JD Coverage &amp; Disclosed Salary Trajectory</h2>
        <p class="panel-note">
          Switch between the combined 3-series trajectory or isolate an individual metric to inspect exact checkpoint values.
        </p>
      </div>
      <div class="pill-group" role="group" aria-label="Select chart metric">
        <button type="button" class="pill-btn active" data-metric="all">All 3 Series</button>
        <button type="button" class="pill-btn" data-metric="total_ai_postings">Total Postings</button>
        <button type="button" class="pill-btn" data-metric="postings_with_full_jd">Full JDs</button>
        <button type="button" class="pill-btn" data-metric="postings_with_salary">Disclosed Salaries</button>
      </div>
    </div>

    <div class="legend-row" id="chart-legend">
      <span class="legend-item"><span class="swatch swatch-ink"></span>Total AI Postings</span>
      <span class="legend-item"><span class="swatch swatch-rust"></span>Full-JD Coverage</span>
      <span class="legend-item"><span class="swatch swatch-dashed"></span>Disclosed Salaries</span>
    </div>

    <div class="chart-frame" id="chart-container">
      {initial_svg}
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Snapshot Date</th>
            <th class="num">Verified ATS</th>
            <th class="num">Hiring Enterprises</th>
            <th class="num">Total AI Postings</th>
            <th class="num">Full JDs</th>
            <th class="num">JD %</th>
            <th class="num">Disclosed Salaries</th>
            <th class="num">Median Base USD</th>
          </tr>
        </thead>
        <tbody>
          {ledger_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section class="panel" aria-label="Snapshot comparison and Job Families delta table">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 2 · Snapshot-to-Snapshot Comparison</div>
        <h2>Job Families (JF01–JF12) Delta Matrix</h2>
        <p class="panel-note" id="compare-caption">
          Comparing {_esc(prev['date'])} → {_esc(latest['date'])} across all 12 standardized AI job families.
        </p>
      </div>
      <div class="compare-controls">
        <label class="select-wrap" for="from-select">
          <span>From</span>
          <select id="from-select" class="snap-select" aria-label="Baseline snapshot date">
            {from_options}
          </select>
        </label>
        <label class="select-wrap" for="to-select">
          <span>To</span>
          <select id="to-select" class="snap-select" aria-label="Comparison snapshot date">
            {to_options}
          </select>
        </label>
        <button type="button" class="pill-btn" id="preset-latest">Latest WoW</button>
        <button type="button" class="pill-btn" id="preset-full">Full Span</button>
      </div>
    </div>

    <div class="delta-strip" id="compare-delta-strip">
      <div class="delta-box delta-highlight">
        <div class="delta-lbl">Postings Δ</div>
        <div class="delta-val" id="cmp-postings">{_esc(_fmt_delta(postings_delta))}</div>
        <div class="delta-sub" id="cmp-postings-sub">{prev['total_ai_postings']:,} → {latest['total_ai_postings']:,}</div>
      </div>
      <div class="delta-box delta-highlight">
        <div class="delta-lbl">Full JDs Δ</div>
        <div class="delta-val" id="cmp-fulljd">{_esc(_fmt_delta(full_jd_delta))}</div>
        <div class="delta-sub" id="cmp-fulljd-sub">{prev['postings_with_full_jd']:,} → {latest['postings_with_full_jd']:,}</div>
      </div>
      <div class="delta-box">
        <div class="delta-lbl">Disclosed Salaries Δ</div>
        <div class="delta-val" id="cmp-salary">{_esc(_fmt_delta(salary_delta))}</div>
        <div class="delta-sub" id="cmp-salary-sub">{prev['postings_with_salary']:,} → {latest['postings_with_salary']:,}</div>
      </div>
      <div class="delta-box">
        <div class="delta-lbl">Hiring Enterprises Δ</div>
        <div class="delta-val" id="cmp-hiring">{_esc(_fmt_delta(hiring_delta))}</div>
        <div class="delta-sub" id="cmp-hiring-sub">{prev['companies_with_ai_postings']:,} → {latest['companies_with_ai_postings']:,}</div>
      </div>
      <div class="delta-box">
        <div class="delta-lbl">Median Base Δ</div>
        <div class="delta-val" id="cmp-median">{_esc(_fmt_delta(median_delta, usd=True))}</div>
        <div class="delta-sub" id="cmp-median-sub">{_esc(_fmt_usd(prev['median_midpoint_usd']))} → {_esc(_fmt_usd(latest['median_midpoint_usd']))}</div>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Job Family (JF01–JF12)</th>
            <th class="num" id="th-from">{_esc(prev['date'])}</th>
            <th class="num" id="th-to">{_esc(latest['date'])}</th>
            <th class="num">Net Δ</th>
            <th class="num">Share (To)</th>
            <th class="num">Disclosed Median (To)</th>
            <th class="bar-cell">Delta Magnitude</th>
          </tr>
        </thead>
        <tbody id="jf-tbody">
          {initial_jf_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section class="panel" aria-label="Technical stack, legacy systems, and compliance shifts">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 3 · Skill &amp; Governance Signal Shifts</div>
        <h2>Stack, Legacy Enterprise &amp; Compliance Mentions Delta</h2>
        <p class="panel-note">
          Updates dynamically with the active From → To snapshot pair selected above.
        </p>
      </div>
      <div class="pill-group" role="group" aria-label="Select mention category">
        <button type="button" class="pill-btn active" data-tagcat="cloud_ai_stack_mentions">Cloud AI Stack</button>
        <button type="button" class="pill-btn" data-tagcat="legacy_enterprise_mentions">Legacy Systems</button>
        <button type="button" class="pill-btn" data-tagcat="compliance_mandate_mentions">Compliance Mandates</button>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Signal / Technology</th>
            <th class="num" id="th-tag-from">{_esc(prev['date'])}</th>
            <th class="num" id="th-tag-to">{_esc(latest['date'])}</th>
            <th class="num">Net Δ</th>
            <th class="bar-cell">Delta Magnitude</th>
          </tr>
        </thead>
        <tbody id="tag-tbody">
          <tr><td colspan="5" class="muted-small">Populated from dated snapshots.</td></tr>
        </tbody>
      </table>
    </div>
  </section>

  <section class="panel" aria-label="Top sectors concentration">
    <div class="panel-head">
      <div>
        <div class="panel-kicker">Part 4 · Top Sectors Concentration ({_esc(data['scorecard_date'])})</div>
        <h2>Top Fortune 1000 Sectors by Live AI Postings</h2>
        <p class="panel-note">
          Top 12 sectors from <code>data/sector_scorecard.json</code> (latest verified checkpoint).
          See <a href="sectors.html">Sector Matrix</a> for all 21 sectors and full compensation bands.
        </p>
      </div>
    </div>

    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th class="num">#</th>
            <th>Sector</th>
            <th class="num">F1000 Cos.</th>
            <th class="num">AI Postings</th>
            <th class="num">Corpus Share</th>
            <th>Leading Cloud AI Stacks</th>
            <th class="bar-cell">Volume</th>
          </tr>
        </thead>
        <tbody>
          {sector_rows}
        </tbody>
      </table>
    </div>
  </section>

  <footer class="boundary-footer">
    <h2>What This Does Not Show</h2>
    <ul>
      <li><strong>Audit coverage expansion vs. organic market growth:</strong> The jump from 129 postings on 2026-12-26 (95 verified ATS) to 1,203 postings on 2027-01-02 (1,000 verified coverage via public ATS + LinkedIn gap-fill and full-JD enrichment) reflects ingestion expansion and fuller description parsing, not a 9x single-week surge in Fortune 1000 AI headcount.</li>
      <li><strong>Per-sector historical time series:</strong> The <code>fortune1000.snapshot.v1</code> history schema records longitudinal totals for Job Families (JF01–JF12), Cloud AI Stacks, Legacy Systems, and Compliance Mandates across all dated checkpoints, whereas Part 4 displays latest-checkpoint sector concentration from <code>data/sector_scorecard.json</code> rather than backfilled sector deltas.</li>
      <li><strong>Compensation mix effects &amp; equity exclusion:</strong> Shifts in disclosed median base (e.g., $209,080 at n=34 on 2026-12-26 vs. $173,200 at n=307 on 2027-01-02) reflect broader enterprise role sampling as more full JDs were parsed. Disclosed figures cover base-salary midpoints only and exclude RSUs, annual bonuses, and sign-on equity.</li>
      <li><strong>Internal transfers &amp; private portals:</strong> Requisitions filled internally, confidential executive searches, and roles hosted behind strict WAF/anti-bot walls are not counted in public snapshot totals.</li>
    </ul>
    <p class="colophon">
      Signal Desk · Zero-CDN Static Build · Generated deterministically from <code>data/history/*.json</code>, <code>data/trend_deltas.json</code>, and <code>data/sector_scorecard.json</code> ·
      <a href="{_esc(trends_json_url)}" target="_blank" rel="noopener noreferrer">trend_deltas.json ↗</a> ·
      <a href="{_esc(repo_url)}" target="_blank" rel="noopener noreferrer">{_esc(GITHUB_OWNER)}/{_esc(REPO_NAME)} ↗</a>
    </p>
  </footer>
</main>

<script id="trends-data" type="application/json">{embedded_payload}</script>
<script>
(function () {{
  var payloadEl = document.getElementById("trends-data");
  if (!payloadEl) return;
  var DATA = JSON.parse(payloadEl.textContent || "{{}}");
  var SNAPS = DATA.snapshots || [];
  var JF_ORDER = DATA.jobFamilyOrder || [];
  if (!SNAPS.length) return;

  var activeMetric = "all";
  var activeTagCat = "cloud_ai_stack_mentions";

  var chartContainer = document.getElementById("chart-container");
  var chartLegend = document.getElementById("chart-legend");
  var fromSelect = document.getElementById("from-select");
  var toSelect = document.getElementById("to-select");
  var presetLatest = document.getElementById("preset-latest");
  var presetFull = document.getElementById("preset-full");
  var metricBtns = Array.prototype.slice.call(document.querySelectorAll("[data-metric]"));
  var tagBtns = Array.prototype.slice.call(document.querySelectorAll("[data-tagcat]"));

  function escHtml(str) {{
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }}

  function fmtInt(n) {{
    if (n === null || n === undefined || isNaN(n)) return "\u2014";
    return Number(n).toLocaleString("en-US");
  }}

  function fmtUsd(n) {{
    if (n === null || n === undefined || isNaN(n)) return "\u2014";
    return "$" + Number(n).toLocaleString("en-US");
  }}

  function fmtDelta(n, isUsd) {{
    if (n === null || n === undefined || isNaN(n)) return "\u2014";
    var v = Number(n);
    if (v === 0) return isUsd ? "$0" : "0";
    var sign = v > 0 ? "+" : "-";
    var body = Math.abs(v).toLocaleString("en-US");
    return sign + (isUsd ? "$" : "") + body;
  }}

  var SERIES_META = {{
    total_ai_postings: {{ label: "Total AI Postings", color: "#1f1b18", dash: "", dy: -12 }},
    postings_with_full_jd: {{ label: "Full-JD Coverage", color: "#9a4a22", dash: "", dy: 16 }},
    postings_with_salary: {{ label: "Disclosed Salaries", color: "#783717", dash: "6,4", dy: 16 }}
  }};

  function renderChart() {{
    var width = 860;
    var height = 310;
    var padL = 66;
    var padR = 34;
    var padT = 28;
    var padB = 52;
    var plotW = width - padL - padR;
    var plotH = height - padT - padB;

    var keys = activeMetric === "all"
      ? ["total_ai_postings", "postings_with_full_jd", "postings_with_salary"]
      : [activeMetric];

    var maxVal = 10;
    SNAPS.forEach(function (s) {{
      keys.forEach(function (k) {{
        if ((s[k] || 0) > maxVal) maxVal = s[k] || 0;
      }});
    }});

    var stepUnit = maxVal > 600 ? 200 : (maxVal > 200 ? 100 : 50);
    var yMax = Math.max(stepUnit * 2, Math.ceil(maxVal / stepUnit) * stepUnit);
    var n = SNAPS.length;

    function xPos(i) {{
      return n <= 1 ? padL + plotW / 2 : padL + (plotW * i) / (n - 1);
    }}
    function yPos(val) {{
      return padT + plotH - plotH * (val / yMax);
    }}

    var svg = [];
    svg.push(
      '<svg id="trends-svg" viewBox="0 0 ' + width + ' ' + height + '" width="100%" ' +
      'role="img" aria-label="Longitudinal AI hiring trends chart">'
    );
    svg.push('<rect x="0" y="0" width="' + width + '" height="' + height + '" fill="#faf6ee" rx="6" />');

    for (var g = 0; g <= 4; g++) {{
      var gv = Math.round((yMax * g) / 4);
      var gy = yPos(gv);
      svg.push(
        '<line x1="' + padL + '" y1="' + gy.toFixed(1) + '" x2="' + (width - padR) +
        '" y2="' + gy.toFixed(1) + '" stroke="#d5c9b6" stroke-width="1" stroke-dasharray="3,3" />'
      );
      svg.push(
        '<text x="' + (padL - 10) + '" y="' + (gy + 4).toFixed(1) + '" text-anchor="end" ' +
        'font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="11" fill="#5a5148">' +
        fmtInt(gv) + '</text>'
      );
    }}

    svg.push(
      '<line x1="' + padL + '" y1="' + (padT + plotH) + '" x2="' + (width - padR) +
      '" y2="' + (padT + plotH) + '" stroke="#b9aa93" stroke-width="1.5" />'
    );

    SNAPS.forEach(function (s, idx) {{
      var x = xPos(idx);
      svg.push(
        '<line x1="' + x.toFixed(1) + '" y1="' + (padT + plotH) + '" x2="' + x.toFixed(1) +
        '" y2="' + (padT + plotH + 6) + '" stroke="#b9aa93" stroke-width="1.2" />'
      );
      svg.push(
        '<text x="' + x.toFixed(1) + '" y="' + (padT + plotH + 24) + '" text-anchor="middle" ' +
        'font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="11.5" font-weight="600" fill="#1f1b18">' +
        escHtml(s.date) + '</text>'
      );
    }});

    if (keys.length === 1) {{
      var k0 = keys[0];
      var m0 = SERIES_META[k0];
      var areaPts = [];
      SNAPS.forEach(function (s, i) {{
        areaPts.push(xPos(i).toFixed(1) + "," + yPos(s[k0] || 0).toFixed(1));
      }});
      areaPts.push(xPos(n - 1).toFixed(1) + "," + (padT + plotH));
      areaPts.push(xPos(0).toFixed(1) + "," + (padT + plotH));
      svg.push(
        '<polygon points="' + areaPts.join(" ") + '" fill="' + m0.color + '" fill-opacity="0.09" />'
      );
    }}

    keys.forEach(function (k) {{
      var meta = SERIES_META[k];
      var pts = SNAPS.map(function (s, i) {{
        return {{ x: xPos(i), y: yPos(s[k] || 0), v: s[k] || 0 }};
      }});
      var poly = pts.map(function (p) {{ return p.x.toFixed(1) + "," + p.y.toFixed(1); }}).join(" ");
      var dashAttr = meta.dash ? ' stroke-dasharray="' + meta.dash + '"' : "";
      svg.push(
        '<polyline fill="none" stroke="' + meta.color + '" stroke-width="2.8"' +
        dashAttr + ' points="' + poly + '" />'
      );
      pts.forEach(function (p) {{
        var fill = meta.dash ? "#faf6ee" : meta.color;
        var dy = keys.length === 1 ? -12 : meta.dy;
        var ly = Math.max(padT + 12, Math.min(padT + plotH - 6, p.y + dy));
        svg.push(
          '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="5" fill="' + fill +
          '" stroke="' + meta.color + '" stroke-width="2.2" />'
        );
        svg.push(
          '<text x="' + p.x.toFixed(1) + '" y="' + ly.toFixed(1) + '" text-anchor="middle" ' +
          'font-family="ui-monospace,SFMono-Regular,Menlo,monospace" font-size="11" font-weight="700" fill="' +
          meta.color + '">' + fmtInt(p.v) + '</text>'
        );
      }});
    }});

    svg.push("</svg>");
    chartContainer.innerHTML = svg.join("");

    if (chartLegend) {{
      chartLegend.innerHTML = keys.map(function (k) {{
        var meta = SERIES_META[k];
        var swCls = k === "total_ai_postings" ? "swatch-ink" : (k === "postings_with_full_jd" ? "swatch-rust" : "swatch-dashed");
        return '<span class="legend-item"><span class="swatch ' + swCls + '"></span>' + escHtml(meta.label) + '</span>';
      }}).join("");
    }}
  }}

  function renderComparison() {{
    var fromIdx = parseInt(fromSelect.value, 10);
    var toIdx = parseInt(toSelect.value, 10);
    if (isNaN(fromIdx) || fromIdx < 0 || fromIdx >= SNAPS.length) fromIdx = 0;
    if (isNaN(toIdx) || toIdx < 0 || toIdx >= SNAPS.length) toIdx = SNAPS.length - 1;

    var sFrom = SNAPS[fromIdx];
    var sTo = SNAPS[toIdx];

    var pDelta = (sTo.total_ai_postings || 0) - (sFrom.total_ai_postings || 0);
    var jdDelta = (sTo.postings_with_full_jd || 0) - (sFrom.postings_with_full_jd || 0);
    var salDelta = (sTo.postings_with_salary || 0) - (sFrom.postings_with_salary || 0);
    var hireDelta = (sTo.companies_with_ai_postings || 0) - (sFrom.companies_with_ai_postings || 0);
    var medDelta = (sTo.median_midpoint_usd != null && sFrom.median_midpoint_usd != null)
      ? (sTo.median_midpoint_usd - sFrom.median_midpoint_usd)
      : null;

    document.getElementById("compare-caption").textContent =
      "Comparing " + sFrom.date + " \u2192 " + sTo.date + " across all 12 standardized AI job families.";
    document.getElementById("th-from").textContent = sFrom.date;
    document.getElementById("th-to").textContent = sTo.date;
    document.getElementById("th-tag-from").textContent = sFrom.date;
    document.getElementById("th-tag-to").textContent = sTo.date;

    document.getElementById("cmp-postings").textContent = fmtDelta(pDelta, false);
    document.getElementById("cmp-postings-sub").textContent = fmtInt(sFrom.total_ai_postings) + " \u2192 " + fmtInt(sTo.total_ai_postings);
    document.getElementById("cmp-fulljd").textContent = fmtDelta(jdDelta, false);
    document.getElementById("cmp-fulljd-sub").textContent = fmtInt(sFrom.postings_with_full_jd) + " \u2192 " + fmtInt(sTo.postings_with_full_jd);
    document.getElementById("cmp-salary").textContent = fmtDelta(salDelta, false);
    document.getElementById("cmp-salary-sub").textContent = fmtInt(sFrom.postings_with_salary) + " \u2192 " + fmtInt(sTo.postings_with_salary);
    document.getElementById("cmp-hiring").textContent = fmtDelta(hireDelta, false);
    document.getElementById("cmp-hiring-sub").textContent = fmtInt(sFrom.companies_with_ai_postings) + " \u2192 " + fmtInt(sTo.companies_with_ai_postings);
    document.getElementById("cmp-median").textContent = fmtDelta(medDelta, true);
    document.getElementById("cmp-median-sub").textContent = fmtUsd(sFrom.median_midpoint_usd) + " \u2192 " + fmtUsd(sTo.median_midpoint_usd);

    // Job Families (JF01-JF12)
    var prevMap = sFrom.by_job_family || {{}};
    var currMap = sTo.by_job_family || {{}};
    var salMap = sTo.by_job_family_median_usd || {{}};
    var totalTo = Math.max(sTo.total_ai_postings || 1, 1);

    var keys = JF_ORDER.slice();
    Object.keys(prevMap).concat(Object.keys(currMap)).forEach(function (k) {{
      if (keys.indexOf(k) === -1) keys.push(k);
    }});

    var rows = keys.map(function (k) {{
      var p = prevMap[k] || 0;
      var c = currMap[k] || 0;
      var d = c - p;
      var si = salMap[k] || null;
      return {{
        name: k,
        prev: p,
        curr: c,
        delta: d,
        share: ((c / totalTo) * 100).toFixed(1),
        med: si ? si.median_usd : null,
        sc: si ? si.count : 0
      }};
    }});

    var maxAbs = 1;
    rows.forEach(function (r) {{
      if (Math.abs(r.delta) > maxAbs) maxAbs = Math.abs(r.delta);
    }});

    rows.sort(function (a, b) {{
      if (b.delta !== a.delta) return b.delta - a.delta;
      if (b.curr !== a.curr) return b.curr - a.curr;
      return a.name.localeCompare(b.name);
    }});

    document.getElementById("jf-tbody").innerHTML = rows.map(function (r) {{
      var pct = r.delta === 0 ? 0 : ((Math.abs(r.delta) / maxAbs) * 100).toFixed(1);
      var dCls = r.delta > 0 ? "delta-up" : (r.delta < 0 ? "delta-down" : "delta-flat");
      var bCls = r.delta >= 0 ? "bar-rust" : "bar-ink";
      var medHtml = r.med != null
        ? fmtUsd(r.med) + ' <span class="muted-small">(n=' + r.sc + ')</span>'
        : '<span class="muted-small">Not disclosed</span>';
      return (
        "<tr>" +
        '<td class="jf-name">' + escHtml(r.name) + "</td>" +
        '<td class="num">' + fmtInt(r.prev) + "</td>" +
        '<td class="num"><strong>' + fmtInt(r.curr) + "</strong></td>" +
        '<td class="num ' + dCls + '">' + escHtml(fmtDelta(r.delta, false)) + "</td>" +
        '<td class="num">' + r.share + "%</td>" +
        '<td class="num">' + medHtml + "</td>" +
        '<td class="bar-cell"><div class="bar-track"><div class="bar-fill ' + bCls + '" style="width:' + pct + '%"></div></div></td>' +
        "</tr>"
      );
    }}).join("");

    // Tag / Mention category deltas
    var tFrom = sFrom[activeTagCat] || {{}};
    var tTo = sTo[activeTagCat] || {{}};
    var tKeysMap = {{}};
    Object.keys(tFrom).forEach(function (k) {{ tKeysMap[k] = true; }});
    Object.keys(tTo).forEach(function (k) {{ tKeysMap[k] = true; }});
    var tRows = Object.keys(tKeysMap).map(function (k) {{
      var p = tFrom[k] || 0;
      var c = tTo[k] || 0;
      return {{ name: k, prev: p, curr: c, delta: c - p }};
    }});
    var tMaxAbs = 1;
    tRows.forEach(function (r) {{
      if (Math.abs(r.delta) > tMaxAbs) tMaxAbs = Math.abs(r.delta);
    }});
    tRows.sort(function (a, b) {{
      if (b.delta !== a.delta) return b.delta - a.delta;
      if (b.curr !== a.curr) return b.curr - a.curr;
      return a.name.localeCompare(b.name);
    }});

    document.getElementById("tag-tbody").innerHTML = tRows.map(function (r) {{
      var pct = r.delta === 0 ? 0 : ((Math.abs(r.delta) / tMaxAbs) * 100).toFixed(1);
      var dCls = r.delta > 0 ? "delta-up" : (r.delta < 0 ? "delta-down" : "delta-flat");
      var bCls = r.delta >= 0 ? "bar-rust" : "bar-ink";
      return (
        "<tr>" +
        '<td class="jf-name">' + escHtml(r.name) + "</td>" +
        '<td class="num">' + fmtInt(r.prev) + "</td>" +
        '<td class="num"><strong>' + fmtInt(r.curr) + "</strong></td>" +
        '<td class="num ' + dCls + '">' + escHtml(fmtDelta(r.delta, false)) + "</td>" +
        '<td class="bar-cell"><div class="bar-track"><div class="bar-fill ' + bCls + '" style="width:' + pct + '%"></div></div></td>' +
        "</tr>"
      );
    }}).join("");
  }}

  metricBtns.forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      activeMetric = btn.getAttribute("data-metric") || "all";
      metricBtns.forEach(function (b) {{ b.classList.remove("active"); }});
      btn.classList.add("active");
      renderChart();
    }});
  }});

  tagBtns.forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      activeTagCat = btn.getAttribute("data-tagcat") || "cloud_ai_stack_mentions";
      tagBtns.forEach(function (b) {{ b.classList.remove("active"); }});
      btn.classList.add("active");
      renderComparison();
    }});
  }});

  fromSelect.addEventListener("change", renderComparison);
  toSelect.addEventListener("change", renderComparison);

  if (presetLatest) {{
    presetLatest.addEventListener("click", function () {{
      fromSelect.value = String(Math.max(0, SNAPS.length - 2));
      toSelect.value = String(SNAPS.length - 1);
      renderComparison();
    }});
  }}

  if (presetFull) {{
    presetFull.addEventListener("click", function () {{
      fromSelect.value = "0";
      toSelect.value = String(SNAPS.length - 1);
      renderComparison();
    }});
  }}

  renderComparison();
}})();
</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build docs/trends.html from data/history/*.json and data/trend_deltas.json."
    )
    parser.add_argument("--history-dir", type=Path, default=DEFAULT_HISTORY_DIR)
    parser.add_argument("--trends", type=Path, default=DEFAULT_TRENDS)
    parser.add_argument("--scorecard", type=Path, default=DEFAULT_SCORECARD)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    data = load_trends_data(args.history_dir, args.trends, args.scorecard)
    html_out = render_html(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_out, encoding="utf-8", newline="\n")
    latest = data["snapshots"][-1]
    print(
        f"[OK] Wrote {args.out} ({len(data['snapshots'])} snapshots, "
        f"latest={latest['date']}, postings={latest['total_ai_postings']}, "
        f"full_jds={latest['postings_with_full_jd']}, "
        f"salaries={latest['postings_with_salary']}, {len(html_out):,} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
