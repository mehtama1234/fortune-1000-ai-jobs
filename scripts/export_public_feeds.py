"""Export public CSV, JSON & Atom 1.0 open-data feeds with SHA-256 manifest into docs/exports/."""
from __future__ import annotations

import csv
import hashlib
import json
import sqlite3
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
ANALYTICS_PATH = REPO_ROOT / "data" / "fortune1000_analytics.json"
SCORECARD_PATH = REPO_ROOT / "data" / "sector_scorecard.json"
EXPORTS_DIR = REPO_ROOT / "docs" / "exports"

FEEDS_SCHEMA = "fortune1000.feeds.v1"
SUMMARY_SCHEMA = "fortune1000.summary.v1"
ATOM_NS = "http://www.w3.org/2005/Atom"
FEED_BASE_URL = "https://mehta-rohan.github.io/fortune-1000-ai-jobs/"
ATOM_SELF_URL = f"{FEED_BASE_URL}exports/fortune1000_ai_jobs_feed.xml"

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
}

RECEIPTS_COLUMNS = (
    "rank",
    "company_name",
    "sector",
    "industry",
    "domain",
    "ats_provider",
    "status",
    "http_status",
    "ai_jobs_found",
    "jds_fetched",
    "checked_at_utc",
)

POSTINGS_COLUMNS = (
    "rank",
    "company_name",
    "sector",
    "ats_provider",
    "title",
    "job_family",
    "seniority",
    "work_mode",
    "location",
    "salary_min",
    "salary_max",
    "url",
)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[sqlite3.Row]) -> int:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for row in rows:
            writer.writerow(["" if row[col] is None else row[col] for col in columns])
    return len(rows)


def _normalize_rfc3339(raw: str | None, fallback: str) -> str:
    val = (raw or "").strip()
    if not val:
        return fallback
    try:
        if len(val) == 10 and val[4] == "-" and val[7] == "-":
            dt = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        else:
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            else:
                dt = dt.astimezone(timezone.utc)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return fallback


def _format_salary_summary(salary_min: int | None, salary_max: int | None) -> str:
    if salary_min is not None and salary_max is not None:
        return f"${int(salary_min):,}–${int(salary_max):,}"
    if salary_min is not None:
        return f"${int(salary_min):,}+"
    if salary_max is not None:
        return f"Up to ${int(salary_max):,}"
    return ""


