"""Resumable Full-JD & Salary enrichment for LinkedIn postings in fortune-1000-ai-jobs via ScrapeCreators API."""
from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from f1000_jobs.db import FortuneJobsDB  # noqa: E402
from f1000_jobs.extractor import analyze_posting, strip_html  # noqa: E402

DB_PATH = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
STATE_PATH = REPO_ROOT / "STATE.json"
JOB_DETAIL_API_URL = "https://api.scrapecreators.com/v1/linkedin/job"

NICHE_PRIORITY_FAMILIES = (
    "JF10 · Clinical, Bio & Regulated AI",
    "JF06 · GPU Kernels, Compilers & Training Infra",
    "JF02 · Post-Training, RL & Alignment",
    "JF07 · AI Hardware & Custom Silicon",
    "JF08 · Robotics & Physical AI",
    "JF09 · Security, Safety & Model Risk",
    "JF05 · Inference, Serving & AI Platform",
)


def _fetch_job_detail(
    row: dict[str, Any],
    api_key: str,
) -> tuple[str, dict[str, Any] | None, int | None, str]:
    job_url = str(row.get("url") or "").strip()
    if not job_url:
        return row["posting_hash"], None, None, "no_url"

    endpoint = f"{JOB_DETAIL_API_URL}?{urllib.parse.urlencode({'url': job_url})}"
    ctx = ssl.create_default_context()
    credits_rem: int | None = None
    last_err = ""

    for attempt in range(3):
        req = urllib.request.Request(
            endpoint,
            headers={"x-api-key": api_key, "User-Agent": "fortune1000-ai-jobs/1.1"},
        )
        try:
            with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if isinstance(data, dict) and data.get("credits_remaining") is not None:
                    credits_rem = int(data["credits_remaining"])
                return row["posting_hash"], data if isinstance(data, dict) else None, credits_rem, ""
        except urllib.error.HTTPError as exc:
            code = int(exc.code)
            last_err = f"HTTP {code}"
            if code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            return row["posting_hash"], None, credits_rem, last_err
        except Exception as exc:
            last_err = type(exc).__name__
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            return row["posting_hash"], None, credits_rem, last_err
    return row["posting_hash"], None, credits_rem, last_err


