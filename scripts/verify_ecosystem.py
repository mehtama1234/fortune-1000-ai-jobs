"""Offline-first Ecosystem Integrity Audit for fortune-1000-ai-jobs."""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = REPO_ROOT / "data" / "fortune1000_registry.json"
ANALYTICS_PATH = REPO_ROOT / "data" / "fortune1000_analytics.json"
DB_PATH = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
TRENDS_PATH = REPO_ROOT / "data" / "trend_deltas.json"
DASHBOARD_PATH = REPO_ROOT / "docs" / "index.html"
OUT_PATH = REPO_ROOT / "data" / "ecosystem_audit.json"

EXPANSION_SQLITE_PATH = Path(
    r"C:\Users\mehta\.gemini\antigravity\scratch\ai-engineering-portfolio\data\canonical\expansion.sqlite"
)
EXPECTED_EXPANSION_SHA256 = "8A7F48965217673224AEAE78CCDD8FCE76746F4A915D877748116C3655BC095B"
BANNED_CLICHES = (
    "revolutionary",
    "paradigm shift",
    "state-of-the-art",
    "holistic",
    "unlocks",
    "seamless",
)
DEFAULT_LIVE_URL = "https://mehta-rohan.github.io/fortune-1000-ai-jobs/"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _check_registry(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"id": "registry_1000_rows", "label": "Fortune 1000 Canonical Registry", "status": "fail", "detail": "Missing registry file"}
    data = json.loads(path.read_text(encoding="utf-8"))
    companies = data.get("companies") or []
    ranks = [int(c["rank"]) for c in companies if "rank" in c]
    slugs = {c.get("slug") for c in companies if c.get("slug")}
    ok = (
        len(companies) == 1000
        and len(slugs) == 1000
        and bool(ranks)
        and min(ranks) == 1
        and max(ranks) == 1000
        and ranks == sorted(ranks)
    )
    return {
        "id": "registry_1000_rows",
        "label": "Fortune 1000 Canonical Registry",
        "status": "pass" if ok else "fail",
        "detail": f"{len(companies):,} rows, {len(slugs):,} unique slugs (ranks {min(ranks) if ranks else 0}-{max(ranks) if ranks else 0})",
    }


def _check_analytics(path: Path) -> tuple[dict[str, Any], int | None]:
    if not path.is_file():
        return (
            {"id": "analytics_1000_audited", "label": "Deterministic Analytics Coverage", "status": "fail", "detail": "Missing analytics JSON"},
            None,
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    cov = data.get("coverage") or {}
    audited = int(cov.get("total_companies_audited") or 0)
    postings = int(cov.get("total_ai_postings") or 0)
    ok = data.get("schema") == "fortune1000.analytics.v1" and audited == 1000 and postings > 0
    return (
        {
            "id": "analytics_1000_audited",
            "label": "Deterministic Analytics Coverage",
            "status": "pass" if ok else "fail",
            "detail": f"{audited:,} companies audited, {postings:,} AI postings ({data.get('schema')})",
        },
        postings,
    )


def _check_sqlite_corpus(path: Path, expected_postings: int | None) -> dict[str, Any]:
    if not path.is_file():
        return {"id": "sqlite_corpus_receipts", "label": "SQLite Receipt & Posting Corpus", "status": "fail", "detail": "Missing SQLite database"}
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        receipts_cnt = int(conn.execute("SELECT COUNT(*) FROM company_receipts").fetchone()[0])
        postings_cnt = int(conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0])
    finally:
        conn.close()
    matches_analytics = expected_postings is None or postings_cnt == expected_postings
    ok = receipts_cnt == 1000 and postings_cnt > 0 and matches_analytics
    return {
        "id": "sqlite_corpus_receipts",
        "label": "SQLite Receipt & Posting Corpus",
        "status": "pass" if ok else "fail",
        "detail": f"{receipts_cnt:,} company receipts, {postings_cnt:,} job postings",
    }


def _check_trend_deltas(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"id": "trend_deltas_valid", "label": "Longitudinal Trend Deltas", "status": "fail", "detail": "Missing data/trend_deltas.json"}
    data = json.loads(path.read_text(encoding="utf-8"))
    mode = data.get("mode")
    count = int(data.get("snapshot_count") or 0)
    series = data.get("series") or []
    ok = (
        data.get("schema") == "fortune1000.trends.v1"
        and mode in ("baseline_established", "week_over_week")
        and count >= 1
        and len(series) == count
    )
    return {
        "id": "trend_deltas_valid",
        "label": "Longitudinal Trend Deltas",
        "status": "pass" if ok else "fail",
        "detail": f"mode={mode}, snapshots={count}, latest={data.get('latest_date')}",
    }


