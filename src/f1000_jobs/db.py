"""Durable SQLite store for Fortune 1000 company receipts and deduplicated AI job postings."""
from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS company_receipts (
    company_slug TEXT PRIMARY KEY,
    rank INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    sector TEXT NOT NULL,
    industry TEXT NOT NULL,
    domain TEXT NOT NULL,
    ats_provider TEXT NOT NULL,
    ats_endpoint TEXT NOT NULL,
    status TEXT NOT NULL,
    http_status INTEGER DEFAULT 0,
    ai_jobs_found INTEGER DEFAULT 0,
    jds_fetched INTEGER DEFAULT 0,
    elapsed_ms REAL DEFAULT 0.0,
    error_note TEXT DEFAULT '',
    checked_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS job_postings (
    posting_hash TEXT PRIMARY KEY,
    company_slug TEXT NOT NULL,
    rank INTEGER NOT NULL,
    company_name TEXT NOT NULL,
    sector TEXT NOT NULL,
    industry TEXT NOT NULL,
    ats_provider TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT DEFAULT '',
    work_mode TEXT DEFAULT '',
    posted_at TEXT DEFAULT '',
    url TEXT DEFAULT '',
    description_text TEXT DEFAULT '',
    job_family TEXT DEFAULT '',
    seniority TEXT DEFAULT '',
    salary_min INTEGER,
    salary_max INTEGER,
    collected_at_utc TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_postings_company ON job_postings(company_slug);
CREATE INDEX IF NOT EXISTS idx_postings_sector ON job_postings(sector);
CREATE INDEX IF NOT EXISTS idx_postings_family ON job_postings(job_family);
CREATE INDEX IF NOT EXISTS idx_receipts_status ON company_receipts(status);
"""


def compute_posting_hash(company_slug: str, external_id: str, title: str, location: str) -> str:
    key = f"{company_slug}|{external_id}|{title.strip().lower()}|{location.strip().lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]


class FortuneJobsDB:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), timeout=30.0)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(SCHEMA_SQL)
        self.conn.commit()

    def close(self) -> None:
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass
        self.conn.close()

    def upsert_receipt(self, rec: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO company_receipts (
                company_slug, rank, company_name, sector, industry, domain,
                ats_provider, ats_endpoint, status, http_status,
                ai_jobs_found, jds_fetched, elapsed_ms, error_note, checked_at_utc
            ) VALUES (
                :company_slug, :rank, :company_name, :sector, :industry, :domain,
                :ats_provider, :ats_endpoint, :status, :http_status,
                :ai_jobs_found, :jds_fetched, :elapsed_ms, :error_note, :checked_at_utc
            )
            ON CONFLICT(company_slug) DO UPDATE SET
                ats_provider=excluded.ats_provider,
                ats_endpoint=excluded.ats_endpoint,
                status=excluded.status,
                http_status=excluded.http_status,
                ai_jobs_found=excluded.ai_jobs_found,
                jds_fetched=excluded.jds_fetched,
                elapsed_ms=excluded.elapsed_ms,
                error_note=excluded.error_note,
                checked_at_utc=excluded.checked_at_utc
            """,
            rec,
        )

    def upsert_posting(self, post: dict[str, Any]) -> None:
        self.conn.execute(
            """
            INSERT INTO job_postings (
                posting_hash, company_slug, rank, company_name, sector, industry,
                ats_provider, external_id, title, location, work_mode, posted_at,
                url, description_text, job_family, seniority, salary_min, salary_max,
                collected_at_utc
            ) VALUES (
                :posting_hash, :company_slug, :rank, :company_name, :sector, :industry,
                :ats_provider, :external_id, :title, :location, :work_mode, :posted_at,
                :url, :description_text, :job_family, :seniority, :salary_min, :salary_max,
                :collected_at_utc
            )
            ON CONFLICT(posting_hash) DO UPDATE SET
                description_text=CASE
                    WHEN length(excluded.description_text) > length(job_postings.description_text)
                    THEN excluded.description_text ELSE job_postings.description_text END,
                job_family=excluded.job_family,
                seniority=excluded.seniority,
                salary_min=COALESCE(excluded.salary_min, job_postings.salary_min),
                salary_max=COALESCE(excluded.salary_max, job_postings.salary_max),
                collected_at_utc=excluded.collected_at_utc
            """,
            post,
        )

    def commit(self) -> None:
        self.conn.commit()

    def get_completed_slugs(self) -> set[str]:
        rows = self.conn.execute("SELECT company_slug FROM company_receipts").fetchall()
        return {str(r["company_slug"]) for r in rows}

    def summary_counts(self) -> dict[str, Any]:
        by_status = {
            str(r["status"]): int(r["cnt"])
            for r in self.conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM company_receipts GROUP BY status"
            ).fetchall()
        }
        by_provider = {
            str(r["ats_provider"]): int(r["cnt"])
            for r in self.conn.execute(
                "SELECT ats_provider, COUNT(*) AS cnt FROM company_receipts GROUP BY ats_provider"
            ).fetchall()
        }
        total_postings = int(
            self.conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
        )
        with_jd = int(
            self.conn.execute(
                "SELECT COUNT(*) FROM job_postings WHERE length(description_text) >= 120"
            ).fetchone()[0]
        )
        companies_with_jobs = int(
            self.conn.execute(
                "SELECT COUNT(DISTINCT company_slug) FROM job_postings"
            ).fetchone()[0]
        )
        return {
            "companies_checked": sum(by_status.values()),
            "companies_with_ai_jobs": companies_with_jobs,
            "total_ai_postings": total_postings,
            "postings_with_full_jd": with_jd,
            "by_status": by_status,
            "by_provider": by_provider,
        }
