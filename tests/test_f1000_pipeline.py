"""Unit and integrity tests for the Fortune 1000 AI Jobs pipeline."""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from f1000_jobs.company_brief import (  # noqa: E402
    BRIEF_SCHEMA,
    build_company_brief,
    format_company_brief_markdown,
)
from f1000_jobs.db import FortuneJobsDB, compute_posting_hash  # noqa: E402
from f1000_jobs.discovery import (  # noqa: E402
    KNOWN_ATS_BY_DOMAIN,
    _extract_ats_from_text,
    _probe_json_get,
)
from f1000_jobs.extractor import (  # noqa: E402
    analyze_posting,
    classify_job_family,
    classify_seniority,
    classify_work_mode,
    extract_salary_range,
    is_ai_posting,
    strip_html,
)
from f1000_jobs.scorecard import (  # noqa: E402
    FLAGSHIP_PROOFS,
    OPPORTUNITY_TIERS,
    SCORECARD_SCHEMA,
    build_sector_scorecard,
)
from f1000_jobs.trends import compute_trend_deltas, save_dated_snapshot  # noqa: E402


def test_registry_has_all_1000_unique_companies() -> None:
    reg_path = REPO_ROOT / "data" / "fortune1000_registry.json"
    assert reg_path.is_file(), "Canonical Fortune 1000 registry must exist"
    data = json.loads(reg_path.read_text(encoding="utf-8"))
    companies = data["companies"]
    assert len(companies) == 1000
    ranks = [int(c["rank"]) for c in companies]
    assert min(ranks) == 1 and max(ranks) == 1000
    assert ranks == sorted(ranks)
    slugs = [c["slug"] for c in companies]
    assert len(set(slugs)) == 1000
    for c in companies:
        assert c["name"] and c["sector"] and c["industry"]


def test_extractor_ai_filter_and_classifications() -> None:
    assert is_ai_posting("Senior Machine Learning Engineer")
    assert is_ai_posting("Staff AI Platform Architect")
    assert is_ai_posting("Principal Software Engineer", "Build PyTorch and vLLM inference for LLM serving")
    assert not is_ai_posting("Store Associate", "Assist customers on the retail floor")
    assert not is_ai_posting("Senior Accountant", "Manage quarterly GAAP close and reconciliations")

    assert classify_job_family("AI Security Red Team Lead").startswith("JF09")
    assert classify_job_family("CUDA Kernel Performance Engineer").startswith("JF06")
    assert classify_job_family("MLOps & vLLM Inference Platform Engineer").startswith("JF05")
    assert classify_job_family("Forward Deployed AI Solutions Architect").startswith("JF11")
    assert classify_seniority("VP of Artificial Intelligence") == "Exec / VP / Director"
    assert classify_seniority("Staff ML Engineer") == "Staff / Principal / Lead"
    assert classify_seniority("Senior Data Scientist") == "Senior"
    assert classify_work_mode("Austin, TX (Hybrid)") == "Hybrid"
    assert classify_work_mode("Remote - US") == "Remote"


def test_extractor_salary_and_tags() -> None:
    html_jd = (
        "<p>Build enterprise RAG pipelines on AWS Bedrock and Databricks integrated with SAP S/4HANA. "
        "Must comply with HIPAA and NIST AI RMF. Base salary range: $165,000 - $235,000.</p>"
    )
    assert strip_html(html_jd).startswith("Build enterprise RAG")
    assert extract_salary_range(strip_html(html_jd)) == (165000, 235000)

    res = analyze_posting("Senior GenAI Engineer", "Chicago, IL (Hybrid)", html_jd)
    assert res["salary_min"] == 165000
    assert res["salary_max"] == 235000
    assert "AWS / Bedrock" in res["cloud_ai_tags"]
    assert "Databricks" in res["cloud_ai_tags"]
    assert "RAG / Vector Search" in res["cloud_ai_tags"]
    assert "SAP / S4HANA" in res["legacy_tags"]
    assert "HIPAA / PHI" in res["compliance_tags"]
    assert "NIST AI RMF" in res["compliance_tags"]


