"""Record a dated Fortune 1000 snapshot and recompute longitudinal trend deltas."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from f1000_jobs.trends import compute_trend_deltas, save_dated_snapshot  # noqa: E402

ANALYTICS_PATH = REPO_ROOT / "data" / "fortune1000_analytics.json"
HISTORY_DIR = REPO_ROOT / "data" / "history"
TRENDS_OUT_PATH = REPO_ROOT / "data" / "trend_deltas.json"


def record_snapshot(
    analytics_path: Path = ANALYTICS_PATH,
    history_dir: Path = HISTORY_DIR,
    trends_out_path: Path = TRENDS_OUT_PATH,
    date_str: str | None = None,
) -> tuple[Path, dict]:
    analytics = json.loads(analytics_path.read_text(encoding="utf-8"))
    snapshot_path = save_dated_snapshot(analytics, history_dir, date_str=date_str)
    trends = compute_trend_deltas(history_dir)
    trends_out_path.parent.mkdir(parents=True, exist_ok=True)
    trends_out_path.write_text(json.dumps(trends, indent=2) + "\n", encoding="utf-8")
    print(
        f"[OK] Recorded snapshot {snapshot_path.name} and wrote {trends_out_path} "
        f"(mode={trends['mode']}, snapshots={trends['snapshot_count']})"
    )
    return snapshot_path, trends


def main() -> None:
    parser = argparse.ArgumentParser(description="Record dated Fortune 1000 snapshot and compute trend deltas.")
    parser.add_argument("--date", default=None, help="Optional snapshot date override (YYYY-MM-DD).")
    args = parser.parse_args()
    record_snapshot(date_str=args.date)


if __name__ == "__main__":
    main()
