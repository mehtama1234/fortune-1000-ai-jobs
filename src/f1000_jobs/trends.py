"""Longitudinal Fortune 1000 AI hiring snapshot and week-over-week trend engine."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATE_FILE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _resolve_snapshot_date(analytics: dict[str, Any], date_str: str | None) -> str:
    if date_str:
        if not DATE_FILE_RE.match(date_str):
            raise ValueError(f"date_str must be YYYY-MM-DD, got: {date_str!r}")
        return date_str
    generated = str(analytics.get("generated_at_utc") or "")
    if len(generated) >= 10 and DATE_FILE_RE.match(generated[:10]):
        return generated[:10]
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def save_dated_snapshot(
    analytics: dict[str, Any],
    history_dir: Path,
    date_str: str | None = None,
) -> Path:
    """Persist a compact dated snapshot JSON under ``history_dir/YYYY-MM-DD.json``."""
    resolved_date = _resolve_snapshot_date(analytics, date_str)
    history_dir.mkdir(parents=True, exist_ok=True)

    snapshot: dict[str, Any] = {
        "schema": "fortune1000.snapshot.v1",
        "date": resolved_date,
        "generated_at_utc": str(analytics.get("generated_at_utc") or ""),
        "coverage": dict(analytics.get("coverage") or {}),
        "by_ats_provider": dict(analytics.get("by_ats_provider") or {}),
        "by_job_family": dict(analytics.get("by_job_family") or {}),
        "cloud_ai_stack_mentions": dict(analytics.get("cloud_ai_stack_mentions") or {}),
        "legacy_enterprise_mentions": dict(analytics.get("legacy_enterprise_mentions") or {}),
        "compliance_mandate_mentions": dict(analytics.get("compliance_mandate_mentions") or {}),
        "salary_summary": dict(analytics.get("salary_summary") or {}),
    }

    out_path = history_dir / f"{resolved_date}.json"
    out_path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    return out_path


def _load_sorted_snapshots(history_dir: Path) -> list[dict[str, Any]]:
    if not history_dir.is_dir():
        return []
    snapshots: list[dict[str, Any]] = []
    for path in sorted(history_dir.glob("*.json")):
        if not DATE_FILE_RE.match(path.stem):
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("date", path.stem)
            snapshots.append(data)
    snapshots.sort(key=lambda item: str(item.get("date") or ""))
    return snapshots


def _compute_rising_counts(
    previous_counts: dict[str, Any],
    current_counts: dict[str, Any],
) -> list[dict[str, Any]]:
    movers: list[dict[str, Any]] = []
    all_keys = set(previous_counts.keys()) | set(current_counts.keys())
    for key in all_keys:
        prev_val = int(previous_counts.get(key) or 0)
        curr_val = int(current_counts.get(key) or 0)
        delta = curr_val - prev_val
        if delta > 0:
            movers.append(
                {
                    "name": key,
                    "previous": prev_val,
                    "current": curr_val,
                    "delta": delta,
                }
            )
    movers.sort(key=lambda item: (-int(item["delta"]), -int(item["current"]), str(item["name"])))
    return movers


def _build_series_point(snapshot: dict[str, Any]) -> dict[str, Any]:
    cov = snapshot.get("coverage") or {}
    sal = snapshot.get("salary_summary") or {}
    return {
        "date": str(snapshot.get("date") or ""),
        "total_companies_audited": int(cov.get("total_companies_audited") or 0),
        "companies_with_verified_public_ats": int(cov.get("companies_with_verified_public_ats") or 0),
        "companies_with_ai_postings": int(cov.get("companies_with_ai_postings") or 0),
        "total_ai_postings": int(cov.get("total_ai_postings") or 0),
        "postings_with_full_jd": int(cov.get("postings_with_full_jd") or 0),
        "median_midpoint_usd": sal.get("median_midpoint_usd"),
        "postings_with_salary": int(sal.get("postings_with_salary") or 0),
    }


def compute_trend_deltas(history_dir: Path) -> dict[str, Any]:
    """Load dated snapshots chronologically and compute week-over-week deltas."""
    snapshots = _load_sorted_snapshots(history_dir)
    series = [_build_series_point(snap) for snap in snapshots]
    generated_at = datetime.now(timezone.utc).isoformat()

    if not snapshots:
        return {
            "schema": "fortune1000.trends.v1",
            "generated_at_utc": generated_at,
            "mode": "no_snapshots",
            "snapshot_count": 0,
            "latest_date": None,
            "previous_date": None,
            "series": [],
            "deltas": None,
        }

    if len(snapshots) == 1:
        latest = snapshots[0]
        return {
            "schema": "fortune1000.trends.v1",
            "generated_at_utc": generated_at,
            "mode": "baseline_established",
            "snapshot_count": 1,
            "latest_date": str(latest["date"]),
            "previous_date": None,
            "series": series,
            "deltas": None,
        }

    prev = snapshots[-2]
    curr = snapshots[-1]
    prev_cov = prev.get("coverage") or {}
    curr_cov = curr.get("coverage") or {}
    prev_sal = prev.get("salary_summary") or {}
    curr_sal = curr.get("salary_summary") or {}

    prev_med = prev_sal.get("median_midpoint_usd")
    curr_med = curr_sal.get("median_midpoint_usd")
    median_usd_delta = (
        int(curr_med) - int(prev_med)
        if prev_med is not None and curr_med is not None
        else None
    )

    deltas: dict[str, Any] = {
        "postings_delta": int(curr_cov.get("total_ai_postings") or 0) - int(prev_cov.get("total_ai_postings") or 0),
        "indexed_companies_delta": (
            int(curr_cov.get("companies_with_ai_postings") or 0)
            - int(prev_cov.get("companies_with_ai_postings") or 0)
        ),
        "verified_ats_delta": (
            int(curr_cov.get("companies_with_verified_public_ats") or 0)
            - int(prev_cov.get("companies_with_verified_public_ats") or 0)
        ),
        "full_jd_delta": (
            int(curr_cov.get("postings_with_full_jd") or 0)
            - int(prev_cov.get("postings_with_full_jd") or 0)
        ),
        "median_usd_delta": median_usd_delta,
        "rising_stacks": _compute_rising_counts(
            prev.get("cloud_ai_stack_mentions") or {},
            curr.get("cloud_ai_stack_mentions") or {},
        ),
        "rising_legacy_systems": _compute_rising_counts(
            prev.get("legacy_enterprise_mentions") or {},
            curr.get("legacy_enterprise_mentions") or {},
        ),
        "rising_compliance": _compute_rising_counts(
            prev.get("compliance_mandate_mentions") or {},
            curr.get("compliance_mandate_mentions") or {},
        ),
        "rising_job_families": _compute_rising_counts(
            prev.get("by_job_family") or {},
            curr.get("by_job_family") or {},
        ),
    }

    return {
        "schema": "fortune1000.trends.v1",
        "generated_at_utc": generated_at,
        "mode": "week_over_week",
        "snapshot_count": len(snapshots),
        "latest_date": str(curr["date"]),
        "previous_date": str(prev["date"]),
        "series": series,
        "deltas": deltas,
    }