def _write_atom_feed(path: Path, rows: list[sqlite3.Row], updated_utc: str) -> int:
    ET.register_namespace("", ATOM_NS)

    def _tag(name: str) -> str:
        return f"{{{ATOM_NS}}}{name}"

    feed_updated = _normalize_rfc3339(updated_utc, datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    feed = ET.Element(_tag("feed"))
    ET.SubElement(feed, _tag("title")).text = "Fortune 1000 Live AI Jobs Feed"
    ET.SubElement(feed, _tag("subtitle")).text = (
        "Live deduplicated AI, ML, and LLM job postings audited across public JSON ATS endpoints of the Fortune 1000."
    )
    ET.SubElement(feed, _tag("id")).text = ATOM_SELF_URL
    ET.SubElement(
        feed,
        _tag("link"),
        {"href": ATOM_SELF_URL, "rel": "self", "type": "application/atom+xml"},
    )
    ET.SubElement(
        feed,
        _tag("link"),
        {"href": FEED_BASE_URL, "rel": "alternate", "type": "text/html"},
    )
    ET.SubElement(feed, _tag("updated")).text = feed_updated

    for row in rows:
        entry = ET.SubElement(feed, _tag("entry"))
        company = str(row["company_name"])
        rank = int(row["rank"])
        title = str(row["title"])
        sector = str(row["sector"])
        ats_code = str(row["ats_provider"])
        ats_label = ATS_DISPLAY_NAMES.get(ats_code, ats_code)
        job_family = str(row["job_family"] or "Unspecified")
        seniority = str(row["seniority"] or "Unspecified")
        location = str(row["location"] or "").strip()
        url = str(row["url"] or "").strip()
        posting_hash = str(row["posting_hash"])

        ET.SubElement(entry, _tag("title")).text = f"{title} — {company}"
        href = url if url.startswith(("http://", "https://")) else FEED_BASE_URL
        ET.SubElement(
            entry,
            _tag("link"),
            {"href": href, "rel": "alternate", "type": "text/html"},
        )
        ET.SubElement(entry, _tag("id")).text = f"urn:fortune1000-ai-jobs:{posting_hash}"
        entry_updated = _normalize_rfc3339(
            row["collected_at_utc"] or row["posted_at"],
            feed_updated,
        )
        ET.SubElement(entry, _tag("updated")).text = entry_updated

        author = ET.SubElement(entry, _tag("author"))
        ET.SubElement(author, _tag("name")).text = f"{company} (Rank #{rank})"

        ET.SubElement(entry, _tag("category"), {"term": sector})

        summary_parts = [
            f"ATS: {ats_label}",
            f"Job Family: {job_family}",
            f"Seniority: {seniority}",
        ]
        if location:
            summary_parts.append(f"Location: {location}")
        salary_str = _format_salary_summary(row["salary_min"], row["salary_max"])
        if salary_str:
            summary_parts.append(f"Disclosed Base Salary: {salary_str}")
        ET.SubElement(entry, _tag("summary"), {"type": "text"}).text = " | ".join(summary_parts)

    ET.indent(feed, space="  ")
    xml_body = ET.tostring(feed, encoding="unicode")
    xml_text = '<?xml version="1.0" encoding="UTF-8"?>\n' + xml_body + "\n"
    path.write_text(xml_text, encoding="utf-8", newline="\n")
    return len(rows)


def export_public_feeds(
    db_path: Path = DB_PATH,
    analytics_path: Path = ANALYTICS_PATH,
    scorecard_path: Path = SCORECARD_PATH,
    exports_dir: Path = EXPORTS_DIR,
) -> dict[str, Any]:
    exports_dir.mkdir(parents=True, exist_ok=True)

    analytics = json.loads(analytics_path.read_text(encoding="utf-8"))
    scorecard = json.loads(scorecard_path.read_text(encoding="utf-8"))
    generated_at_utc = datetime.now(timezone.utc).isoformat()

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        receipt_rows = conn.execute(
            f"""
            SELECT {", ".join(RECEIPTS_COLUMNS)}
            FROM company_receipts
            ORDER BY rank ASC, company_name ASC
            """
        ).fetchall()

        posting_rows = conn.execute(
            f"""
            SELECT {", ".join(POSTINGS_COLUMNS)}, posting_hash, posted_at, collected_at_utc
            FROM job_postings
            ORDER BY rank ASC, company_name ASC, title ASC
            """
        ).fetchall()
    finally:
        conn.close()

    receipts_path = exports_dir / "fortune1000_receipts.csv"
    receipts_count = _write_csv(receipts_path, RECEIPTS_COLUMNS, receipt_rows)

    postings_path = exports_dir / "fortune1000_ai_postings.csv"
    postings_count = _write_csv(postings_path, POSTINGS_COLUMNS, posting_rows)

    summary_payload: dict[str, Any] = {
        "schema": SUMMARY_SCHEMA,
        "generated_at_utc": generated_at_utc,
        "source_analytics_generated_at_utc": analytics.get("generated_at_utc"),
        "coverage": analytics.get("coverage", {}),
        "by_ats_provider": analytics.get("by_ats_provider", {}),
        "by_job_family": analytics.get("by_job_family", {}),
        "by_seniority": analytics.get("by_seniority", {}),
        "by_work_mode": analytics.get("by_work_mode", {}),
        "cloud_ai_stack_mentions": analytics.get("cloud_ai_stack_mentions", {}),
        "legacy_enterprise_mentions": analytics.get("legacy_enterprise_mentions", {}),
        "compliance_mandate_mentions": analytics.get("compliance_mandate_mentions", {}),
        "salary_summary": analytics.get("salary_summary", {}),
        "top_hiring_companies": analytics.get("top_hiring_companies", []),
        "sector_scorecard": {
            "schema": scorecard.get("schema"),
            "total_sectors": scorecard.get("total_sectors", len(scorecard.get("sectors", []))),
            "tier_counts": scorecard.get("tier_counts", {}),
            "flagship_proof_counts": scorecard.get("flagship_proof_counts", {}),
            "sectors": scorecard.get("sectors", []),
        },
    }
    summary_path = exports_dir / "fortune1000_summary.json"
    summary_path.write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    atom_path = exports_dir / "fortune1000_ai_jobs_feed.xml"
    atom_count = _write_atom_feed(
        atom_path,
        posting_rows,
        str(analytics.get("generated_at_utc") or generated_at_utc),
    )

    exported_specs = [
        (
            receipts_path,
            "csv",
            receipts_count,
            "All 1,000 Fortune 1000 company ATS discovery and audit receipts.",
        ),
        (
            postings_path,
            "csv",
            postings_count,
            "Deduplicated live Fortune 1000 AI job postings from verified public JSON ATS feeds.",
        ),
        (
            summary_path,
            "json",
            1,
            "API summary combining coverage, ATS topology, stacks, salaries, and 21-sector scorecard.",
        ),
        (
            atom_path,
            "xml",
            atom_count,
            "Atom 1.0 syndication feed of all live Fortune 1000 AI job postings.",
        ),
    ]

    manifest_files: list[dict[str, Any]] = []
    for file_path, fmt, row_count, desc in exported_specs:
        manifest_files.append(
            {
                "filename": file_path.name,
                "relative_path": f"exports/{file_path.name}",
                "format": fmt,
                "description": desc,
                "row_count": row_count,
                "bytes": file_path.stat().st_size,
                "sha256": _sha256_file(file_path),
            }
        )

    manifest: dict[str, Any] = {
        "schema": FEEDS_SCHEMA,
        "generated_at_utc": generated_at_utc,
        "source_analytics_generated_at_utc": analytics.get("generated_at_utc"),
        "files": manifest_files,
    }
    manifest_path = exports_dir / "feed_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    print(
        f"[OK] Exported {len(manifest_files)} feeds + manifest to {exports_dir} "
        f"({receipts_count} receipts, {postings_count} postings)"
    )
    return manifest


if __name__ == "__main__":
    export_public_feeds()
