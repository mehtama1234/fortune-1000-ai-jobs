"""Fetch and normalize a canonical 1,000-company Fortune 1000 registry from public open datasets."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import ssl
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "fortune1000_registry.json"
RAW_CACHE = REPO_ROOT / "data" / "fortune1000_source.csv"

CANDIDATE_URLS = [
    (
        "huggingface:seemasaharann/fortune1000-dataset",
        "https://huggingface.co/datasets/seemasaharann/fortune1000-dataset/resolve/main/Fortune_1000.csv",
    ),
    (
        "github:dmarcelinobr/Datasets/Fortune1000.csv",
        "https://raw.githubusercontent.com/dmarcelinobr/Datasets/master/Fortune1000.csv",
    ),
    (
        "github:Shrutinagar/fortune_1000_companies",
        "https://raw.githubusercontent.com/Shrutinagar/fortune_1000_companies/main/fortune_1000_companies_2022_dataset.csv",
    ),
    (
        "github:wadefagen/datasets/fortune-1000",
        "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv",
    ),
]


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "unknown"


def _clean_domain(url: str) -> str:
    if not url:
        return ""
    u = url.strip().lower()
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^www\.", "", u)
    u = u.split("/")[0].split("?")[0]
    return u


def _pick(row: dict[str, str], keys: tuple[str, ...]) -> str:
    lower_map = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
    for k in keys:
        if k in lower_map and lower_map[k]:
            return lower_map[k]
    return ""


def fetch_source() -> tuple[str, str, bytes]:
    ctx = ssl.create_default_context()
    headers = {"User-Agent": "fortune-1000-ai-jobs-research/1.0"}
    errors: list[str] = []
    for label, url in CANDIDATE_URLS:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=25, context=ctx) as resp:
                raw = resp.read()
                text = raw.decode("utf-8-sig", errors="replace")
                rows = list(csv.DictReader(io.StringIO(text)))
                if len(rows) >= 950:
                    return label, url, raw
                errors.append(f"{label}: only {len(rows)} rows")
        except Exception as exc:
            errors.append(f"{label}: {exc}")
    raise RuntimeError("No Fortune 1000 source succeeded: " + " | ".join(errors))


def build_registry() -> dict[str, Any]:
    label, url, raw = fetch_source()
    RAW_CACHE.parent.mkdir(parents=True, exist_ok=True)
    RAW_CACHE.write_bytes(raw)
    source_sha = hashlib.sha256(raw).hexdigest()

    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    companies: list[dict[str, Any]] = []
    seen_slugs: set[str] = set()

    for idx, row in enumerate(reader, start=1):
        name = _pick(row, ("company", "name", "title", "company_name", "company name"))
        if not name:
            continue
        rank_raw = _pick(row, ("rank", "rank_2024", "rank_2023", "rank_2022"))
        try:
            rank = int(float(rank_raw)) if rank_raw else idx
        except ValueError:
            rank = idx
        sector = _pick(row, ("sector", "gics sector")) or "Unclassified"
        industry = _pick(row, ("industry", "gics sub-industry")) or "Unclassified"
        ticker = _pick(row, ("ticker", "symbol"))
        website = _pick(row, ("website", "url", "domain"))
        hq = _pick(row, ("headquarters", "hq", "city", "location", "headquarters_city"))
        state = _pick(row, ("state", "headquarters_state"))
        if state and state not in hq:
            hq = f"{hq}, {state}".strip(", ")
        revenue = _pick(row, ("revenues", "revenue", "revenue_in_millions", "revenues ($m)", "revenue ($m)"))
        employees = _pick(row, ("employees", "num. of employees", "number of employees"))

        slug = _slugify(name)
        if slug in seen_slugs:
            slug = f"{slug}-{rank}"
        seen_slugs.add(slug)

        domain = _clean_domain(website)
        companies.append(
            {
                "rank": rank,
                "slug": slug,
                "name": name,
                "sector": sector,
                "industry": industry,
                "ticker": ticker,
                "website": website,
                "domain": domain,
                "headquarters": hq,
                "revenue_raw": revenue,
                "employees_raw": employees,
                "ats_provider": "pending",
                "ats_endpoint": "",
                "ats_tenant": "",
                "ats_site": "",
                "discovery_status": "pending",
            }
        )

    companies.sort(key=lambda c: c["rank"])
    companies = companies[:1000]

    payload = {
        "schema": "fortune1000.registry.v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_label": label,
        "source_url": url,
        "source_sha256": source_sha,
        "company_count": len(companies),
        "companies": companies,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"[OK] Built registry: {len(companies)} companies from {label} (sha256={source_sha[:16]})")
    return payload


if __name__ == "__main__":
    build_registry()