def test_discovery_html_extractors_and_domain_seeds() -> None:
    assert "walmart.com" in KNOWN_ATS_BY_DOMAIN
    assert "nvidia.com" in KNOWN_ATS_BY_DOMAIN
    assert "salesforce.com" in KNOWN_ATS_BY_DOMAIN

    wd = _extract_ats_from_text(
        "https://careers.example.com",
        '<a href="https://acme.wd5.myworkdayjobs.com/en-US/AcmeExternal/job/123">Apply</a>',
    )
    assert wd == ("workday", "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/AcmeExternal/jobs")

    wd_site = _extract_ats_from_text(
        "https://careers.example.com",
        '<a href="https://wd1.myworkdaysite.com/recruiting/wf/WellsFargoJobs">Jobs</a>',
    )
    assert wd_site == ("workday", "https://wd1.myworkdaysite.com/wday/cxs/wf/WellsFargoJobs/jobs")

    gh = _extract_ats_from_text("https://careers.example.com", "https://boards.greenhouse.io/acmecorp/jobs/1")
    assert gh == ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/acmecorp/jobs?content=true")

    orc = _extract_ats_from_text(
        "https://efds.fa.em5.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/requisitions",
        "",
    )
    assert orc is not None and orc[0] == "oracle_orc" and "siteNumber=CX_1" in orc[1]

    sf = _extract_ats_from_text("https://jobs.example.com", "powered by successfactors.com")
    assert sf is not None and sf[0] == "successfactors_unsupported"


def test_smartrecruiters_empty_board_rejected(monkeypatch) -> None:
    def fake_http_get(_url: str, timeout: float = 5.0) -> tuple[int, str, str]:
        return 200, _url, json.dumps({"content": [], "totalFound": 0})

    monkeypatch.setattr("f1000_jobs.discovery._http_get", fake_http_get)
    ok, status = _probe_json_get(
        "https://api.smartrecruiters.com/v1/companies/fakecompany/postings",
        key="content",
        require_nonempty=True,
    )
    assert status == 200
    assert ok is False


def test_sqlite_upsert_and_deduplication(tmp_path: Path) -> None:
    db = FortuneJobsDB(tmp_path / "test.sqlite")
    try:
        db.upsert_receipt(
            {
                "company_slug": "acme",
                "rank": 1,
                "company_name": "Acme Corp",
                "sector": "Technology",
                "industry": "Software",
                "domain": "acme.com",
                "ats_provider": "workday",
                "ats_endpoint": "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/External/jobs",
                "status": "indexed",
                "http_status": 200,
                "ai_jobs_found": 1,
                "jds_fetched": 1,
                "elapsed_ms": 120.5,
                "error_note": "",
                "checked_at_utc": "2026-12-26T00:00:00Z",
            }
        )
        ph = compute_posting_hash("acme", "REQ-1", "Senior ML Engineer", "Remote")
        post = {
            "posting_hash": ph,
            "company_slug": "acme",
            "rank": 1,
            "company_name": "Acme Corp",
            "sector": "Technology",
            "industry": "Software",
            "ats_provider": "workday",
            "external_id": "REQ-1",
            "title": "Senior ML Engineer",
            "location": "Remote",
            "work_mode": "Remote",
            "posted_at": "2026-12-25",
            "url": "https://acme.com/jobs/1",
            "description_text": "Short",
            "job_family": "JF03 · Applied AI, RAG & Data Science",
            "seniority": "Senior",
            "salary_min": 150000,
            "salary_max": 200000,
            "collected_at_utc": "2026-12-26T00:00:00Z",
        }
        db.upsert_posting(post)
        # Re-upsert with fuller JD; hash deduplicates and keeps longer JD
        post_longer = dict(post, description_text="Build production PyTorch models and RAG pipelines " * 5)
        db.upsert_posting(post_longer)
        db.commit()

        counts = db.summary_counts()
        assert counts["companies_checked"] == 1
        assert counts["companies_with_ai_jobs"] == 1
        assert counts["total_ai_postings"] == 1
        assert counts["postings_with_full_jd"] == 1
        assert "acme" in db.get_completed_slugs()
    finally:
        db.close()


