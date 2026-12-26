"""Build the 21-Sector Fortune 1000 Enterprise AI Opportunity Scorecard (data/sector_scorecard.json)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from f1000_jobs.scorecard import build_sector_scorecard  # noqa: E402

ANALYTICS_PATH = REPO_ROOT / "data" / "fortune1000_analytics.json"
OUT_PATH = REPO_ROOT / "data" / "sector_scorecard.json"


def generate_scorecard(
    analytics_path: Path = ANALYTICS_PATH,
    out_path: Path = OUT_PATH,
) -> dict[str, Any]:
    analytics = json.loads(analytics_path.read_text(encoding="utf-8"))
    scorecard = build_sector_scorecard(analytics)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")
    print(
        f"[OK] Wrote {out_path} ({scorecard['total_sectors']} sectors; "
        f"High Signal={scorecard['tier_counts']['High Signal']}, "
        f"Emerging={scorecard['tier_counts']['Emerging']}, "
        f"Opaque={scorecard['tier_counts']['Opaque / Low Public ATS']})"
    )
    return scorecard


if __name__ == "__main__":
    generate_scorecard()
