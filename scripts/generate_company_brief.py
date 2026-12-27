"""CLI to generate a deterministic 1-page Enterprise Target-Company Brief for any Fortune 1000 account."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from f1000_jobs.company_brief import (  # noqa: E402
    build_company_brief,
    format_company_brief_markdown,
)

DEFAULT_DB = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
DEFAULT_SCORECARD = REPO_ROOT / "data" / "sector_scorecard.json"


def _load_db_rows(db_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        receipts = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    company_slug, rank, company_name, sector, industry, domain,
                    ats_provider, status, ai_jobs_found, jds_fetched
                FROM company_receipts
                ORDER BY rank ASC
                """
            ).fetchall()
        ]
        postings = [
            dict(r)
            for r in conn.execute(
                """
                SELECT
                    company_slug, rank, company_name, sector, industry, ats_provider,
                    title, location, work_mode, url, job_family, seniority,
                    salary_min, salary_max
                FROM job_postings
                ORDER BY rank ASC, title ASC
                """
            ).fetchall()
        ]
    finally:
        conn.close()
    return receipts, postings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a deterministic 1-page Fortune 1000 enterprise target brief."
    )
    target_group = parser.add_mutually_exclusive_group(required=True)
    target_group.add_argument(
        "--company",
        type=str,
        help='Company name or slug substring (e.g. "Capital One" or "walmart").',
    )
    target_group.add_argument(
        "--rank",
        type=int,
        help="Exact Fortune 1000 rank (1-1000).",
    )

    fmt_group = parser.add_mutually_exclusive_group()
    fmt_group.add_argument(
        "--md",
        action="store_true",
        help="Output 1-page Markdown brief (default).",
    )
    fmt_group.add_argument(
        "--json",
        action="store_true",
        help="Output structured JSON brief.",
    )

    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help=f"Path to SQLite database (default: {DEFAULT_DB}).",
    )
    parser.add_argument(
        "--scorecard",
        type=Path,
        default=DEFAULT_SCORECARD,
        help=f"Path to sector scorecard JSON (default: {DEFAULT_SCORECARD}).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional output file path to write the brief.",
    )
    args = parser.parse_args(argv)

    receipts, postings = _load_db_rows(args.db)
    scorecard = json.loads(args.scorecard.read_text(encoding="utf-8"))
    query: str | int = args.rank if args.rank is not None else args.company

    try:
        brief = build_company_brief(query, receipts, postings, scorecard)
    except (KeyError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    output = (
        json.dumps(brief, indent=2, ensure_ascii=False) + "\n"
        if args.json
        else format_company_brief_markdown(brief)
    )

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8", newline="\n")
        print(f"[OK] Wrote {args.out}")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
