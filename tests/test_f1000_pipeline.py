"""Unit and integrity tests for the Fortune 1000 AI Jobs pipeline."""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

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