def _extract_salary_fallback(data: dict[str, Any]) -> tuple[int | None, int | None]:
    """Check structured salary fields if ScrapeCreators returns them alongside description."""
    for key in ("baseSalary", "salary"):
        val = data.get(key)
        if isinstance(val, dict):
            lo = val.get("minValue") or val.get("min")
            hi = val.get("maxValue") or val.get("max")
            try:
                if lo and hi:
                    lo_i, hi_i = int(float(lo)), int(float(hi))
                    if 45_000 <= lo_i <= hi_i <= 900_000:
                        return lo_i, hi_i
            except (TypeError, ValueError):
                pass
    return None, None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Enrich LinkedIn postings in fortune-1000-ai-jobs with full JD text and salary ranges."
    )
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=250, help="Max postings to enrich (0 = all missing).")
    parser.add_argument(
        "--niche-only",
        action="store_true",
        help="Only enrich priority niche tracks (JF02, JF05, JF06, JF07, JF08, JF09, JF10).",
    )
    args = parser.parse_args(argv)

    api_key = (
        os.environ.get("SCRAPECREATORS_RAW_KEY")
        or os.environ.get("SCRAPECREATORS_API_KEY")
        or os.environ.get("SCRAPE_CREATORS_API_KEY")
    )
    if not api_key:
        print("ERROR: SCRAPECREATORS_RAW_KEY / SCRAPECREATORS_API_KEY not set.", file=sys.stderr)
        return 1

    db = FortuneJobsDB(DB_PATH)
    t0 = time.perf_counter()
    try:
        rows = db.conn.execute(
            """
            SELECT posting_hash, company_slug, rank, company_name, title, location, url, job_family
            FROM job_postings
            WHERE ats_provider = 'linkedin_scrapecreators'
              AND length(COALESCE(description_text, '')) < 80
              AND url LIKE '%linkedin.com%'
            ORDER BY rank ASC, title ASC
            """
        ).fetchall()
        candidates = [dict(r) for r in rows]

        niche_set = set(NICHE_PRIORITY_FAMILIES)
        niche_priority = {fam: idx for idx, fam in enumerate(NICHE_PRIORITY_FAMILIES)}

        if args.niche_only:
            candidates = [c for c in candidates if c["job_family"] in niche_set]

        # Prioritize niche tracks first, then Fortune 1000 rank ascending
        candidates.sort(
            key=lambda c: (
                0 if c["job_family"] in niche_set else 1,
                niche_priority.get(c["job_family"], 99),
                int(c["rank"]),
                c["title"],
            )
        )
        if args.limit > 0:
            candidates = candidates[: args.limit]

        print(
            f"F1000 LinkedIn JD enrichment: todo={len(candidates)} workers={args.workers}",
            flush=True,
        )
        if not candidates:
            return 0

        by_hash = {c["posting_hash"]: c for c in candidates}
        enriched_jds = 0
        salaries_found = 0
        reclassified = 0
        errors = 0
        last_credits: int | None = None
        done = 0

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(_fetch_job_detail, c, api_key): c for c in candidates}
            for fut in as_completed(futs):
                phash, data, creds, err = fut.result()
                done += 1
                if creds is not None:
                    last_credits = creds
                row = by_hash[phash]
                if data and data.get("description"):
                    raw_desc = str(data.get("description") or "")
                    clean_desc = strip_html(raw_desc)
                    analysis = analyze_posting(row["title"], row["location"], raw_desc)
                    sal_lo, sal_hi = analysis["salary_min"], analysis["salary_max"]
                    if sal_lo is None:
                        sal_lo, sal_hi = _extract_salary_fallback(data)
                    new_fam = analysis["job_family"]
                    if new_fam != row["job_family"]:
                        reclassified += 1
                    if sal_lo is not None:
                        salaries_found += 1
                    db.conn.execute(
                        """
                        UPDATE job_postings
                        SET description_text = ?,
                            job_family = ?,
                            seniority = ?,
                            work_mode = ?,
                            salary_min = COALESCE(?, salary_min),
                            salary_max = COALESCE(?, salary_max)
                        WHERE posting_hash = ?
                        """,
                        (
                            clean_desc,
                            new_fam,
                            analysis["seniority"],
                            analysis["work_mode"],
                            sal_lo,
                            sal_hi,
                            phash,
                        ),
                    )
                    enriched_jds += 1
                else:
                    errors += 1

                if done % 25 == 0 or done == len(candidates):
                    db.commit()
                    elapsed = time.perf_counter() - t0
                    print(
                        f"[{done}/{len(candidates)} | {elapsed:.1f}s] "
                        f"enriched_jds={enriched_jds} salaries={salaries_found} "
                        f"reclassified={reclassified} errors={errors} credits={last_credits}",
                        flush=True,
                    )

        # Sync jds_fetched counts in company_receipts
        db.conn.execute(
            """
            UPDATE company_receipts
            SET jds_fetched = (
                SELECT COUNT(*)
                FROM job_postings jp
                WHERE jp.company_slug = company_receipts.company_slug
                  AND length(COALESCE(jp.description_text, '')) >= 80
            )
            WHERE ats_provider = 'linkedin_scrapecreators'
            """
        )
        db.commit()

        snap = db.summary_counts()
        state = {
            "project": "fortune-1000-ai-jobs",
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "linkedin_jd_enrichment_attempted": len(candidates),
            "linkedin_jd_enriched": enriched_jds,
            "linkedin_salaries_extracted": salaries_found,
            "linkedin_reclassified": reclassified,
            "elapsed_seconds": round(time.perf_counter() - t0, 1),
            **snap,
        }
        STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("F1000 LINKEDIN JD ENRICHMENT COMPLETE:", json.dumps(snap, indent=2), flush=True)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