def test_analytics_and_report_integrity_when_present() -> None:
    analytics_path = REPO_ROOT / "data" / "fortune1000_analytics.json"
    if analytics_path.is_file():
        data = json.loads(analytics_path.read_text(encoding="utf-8"))
        assert data["schema"] == "fortune1000.analytics.v1"
        assert data["coverage"]["total_companies_audited"] == 1000
        assert data["coverage"]["total_ai_postings"] > 0
        # If local expansion.sqlite was checked, it must remain unmodified
        sha = data.get("reference_integrity", {}).get("expansion_sqlite_sha256", "")
        if sha:
            assert data["reference_integrity"]["expansion_sqlite_unmodified"] is True


def test_dashboard_html_integrity_and_zero_cdn() -> None:
    dash_path = REPO_ROOT / "docs" / "index.html"
    assert dash_path.is_file(), "Static dashboard docs/index.html must exist"
    html_text = dash_path.read_text(encoding="utf-8")
    lower = html_text.lower()

    assert '<script src="http' not in lower
    assert '<link href="http' not in lower
    assert "1,000" in html_text
    assert "129" in html_text
    assert "$209,080" in html_text
    assert "Capital One" in html_text
    assert "McKesson" in html_text
    assert "Varian" in html_text

    for cliche in ("revolutionary", "paradigm shift", "state-of-the-art", "holistic", "unlocks", "seamless"):
        assert cliche not in lower, f"Banned cliche found in dashboard: {cliche}"
    assert "Longitudinal Enterprise Trend" in html_text
    assert "Ecosystem Integrity Receipt" in html_text
    assert "21-Sector Enterprise Opportunity Scorecard" in html_text
    assert "scorecardTable" in html_text
    for proof in FLAGSHIP_PROOFS:
        assert proof in html_text, f"Flagship proof {proof} missing from dashboard scorecard"
    for tier in OPPORTUNITY_TIERS:
        assert tier in html_text, f"Opportunity tier {tier} missing from dashboard scorecard"

    # 1,000-company ATS lookup, Readiness Calculator & Open Data Downloads links
    assert "All 1,000 Fortune 1000 Companies ATS Lookup" in html_text
    assert "atsLookupTable" in html_text
    assert "const RECEIPTS = [" in html_text
    assert 'id="readiness"' in html_text
    assert "Enterprise Readiness &amp; Sector Fit Calculator" in html_text
    assert "readinessSectorSelect" in html_text
    assert "Open Data Downloads (CSV / JSON / Atom RSS / SHA-256 Manifest)" in html_text
    for export_href in (
        "exports/fortune1000_receipts.csv",
        "exports/fortune1000_ai_postings.csv",
        "exports/fortune1000_summary.json",
        "exports/fortune1000_ai_jobs_feed.xml",
        "exports/feed_manifest.json",
    ):
        assert export_href in html_text, f"Export link {export_href} missing from docs/index.html"


