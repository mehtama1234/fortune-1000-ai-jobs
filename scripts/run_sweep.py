"""Resumable multi-threaded Fortune 1000 AI job sweep runner."""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from f1000_jobs.collector import collect_company  # noqa: E402
from f1000_jobs.db import FortuneJobsDB  # noqa: E402

REGISTRY_PATH = REPO_ROOT / "data" / "fortune1000_registry.json"
DB_PATH = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
STATE_PATH = REPO_ROOT / "STATE.json"


def _write_state(db: FortuneJobsDB, start_rank: int, end_rank: int, elapsed_s: float) -> None:
    counts = db.summary_counts()
    state = {
        "project": "fortune-1000-ai-jobs",
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "range_requested": [start_rank, end_rank],
        "elapsed_seconds": round(elapsed_s, 1),
        **counts,
    }
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run resumable Fortune 1000 multi-ATS AI job sweep.")
    parser.add_argument("--start-rank", type=int, default=1)
    parser.add_argument("--end-rank", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--max-jds", type=int, default=12)
    parser.add_argument("--resume", action="store_true", default=True)
    parser.add_argument("--no-resume", dest="resume", action="store_false")
    parser.add_argument(
        "--retry-status",
        type=str,
        default="",
        help="Optional comma-separated receipt statuses to re-run (e.g. workday_maintenance,http_error).",
    )
    parser.add_argument(
        "--exclude-provider",
        type=str,
        default="",
        help="Optional comma-separated ats_provider values to skip during --no-resume refresh (e.g. linkedin_scrapecreators).",
    )
    args = parser.parse_args(argv)

    registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    companies = [
        c for c in registry["companies"]
        if args.start_rank <= int(c["rank"]) <= args.end_rank
    ]

    db = FortuneJobsDB(DB_PATH)
    t0 = time.perf_counter()
    try:
        excluded_slugs: set[str] = set()
        if args.exclude_provider:
            excl_providers = {p.strip() for p in args.exclude_provider.split(",") if p.strip()}
            rows = db.conn.execute("SELECT company_slug, ats_provider FROM company_receipts").fetchall()
            excluded_slugs = {str(r["company_slug"]) for r in rows if str(r["ats_provider"]) in excl_providers}

        if args.retry_status:
            targets = {s.strip() for s in args.retry_status.split(",") if s.strip()}
            rows = db.conn.execute("SELECT company_slug, status FROM company_receipts").fetchall()
            retry_slugs = {str(r["company_slug"]) for r in rows if str(r["status"]) in targets}
            todo = [c for c in companies if c["slug"] in retry_slugs and c["slug"] not in excluded_slugs]
        else:
            done_slugs = db.get_completed_slugs() if args.resume else set()
            todo = [c for c in companies if c["slug"] not in done_slugs and c["slug"] not in excluded_slugs]
        print(
            f"Sweep ranks {args.start_rank}..{args.end_rank}: "
            f"total={len(companies)} already_done={len(companies) - len(todo)} todo={len(todo)} workers={args.workers}",
            flush=True,
        )

        completed_now = 0
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(collect_company, c, args.max_jds): c for c in todo}
            for fut in as_completed(futs):
                comp = futs[fut]
                try:
                    receipt, posts = fut.result()
                except Exception as exc:
                    receipt = {
                        "company_slug": comp["slug"],
                        "rank": int(comp["rank"]),
                        "company_name": comp["name"],
                        "sector": comp["sector"],
                        "industry": comp["industry"],
                        "domain": comp.get("domain", ""),
                        "ats_provider": "unknown",
                        "ats_endpoint": "",
                        "status": "http_error",
                        "http_status": 0,
                        "ai_jobs_found": 0,
                        "jds_fetched": 0,
                        "elapsed_ms": 0.0,
                        "error_note": str(exc)[:200],
                        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
                    }
                    posts = []

                db.upsert_receipt(receipt)
                for p in posts:
                    db.upsert_posting(p)
                completed_now += 1

                if completed_now % 25 == 0 or completed_now == len(todo):
                    db.commit()
                    elapsed = time.perf_counter() - t0
                    snap = db.summary_counts()
                    print(
                        f"[{completed_now}/{len(todo)} | {elapsed:.1f}s] "
                        f"checked={snap['companies_checked']}/1000 "
                        f"with_ai_jobs={snap['companies_with_ai_jobs']} "
                        f"postings={snap['total_ai_postings']} "
                        f"full_jds={snap['postings_with_full_jd']} "
                        f"status={snap['by_status']}",
                        flush=True,
                    )
                    _write_state(db, args.start_rank, args.end_rank, elapsed)

        db.commit()
        _write_state(db, args.start_rank, args.end_rank, time.perf_counter() - t0)
        final_snap = db.summary_counts()
        print("SWEEP COMPLETE:", json.dumps(final_snap, indent=2), flush=True)
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