def _check_dashboard_zero_cdn(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"id": "dashboard_zero_cdn", "label": "Static Dashboard Zero-CDN & Style Gate", "status": "fail", "detail": "Missing docs/index.html"}
    text = path.read_text(encoding="utf-8")
    lower = text.lower()
    has_ext_script = '<script src="http' in lower or "<script src='http" in lower
    has_ext_link = '<link href="http' in lower or "<link href='http" in lower
    found_cliches = [c for c in BANNED_CLICHES if c in lower]
    ok = not has_ext_script and not has_ext_link and not found_cliches
    issues: list[str] = []
    if has_ext_script:
        issues.append("external script tag")
    if has_ext_link:
        issues.append("external link tag")
    if found_cliches:
        issues.append(f"banned terms: {', '.join(found_cliches)}")
    detail = f"Zero external CDNs, 0 banned terms ({len(text):,} bytes)" if ok else "; ".join(issues)
    return {
        "id": "dashboard_zero_cdn",
        "label": "Static Dashboard Zero-CDN & Style Gate",
        "status": "pass" if ok else "fail",
        "detail": detail,
    }


def _check_expansion_sqlite(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {
            "id": "expansion_sqlite_integrity",
            "label": "Reference expansion.sqlite SHA-256 (Read-Only)",
            "status": "skipped",
            "detail": "Sibling expansion.sqlite not present in this environment",
        }
    actual_sha = _sha256_file(path)
    ok = actual_sha == EXPECTED_EXPANSION_SHA256
    return {
        "id": "expansion_sqlite_integrity",
        "label": "Reference expansion.sqlite SHA-256 (Read-Only)",
        "status": "pass" if ok else "fail",
        "detail": f"SHA-256 {actual_sha[:16]}... {'matches canonical baseline' if ok else 'MISMATCH'}",
        "sha256": actual_sha,
    }


def _check_live_url(url: str) -> dict[str, Any]:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "fortune1000-ecosystem-audit/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = int(resp.status)
        ok = 200 <= code < 400
        return {
            "id": "live_pages_http",
            "label": "Live GitHub Pages Endpoint",
            "status": "pass" if ok else "fail",
            "detail": f"HTTP {code} ({url})",
        }
    except Exception as exc:
        return {
            "id": "live_pages_http",
            "label": "Live GitHub Pages Endpoint",
            "status": "fail",
            "detail": f"Request failed: {exc}",
        }


def run_ecosystem_audit(
    *,
    repo_root: Path = REPO_ROOT,
    expansion_sqlite_path: Path = EXPANSION_SQLITE_PATH,
    check_live: bool = False,
    live_url: str = DEFAULT_LIVE_URL,
    out_path: Path | None = OUT_PATH,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    checks.append(_check_registry(repo_root / "data" / "fortune1000_registry.json"))
    analytics_check, expected_postings = _check_analytics(repo_root / "data" / "fortune1000_analytics.json")
    checks.append(analytics_check)
    checks.append(_check_sqlite_corpus(repo_root / "data" / "fortune1000_jobs.sqlite", expected_postings))
    checks.append(_check_trend_deltas(repo_root / "data" / "trend_deltas.json"))
    checks.append(_check_dashboard_zero_cdn(repo_root / "docs" / "index.html"))
    checks.append(_check_expansion_sqlite(expansion_sqlite_path))

    if check_live:
        checks.append(_check_live_url(live_url))

    passed = sum(1 for c in checks if c["status"] == "pass")
    failed = sum(1 for c in checks if c["status"] == "fail")
    skipped = sum(1 for c in checks if c["status"] == "skipped")

    report: dict[str, Any] = {
        "schema": "fortune1000.ecosystem_audit.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "live" if check_live else "local_only",
        "overall_status": "pass" if failed == 0 else "fail",
        "passed_checks": passed,
        "failed_checks": failed,
        "skipped_checks": skipped,
        "checks": checks,
    }

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(
            f"[{'OK' if failed == 0 else 'FAIL'}] Wrote {out_path} "
            f"(status={report['overall_status']}, passed={passed}, failed={failed}, skipped={skipped})"
        )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify local (and optionally live) integrity of fortune-1000-ai-jobs.")
    parser.add_argument(
        "--local-only",
        action="store_true",
        help="Run offline local integrity checks only (default behavior).",
    )
    parser.add_argument(
        "--check-live",
        action="store_true",
        help="Also perform live HTTP check against the published dashboard URL.",
    )
    parser.add_argument("--live-url", default=DEFAULT_LIVE_URL, help="Live URL to probe when --check-live is set.")
    args = parser.parse_args()

    check_live = bool(args.check_live and not args.local_only)
    report = run_ecosystem_audit(check_live=check_live, live_url=args.live_url)
    if report["failed_checks"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