def test_save_dated_snapshot_and_baseline_trend(tmp_path: Path) -> None:
    sample = {
        "generated_at_utc": "2026-12-26T18:28:51+00:00",
        "coverage": {
            "total_companies_audited": 1000,
            "companies_with_verified_public_ats": 95,
            "companies_with_ai_postings": 25,
            "total_ai_postings": 129,
            "postings_with_full_jd": 80,
        },
        "by_ats_provider": {"workday": 30, "oracle_orc": 34},
        "by_job_family": {"JF03 · Applied AI, RAG & Data Science": 86},
        "cloud_ai_stack_mentions": {"Azure / Azure OpenAI": 29, "PyTorch": 23},
        "legacy_enterprise_mentions": {"Salesforce": 11, "SAP / S4HANA": 4},
        "compliance_mandate_mentions": {"GDPR / CCPA / Privacy": 14},
        "salary_summary": {"postings_with_salary": 34, "median_midpoint_usd": 209080},
    }
    history_dir = tmp_path / "history"
    snap_path = save_dated_snapshot(sample, history_dir)
    assert snap_path == history_dir / "2026-12-26.json"
    snap = json.loads(snap_path.read_text(encoding="utf-8"))
    for key in (
        "date",
        "coverage",
        "by_ats_provider",
        "by_job_family",
        "cloud_ai_stack_mentions",
        "legacy_enterprise_mentions",
        "compliance_mandate_mentions",
        "salary_summary",
    ):
        assert key in snap

    trends = compute_trend_deltas(history_dir)
    assert trends["mode"] == "baseline_established"
    assert trends["snapshot_count"] == 1
    assert trends["latest_date"] == "2026-12-26"
    assert trends["previous_date"] is None
    assert len(trends["series"]) == 1
    assert trends["deltas"] is None


def test_compute_trend_deltas_multi_snapshot(tmp_path: Path) -> None:
    history_dir = tmp_path / "history"
    week1 = {
        "generated_at_utc": "2026-12-19T15:00:00+00:00",
        "coverage": {
            "total_companies_audited": 1000,
            "companies_with_verified_public_ats": 90,
            "companies_with_ai_postings": 22,
            "total_ai_postings": 115,
            "postings_with_full_jd": 70,
        },
        "by_ats_provider": {"workday": 28},
        "by_job_family": {"JF03 · Applied AI, RAG & Data Science": 80},
        "cloud_ai_stack_mentions": {"Azure / Azure OpenAI": 24, "PyTorch": 20, "Databricks": 9},
        "legacy_enterprise_mentions": {"Salesforce": 9, "SAP / S4HANA": 4},
        "compliance_mandate_mentions": {"GDPR / CCPA / Privacy": 12, "EU AI Act": 1},
        "salary_summary": {"postings_with_salary": 30, "median_midpoint_usd": 200000},
    }
    week2 = {
        "generated_at_utc": "2026-12-26T15:00:00+00:00",
        "coverage": {
            "total_companies_audited": 1000,
            "companies_with_verified_public_ats": 95,
            "companies_with_ai_postings": 25,
            "total_ai_postings": 129,
            "postings_with_full_jd": 80,
        },
        "by_ats_provider": {"workday": 30},
        "by_job_family": {"JF03 · Applied AI, RAG & Data Science": 86},
        "cloud_ai_stack_mentions": {"Azure / Azure OpenAI": 29, "PyTorch": 23, "Databricks": 9},
        "legacy_enterprise_mentions": {"Salesforce": 11, "SAP / S4HANA": 6},
        "compliance_mandate_mentions": {"GDPR / CCPA / Privacy": 14, "EU AI Act": 4},
        "salary_summary": {"postings_with_salary": 34, "median_midpoint_usd": 209080},
    }
    save_dated_snapshot(week1, history_dir)
    save_dated_snapshot(week2, history_dir)

    trends = compute_trend_deltas(history_dir)
    assert trends["mode"] == "week_over_week"
    assert trends["snapshot_count"] == 2
    assert trends["previous_date"] == "2026-12-19"
    assert trends["latest_date"] == "2026-12-26"
    assert len(trends["series"]) == 2

    deltas = trends["deltas"]
    assert deltas["postings_delta"] == 14
    assert deltas["indexed_companies_delta"] == 3
    assert deltas["median_usd_delta"] == 9080
    assert deltas["rising_stacks"][0] == {"name": "Azure / Azure OpenAI", "previous": 24, "current": 29, "delta": 5}
    assert deltas["rising_stacks"][1] == {"name": "PyTorch", "previous": 20, "current": 23, "delta": 3}
    assert {r["name"]: r["delta"] for r in deltas["rising_legacy_systems"]} == {"SAP / S4HANA": 2, "Salesforce": 2}
    assert deltas["rising_compliance"][0] == {"name": "EU AI Act", "previous": 1, "current": 4, "delta": 3}


