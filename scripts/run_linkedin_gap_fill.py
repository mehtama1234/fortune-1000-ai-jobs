"""Resumable LinkedIn Jobs gap-fill sweep for unreached Fortune 1000 companies via ScrapeCreators API."""
from __future__ import annotations

import argparse
import json
import os
import re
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

from f1000_jobs.db import FortuneJobsDB, compute_posting_hash  # noqa: E402
from f1000_jobs.extractor import analyze_posting, is_ai_posting  # noqa: E402

DB_PATH = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
STATE_PATH = REPO_ROOT / "STATE.json"
API_URL = "https://api.scrapecreators.com/v1/linkedin/search/jobs"

CORP_STOPWORDS = {
    "inc",
    "incorporated",
    "corp",
    "corporation",
    "co",
    "company",
    "companies",
    "llc",
    "ltd",
    "limited",
    "plc",
    "group",
    "holdings",
    "holding",
    "enterprises",
    "international",
    "global",
    "financial",
    "services",
    "systems",
    "technologies",
    "technology",
    "solutions",
    "industries",
    "brands",
    "the",
    "of",
    "and",
    "us",
    "usa",
}


def _norm_tokens(name: str) -> list[str]:
    clean = re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()
    return [t for t in clean.split() if t and t not in CORP_STOPWORDS]


def _short_query_name(name: str) -> str:
    # Remove trailing corporate suffixes for sharper LinkedIn query recall
    clean = re.sub(r"\([^)]*\)", "", name).strip()
    clean = re.sub(
        r"\b(Incorporated|Corporation|Holdings|Group|Inc\.?|Corp\.?|LLC|Ltd\.?|PLC|Co\.?)\b",
        "",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"[,\s]+", " ", clean).strip(" ,.-")
    return clean or name


def _company_matches(target_name: str, li_company_name: str) -> bool:
    if not li_company_name:
        return False
    t_raw = re.sub(r"[^a-z0-9]+", "", target_name.lower())
    l_raw = re.sub(r"[^a-z0-9]+", "", li_company_name.lower())
    if t_raw and l_raw and (t_raw in l_raw or l_raw in t_raw):
        return True
    t_toks = _norm_tokens(target_name)
    l_toks = _norm_tokens(li_company_name)
    if not t_toks or not l_toks:
        return False
    # Require primary distinctive token match and strong overlap
    if t_toks[0] == l_toks[0] and len(t_toks[0]) >= 3:
        return True
    overlap = set(t_toks) & set(l_toks)
    if len(t_toks) == 1 and t_toks[0] in overlap and len(t_toks[0]) >= 4:
        return True
    if len(overlap) >= 2:
        return True
    return False


