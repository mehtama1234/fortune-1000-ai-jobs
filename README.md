# Fortune 1000 AI Jobs — Full-Universe Multi-ATS Audit & Deep Research

Resumable, zero-dependency Python pipeline that audits **all 1,000 / 1,000 Fortune 1000 companies** across public enterprise ATS APIs (`Workday CXS`, `Oracle Recruiting Cloud`, `Greenhouse`, `Lever`, `Ashby`, `SmartRecruiters`), persists timestamped per-company receipts and deduplicated AI job postings + full JDs into SQLite, computes deterministic stack/legacy/compliance/salary analytics, and grounds a hand-written research monograph comparing **Fortune 1000 Enterprise AI** against **AI Startups**.

## Snapshot Results (December 26, 2026 UTC)

- **Companies Audited:** `1,000 / 1,000` (100% receipt coverage in `data/fortune1000_jobs.sqlite`)
- **Verified Public JSON ATS Boards:** `93` (`24` actively hiring AI roles + `69` verified with `0` open AI roles)
- **Live AI Postings Collected:** `126` deduplicated postings (`78` with full job descriptions)
- **Disclosed Base Salary Median Midpoint:** **\$209,080** (`n = 34`, IQR \$169,235–\$220,764; `JF05 · Inference, Serving & AI Platform` median **\$246,150**)
- **Transparent Negative Evidence:** `56` confirmed Workday `wd1`/`wd5` tenants in scheduled Saturday maintenance (`workday_maintenance`), `173` unsupported legacy ATS portals (`93` SuccessFactors, `55` Phenom, `13` iCIMS, `12` Taleo), `172` anti-bot/WAF-blocked portals (`403`/`503` respected with zero bypass), and `506` custom/acquired/private portals (`no_public_ats_found`).

## Key Artifacts

- **Deep Research Monograph (Hand-Written):** [`reports/FORTUNE_1000_AI_JOBS_DEEP_RESEARCH.md`](reports/FORTUNE_1000_AI_JOBS_DEEP_RESEARCH.md)
- **Canonical 1,000-Company Registry:** [`data/fortune1000_registry.json`](data/fortune1000_registry.json)
- **Durable SQLite Store (Receipts + Postings + Full JDs):** [`data/fortune1000_jobs.sqlite`](data/fortune1000_jobs.sqlite)
- **Deterministic Analytics JSON:** [`data/fortune1000_analytics.json`](data/fortune1000_analytics.json)
- **Live Sweep State:** [`STATE.json`](STATE.json)

## Quickstart

```bash
# 1. Refresh canonical 1,000-company registry (already committed)
python scripts/fetch_registry.py

# 2. Run resumable full-universe sweep (skips already-audited companies)
python scripts/run_sweep.py --start-rank 1 --end-rank 1000 --workers 12 --max-jds 12

# 3. Backfill Workday tenants after Workday's weekly Saturday maintenance window ends
python scripts/run_sweep.py --retry-status workday_maintenance --workers 10 --max-jds 12

# 4. Recompute deterministic analytics JSON
python scripts/analyze_corpus.py

# 5. Run unit & integrity tests + lint
pytest -q
ruff check src scripts tests
```

## Ethics & Engineering Guardrails

- **Zero anti-bot/CAPTCHA bypassing:** Any `403`, `429`, `503`, Cloudflare/Akamai interstitial, or maintenance page is logged faithfully and never bypassed.
- **Polite concurrency:** Workday CXS calls are gated by a 4-way semaphore with backoff on `429`.
- **Zero fabricated counts:** Every company gets an explicit SQLite receipt; blind spots are reported alongside active hiring metrics.