def test_ecosystem_audit_and_trend_artifacts_integrity() -> None:
    snap_path = REPO_ROOT / "data" / "history" / "2026-12-26.json"
    trends_path = REPO_ROOT / "data" / "trend_deltas.json"
    audit_path = REPO_ROOT / "data" / "ecosystem_audit.json"

    assert snap_path.is_file(), "Dated snapshot data/history/2026-12-26.json must exist"
    assert trends_path.is_file(), "Trend deltas data/trend_deltas.json must exist"
    assert audit_path.is_file(), "Ecosystem audit data/ecosystem_audit.json must exist"

    trends = json.loads(trends_path.read_text(encoding="utf-8"))
    assert trends["schema"] == "fortune1000.trends.v1"
    assert trends["snapshot_count"] >= 1
    assert trends["mode"] in ("baseline_established", "week_over_week")

    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    assert audit["schema"] == "fortune1000.ecosystem_audit.v1"
    assert audit["overall_status"] == "pass"
    assert audit["failed_checks"] == 0
    check_ids = {c["id"] for c in audit["checks"]}
    for required_id in (
        "registry_1000_rows",
        "analytics_1000_audited",
        "sqlite_corpus_receipts",
        "trend_deltas_valid",
        "dashboard_zero_cdn",
        "expansion_sqlite_integrity",
    ):
        assert required_id in check_ids


def test_build_sector_scorecard_covers_all_21_sectors() -> None:
    analytics = json.loads((REPO_ROOT / "data" / "fortune1000_analytics.json").read_text(encoding="utf-8"))
    scorecard = build_sector_scorecard(analytics)

    assert scorecard["schema"] == SCORECARD_SCHEMA
    assert scorecard["total_sectors"] == 21
    sectors = scorecard["sectors"]
    assert len(sectors) == 21
    assert sum(s["total_f1000_companies"] for s in sectors) == 1000

    # Verify sort order: ai_postings desc, then ats_openness_pct desc
    sort_keys = [(-s["ai_postings"], -s["ats_openness_pct"], s["sector"]) for s in sectors]
    assert sort_keys == sorted(sort_keys)

    required_fields = (
        "sector",
        "total_f1000_companies",
        "public_ats_verified_companies",
        "ats_openness_pct",
        "ai_postings",
        "postings_per_verified_company",
        "top_job_family",
        "top_cloud_stacks",
        "top_legacy_systems",
        "top_compliance",
        "recommended_flagship_proof",
        "opportunity_tier",
    )
    for row in sectors:
        for field in required_fields:
            assert field in row
        assert len(row["top_cloud_stacks"]) <= 3
        assert len(row["top_legacy_systems"]) <= 3
        assert len(row["top_compliance"]) <= 3
        assert row["recommended_flagship_proof"] in FLAGSHIP_PROOFS
        assert row["opportunity_tier"] in OPPORTUNITY_TIERS

    by_sector = {s["sector"]: s for s in sectors}
    assert by_sector["Financials"]["recommended_flagship_proof"] == "trustplane-firewall"
    assert by_sector["Health Care"]["recommended_flagship_proof"] == "clinical-audit-workbench"
    assert by_sector["Household Products"]["recommended_flagship_proof"] == "inferlens-bench"
    assert by_sector["Technology"]["recommended_flagship_proof"] == "dataforge-align"
    assert by_sector["Industrials"]["recommended_flagship_proof"] == "vericite-rag"
    assert by_sector["Wholesalers"]["recommended_flagship_proof"] == "ai-platform-mesh"