def _fetch_linkedin_company(row: dict[str, Any], api_key: str) -> tuple[dict[str, Any], list[dict[str, Any]], int | None]:
    t0 = time.perf_counter()
    now_utc = datetime.now(timezone.utc).isoformat()
    short_name = _short_query_name(row["company_name"])
    params = urllib.parse.urlencode({"query": f"AI {short_name}", "location": "United States"})
    url = f"{API_URL}?{params}"

    http_status = 0
    data: dict[str, Any] | None = None
    err_note = ""
    credits_rem: int | None = None

    ctx = ssl.create_default_context()
    for attempt in range(3):
        req = urllib.request.Request(
            url,
            headers={"x-api-key": api_key, "User-Agent": "fortune1000-ai-jobs/1.0"},
        )
        try:
            with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                http_status = int(resp.status)
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                if isinstance(data, dict) and data.get("credits_remaining") is not None:
                    credits_rem = int(data["credits_remaining"])
                break
        except urllib.error.HTTPError as exc:
            http_status = int(exc.code)
            err_note = f"HTTP {http_status}"
            if http_status in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        except Exception as exc:
            err_note = type(exc).__name__
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            break

    enriched: list[dict[str, Any]] = []
    if http_status == 200 and isinstance(data, dict):
        jobs = data.get("jobs") or []
        for j in jobs:
            if not isinstance(j, dict):
                continue
            title = str(j.get("title") or "").strip()
            comp_obj = j.get("company") or {}
            li_comp = str(comp_obj.get("name") or "") if isinstance(comp_obj, dict) else str(comp_obj)
            if not title or not _company_matches(row["company_name"], li_comp):
                continue
            if not is_ai_posting(title):
                continue
            loc = str(j.get("location") or "").strip()
            ext_id = str(j.get("id") or j.get("url") or title)
            analysis = analyze_posting(title, loc, "")
            enriched.append(
                {
                    "posting_hash": compute_posting_hash(row["company_slug"], f"li_{ext_id}", title, loc),
                    "company_slug": row["company_slug"],
                    "rank": int(row["rank"]),
                    "company_name": row["company_name"],
                    "sector": row["sector"],
                    "industry": row["industry"],
                    "ats_provider": "linkedin_scrapecreators",
                    "external_id": f"li_{ext_id}",
                    "title": title,
                    "location": loc,
                    "work_mode": analysis["work_mode"],
                    "posted_at": str(j.get("date_posted") or ""),
                    "url": str(j.get("url") or ""),
                    "description_text": "",
                    "job_family": analysis["job_family"],
                    "seniority": analysis["seniority"],
                    "salary_min": analysis["salary_min"],
                    "salary_max": analysis["salary_max"],
                    "collected_at_utc": now_utc,
                }
            )

    final_status = (
        ("indexed" if enriched else "zero_ai_roles")
        if http_status == 200
        else ("blocked_antibot" if http_status in (403, 429) else "http_error")
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    receipt = {
        "company_slug": row["company_slug"],
        "rank": int(row["rank"]),
        "company_name": row["company_name"],
        "sector": row["sector"],
        "industry": row["industry"],
        "domain": row["domain"],
        "ats_provider": "linkedin_scrapecreators",
        "ats_endpoint": f"linkedin:search?q=AI+{urllib.parse.quote(short_name)}",
        "status": final_status,
        "http_status": http_status,
        "ai_jobs_found": len(enriched),
        "jds_fetched": 0,
        "elapsed_ms": elapsed_ms,
        "error_note": err_note,
        "checked_at_utc": now_utc,
    }
    return receipt, enriched, credits_rem


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="LinkedIn Jobs gap-fill for unreached Fortune 1000 companies.")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on companies to process (0 = all unreached).")
    args = parser.parse_args(argv)

    api_key = os.environ.get("SCRAPECREATORS_API_KEY") or os.environ.get("SCRAPE_CREATORS_API_KEY")
    if not api_key:
        print("ERROR: SCRAPECREATORS_API_KEY not set in environment.", file=sys.stderr)
        return 1

    db = FortuneJobsDB(DB_PATH)
    t0 = time.perf_counter()
    try:
        rows = db.conn.execute(
            """
            SELECT company_slug, rank, company_name, sector, industry, domain, ats_provider, status
            FROM company_receipts
            WHERE status NOT IN ('indexed', 'zero_ai_roles')
              AND ats_provider != 'linkedin_scrapecreators'
            ORDER BY rank ASC
            """
        ).fetchall()
        todo = [dict(r) for r in rows]
        if args.limit > 0:
            todo = todo[: args.limit]
        print(f"F1000 LinkedIn gap-fill: todo={len(todo)} workers={args.workers}", flush=True)
        if not todo:
            return 0

        done = 0
        matched_cos = 0
        total_jobs = 0
        last_credits: int | None = None

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(_fetch_linkedin_company, r, api_key): r for r in todo}
            for fut in as_completed(futs):
                receipt, posts, creds = fut.result()
                if creds is not None:
                    last_credits = creds
                db.upsert_receipt(receipt)
                for p in posts:
                    db.upsert_posting(p)
                done += 1
                if posts:
                    matched_cos += 1
                    total_jobs += len(posts)
                if done % 25 == 0 or done == len(todo):
                    db.commit()
                    print(
                        f"[{done:4d}/{len(todo)}] matched_companies={matched_cos} "
                        f"new_ai_jobs={total_jobs} credits_remaining={last_credits} "
                        f"elapsed={time.perf_counter() - t0:.1f}s",
                        flush=True,
                    )

        counts = db.summary_counts()
        state = {
            "project": "fortune-1000-ai-jobs",
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "linkedin_gap_fill_companies": done,
            "linkedin_gap_fill_matched_companies": matched_cos,
            "linkedin_gap_fill_new_jobs": total_jobs,
            "elapsed_seconds": round(time.perf_counter() - t0, 1),
            **counts,
        }
        STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8", newline="\n")
        print("GAP-FILL COMPLETE:", json.dumps(counts, indent=2), flush=True)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