def test_sector_scorecard_json_artifact_valid() -> None:
    sc_path = REPO_ROOT / "data" / "sector_scorecard.json"
    assert sc_path.is_file(), "data/sector_scorecard.json must exist"
    data = json.loads(sc_path.read_text(encoding="utf-8"))
    assert data["schema"] == "fortune1000.sector_scorecard.v1"
    assert data["total_sectors"] == 21
    assert len(data["sectors"]) == 21
    assert sum(data["tier_counts"].values()) == 21
    assert sum(data["flagship_proof_counts"].values()) == 21


def test_public_feeds_csv_json_and_manifest_checksums() -> None:
    exports_dir = REPO_ROOT / "docs" / "exports"
    receipts_csv = exports_dir / "fortune1000_receipts.csv"
    postings_csv = exports_dir / "fortune1000_ai_postings.csv"
    summary_json = exports_dir / "fortune1000_summary.json"
    atom_xml = exports_dir / "fortune1000_ai_jobs_feed.xml"
    manifest_json = exports_dir / "feed_manifest.json"

    for path in (receipts_csv, postings_csv, summary_json, atom_xml, manifest_json):
        assert path.is_file(), f"Expected exported feed file missing: {path}"
        assert b"\r\n" not in path.read_bytes(), f"CRLF line endings found in {path.name}"

    analytics = json.loads((REPO_ROOT / "data" / "fortune1000_analytics.json").read_text(encoding="utf-8"))
    expected_postings = int(analytics["coverage"]["total_ai_postings"])

    with receipts_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == [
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
        ]
        receipt_rows = list(reader)
    assert len(receipt_rows) == 1000
    assert receipt_rows[0]["rank"] == "1"
    assert receipt_rows[-1]["rank"] == "1000"

    with postings_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == [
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
        ]
        posting_rows = list(reader)
    assert len(posting_rows) == expected_postings

    summary = json.loads(summary_json.read_text(encoding="utf-8"))
    assert summary["schema"] == "fortune1000.summary.v1"
    assert summary["coverage"]["total_companies_audited"] == 1000
    assert summary["coverage"]["total_ai_postings"] == expected_postings
    assert summary["sector_scorecard"]["total_sectors"] == 21

    # Validate Atom 1.0 XML feed structure and entry count
    atom_ns = "http://www.w3.org/2005/Atom"
    ns = {"atom": atom_ns}
    root = ET.parse(atom_xml).getroot()
    assert root.tag == f"{{{atom_ns}}}feed"
    assert root.findtext("atom:title", default="", namespaces=ns)
    assert root.findtext("atom:id", default="", namespaces=ns)
    assert root.findtext("atom:updated", default="", namespaces=ns)
    entries = root.findall("atom:entry", namespaces=ns)
    assert len(entries) == expected_postings
    for entry in entries:
        assert entry.findtext("atom:title", default="", namespaces=ns)
        link_el = entry.find("atom:link", namespaces=ns)
        assert link_el is not None and link_el.attrib.get("href", "").startswith("http")
        assert entry.findtext("atom:id", default="", namespaces=ns).startswith("urn:fortune1000-ai-jobs:")
        assert entry.findtext("atom:updated", default="", namespaces=ns)
        author_name = entry.findtext("atom:author/atom:name", default="", namespaces=ns)
        assert "(Rank #" in author_name
        cat_el = entry.find("atom:category", namespaces=ns)
        assert cat_el is not None and cat_el.attrib.get("term")
        summary_text = entry.findtext("atom:summary", default="", namespaces=ns)
        assert "ATS:" in summary_text and "Job Family:" in summary_text and "Seniority:" in summary_text

    manifest = json.loads(manifest_json.read_text(encoding="utf-8"))
    assert manifest["schema"] == "fortune1000.feeds.v1"
    assert manifest.get("generated_at_utc")
    files = manifest["files"]
    assert {entry["filename"] for entry in files} == {
        "fortune1000_receipts.csv",
        "fortune1000_ai_postings.csv",
        "fortune1000_summary.json",
        "fortune1000_ai_jobs_feed.xml",
    }

    for entry in files:
        disk_path = exports_dir / entry["filename"]
        assert disk_path.is_file()
        raw = disk_path.read_bytes()
        assert entry["bytes"] == len(raw)
        assert entry["sha256"] == hashlib.sha256(raw).hexdigest()
        if entry["filename"] == "fortune1000_receipts.csv":
            assert entry["row_count"] == 1000
        elif entry["filename"] in ("fortune1000_ai_postings.csv", "fortune1000_ai_jobs_feed.xml"):
            assert entry["row_count"] == expected_postings


def test_executive_briefing_artifacts_and_dashboard_link() -> None:
    brief_html_path = REPO_ROOT / "docs" / "briefing.html"
    brief_md_path = REPO_ROOT / "reports" / "EXECUTIVE_BRIEFING.md"
    dash_path = REPO_ROOT / "docs" / "index.html"

    assert brief_html_path.is_file(), "Executive briefing docs/briefing.html must exist"
    assert brief_md_path.is_file(), "Executive briefing reports/EXECUTIVE_BRIEFING.md must exist"
    assert dash_path.is_file(), "Dashboard docs/index.html must exist"

    brief_html = brief_html_path.read_text(encoding="utf-8")
    brief_md = brief_md_path.read_text(encoding="utf-8")
    dash_html = dash_path.read_text(encoding="utf-8")

    html_lower = brief_html.lower()
    md_lower = brief_md.lower()

    # Zero external CDNs
    assert '<script src="http' not in html_lower
    assert '<link href="http' not in html_lower

    # Print / PDF stylesheet & interactive controls
    assert "@media print" in brief_html
    assert "Print / Save as PDF" in brief_html
    assert 'href="index.html"' in brief_html
    assert 'id="themeToggle"' in brief_html

    # Exact headline metrics in both HTML and Markdown (read dynamically from analytics so weekly runs stay green)
    analytics = json.loads((REPO_ROOT / "data" / "fortune1000_analytics.json").read_text(encoding="utf-8"))
    cov = analytics["coverage"]
    sal = analytics["salary_summary"]
    expected_metrics = (
        f"{cov['total_companies_audited']:,}",
        f"{cov['companies_with_verified_public_ats']:,}",
        f"{cov['total_ai_postings']:,}",
        f"{cov['postings_with_full_jd']:,}",
        f"${sal['median_midpoint_usd']:,}",
        f"{cov['companies_unsupported_ats']:,}",
        f"{cov['companies_blocked_antibot']:,}",
        f"{cov['companies_no_public_ats_found']:,}",
    )
    for metric in expected_metrics:
        assert metric in brief_html, f"Metric {metric} missing from docs/briefing.html"
        assert metric in brief_md, f"Metric {metric} missing from reports/EXECUTIVE_BRIEFING.md"

    # Zero banned cliches in both HTML and Markdown
    for cliche in ("revolutionary", "paradigm shift", "state-of-the-art", "holistic", "unlocks", "seamless"):
        assert cliche not in html_lower, f"Banned cliche found in docs/briefing.html: {cliche}"
        assert cliche not in md_lower, f"Banned cliche found in reports/EXECUTIVE_BRIEFING.md: {cliche}"

    # Dashboard links to briefing.html
    assert 'href="briefing.html"' in dash_html
    assert "Executive Briefing" in dash_html


def test_company_brief_indexed_and_non_indexed_and_modal() -> None:
    import sqlite3

    db_path = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
    sc_path = REPO_ROOT / "data" / "sector_scorecard.json"
    scorecard = json.loads(sc_path.read_text(encoding="utf-8"))

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        receipts = [dict(r) for r in conn.execute("SELECT * FROM company_receipts ORDER BY rank ASC").fetchall()]
        postings = [dict(r) for r in conn.execute("SELECT * FROM job_postings ORDER BY rank ASC").fetchall()]
    finally:
        conn.close()

    banned = ("revolutionary", "paradigm shift", "state-of-the-art", "holistic", "unlocks", "seamless")

    # 1. Indexed hiring company: Capital One (rank #126) by rank and by substring
    cap_by_rank = build_company_brief(126, receipts, postings, scorecard)
    cap_by_name = build_company_brief("Capital One", receipts, postings, scorecard)
    assert cap_by_rank["schema"] == BRIEF_SCHEMA
    assert cap_by_rank["rank"] == 126
    assert cap_by_name["rank"] == 126
    assert "Capital One" in cap_by_rank["company_name"]
    assert cap_by_rank["sector"] == "Financials"
    assert cap_by_rank["ats_provider"] == "workday"
    assert cap_by_rank["audit_status"] == "indexed"
    assert cap_by_rank["ai_jobs_found"] > 0
    assert cap_by_rank["jds_fetched"] > 0
    assert len(cap_by_rank["live_postings"]) >= cap_by_rank["ai_jobs_found"]
    assert cap_by_rank["sector_opportunity_tier"] == "High Signal"
    assert cap_by_rank["recommended_flagship_proof"] == "trustplane-firewall"
    assert len(cap_by_rank["outreach_pitch_angles"]) == 3
    for p in cap_by_rank["live_postings"]:
        for key in ("title", "family", "seniority", "salary", "url"):
            assert key in p

    cap_md = format_company_brief_markdown(cap_by_rank)
    assert "# Enterprise Target Brief: Capital One" in cap_md
    assert "#126" in cap_md
    assert "trustplane-firewall" in cap_md
    assert "## Live AI Postings" in cap_md
    assert "## Tailored Outreach Pitch Angles" in cap_md
    for cliche in banned:
        assert cliche not in cap_md.lower(), f"Banned cliche in Capital One brief: {cliche}"

    # 2. Non-indexed F1000 company: Walmart (rank #1)
    wmt_by_rank = build_company_brief(1, receipts, postings, scorecard)
    wmt_by_name = build_company_brief("walmart", receipts, postings, scorecard)
    assert wmt_by_rank["rank"] == 1
    assert wmt_by_name["rank"] == 1
    assert wmt_by_rank["company_name"] == "Walmart"
    assert wmt_by_rank["audit_status"] != "indexed"
    assert wmt_by_rank["ai_jobs_found"] == 0
    assert wmt_by_rank["live_postings"] == []
    assert wmt_by_rank["sector_opportunity_tier"] in OPPORTUNITY_TIERS
    assert wmt_by_rank["recommended_flagship_proof"] in FLAGSHIP_PROOFS
    assert len(wmt_by_rank["outreach_pitch_angles"]) == 3

    wmt_md = format_company_brief_markdown(wmt_by_rank)
    assert "# Enterprise Target Brief: Walmart (Fortune #1)" in wmt_md
    assert "0 live AI postings indexed" in wmt_md
    for cliche in banned:
        assert cliche not in wmt_md.lower(), f"Banned cliche in Walmart brief: {cliche}"

    # 3. Unknown company raises KeyError
    try:
        build_company_brief("Nonexistent MegaCorp 99999", receipts, postings, scorecard)
        raise AssertionError("Expected KeyError for unknown company")
    except KeyError:
        pass

    # 4. Interactive Company Brief modal renders in docs/index.html with zero external CDNs
    dash_html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    dash_lower = dash_html.lower()
    assert '<script src="http' not in dash_lower
    assert '<link href="http' not in dash_lower
    assert 'id="companyBriefModal"' in dash_html
    assert "Download Brief (.md)" in dash_html
    assert "btn-brief" in dash_html
    assert "openCompanyBrief" in dash_html
    assert "formatCompanyBriefMarkdown" in dash_html
    for cliche in banned:
        assert cliche not in dash_lower, f"Banned cliche in docs/index.html: {cliche}"
