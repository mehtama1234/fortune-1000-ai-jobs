# Fortune 1000 AI Jobs — Full-Universe Multi-ATS Audit & Deep Research

**Live Dashboard:** [https://mehtama1234.github.io/fortune-1000-ai-jobs/](https://mehtama1234.github.io/fortune-1000-ai-jobs/)  
**C-Suite Executive Briefing:** [https://mehtama1234.github.io/fortune-1000-ai-jobs/briefing.html](https://mehtama1234.github.io/fortune-1000-ai-jobs/briefing.html)

Resumable, zero-dependency Python pipeline that audits **all 1,000 / 1,000 Fortune 1000 companies** across public enterprise ATS APIs (`Workday CXS`, `Oracle Recruiting Cloud`, `Greenhouse`, `Lever`, `Ashby`, `SmartRecruiters`) and LinkedIn enrichment, persists timestamped per-company receipts and deduplicated AI job postings + full JDs into SQLite, computes deterministic stack/legacy/compliance/salary analytics and 21-sector scorecards, publishes open-data CSV/JSON/Atom feeds and a zero-CDN static dashboard suite (`docs/`), and grounds a hand-written research monograph comparing **Fortune 1000 Enterprise AI** against **AI Startups**.

## Snapshot Results (Full-Universe Refresh — January 2, 2027 UTC)

- **Companies Audited:** `1,000 / 1,000` (100% receipt coverage in `data/fortune1000_jobs.sqlite`, `0` remaining in `workday_maintenance`, `0` opaque sectors)
- **Active Enterprise AI Employers:** `236` companies actively hiring AI roles + `764` verified with `0` open AI roles across `1,000` verified public sources (`913` LinkedIn, `32` Oracle ORC, `26` SmartRecruiters, `21` Workday CXS, `8` Greenhouse)
- **Live AI Postings Collected:** `1,203` deduplicated postings (`1,043` with full job descriptions — **`86.7%`** full-JD coverage)
- **Disclosed Base Salary Median Midpoint:** **\$173,200** (`n = 307`, IQR \$140,000–\$209,167; `JF08 · Robotics & Physical AI` leads at **\$206,719** median, followed by `JF05 · Inference, Serving & AI Platform` at **\$190,000** and `JF01 · Frontier Research & Pre-Training` at **\$183,300**)
- **21-Sector Scorecard:** `17` High Signal sectors (led by Technology `382`, Financials `230`, Health Care `123`, Industrials `63`, Retailing `57`, Business Services `54`), `4` Emerging, `0` Opaque / Low Public ATS

## Live Interactive Dashboards & Tools

| Tool | Live URL | Description |
| --- | --- | --- |
| **Main F1000 Census Dashboard** | [mehtama1234.github.io/fortune-1000-ai-jobs/](https://mehtama1234.github.io/fortune-1000-ai-jobs/) | Full-universe interactive census explorer across all 1,000 companies, 12 job families, stacks, compliance mandates, and salaries |
| **12 Flagship Target Briefs & Outreach** | [target-briefs.html](https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html) | Deep-dive hiring briefs, tech stacks, and tailored outreach playbooks for 12 flagship Fortune 1000 AI employers |
| **21-Sector AI Opportunity & Comp Matrix** | [sectors.html](https://mehtama1234.github.io/fortune-1000-ai-jobs/sectors.html) | Cross-sector scorecard comparing posting density, ATS openness, legacy enterprise systems, and compensation across all 21 Fortune sectors |
| **All-1,000 Company Lookup & On-Demand Briefs** | [company-lookup.html](https://mehtama1234.github.io/fortune-1000-ai-jobs/company-lookup.html) | Searchable directory of all 1,000 Fortune companies with instant per-company audit receipts and on-demand hiring briefs |
| **Longitudinal Hiring Trends** | [trends.html](https://mehtama1234.github.io/fortune-1000-ai-jobs/trends.html) | Multi-snapshot hiring velocity, job-family mix shifts, and compensation trend deltas across census sweeps |
| **Open-Data Feeds & SHA-256 Reproducibility Hub** | [open-data.html](https://mehtama1234.github.io/fortune-1000-ai-jobs/open-data.html) | Direct downloads for CSV, JSON, and Atom 1.0 feeds with SHA-256 verification checksums |

## Key Artifacts & Open Data Feeds

- **Live Zero-CDN Dashboard (GitHub Pages):** [`docs/index.html`](docs/index.html) → [https://mehtama1234.github.io/fortune-1000-ai-jobs/](https://mehtama1234.github.io/fortune-1000-ai-jobs/)
- **C-Suite Executive Briefing:** [`docs/briefing.html`](docs/briefing.html) → [https://mehtama1234.github.io/fortune-1000-ai-jobs/briefing.html](https://mehtama1234.github.io/fortune-1000-ai-jobs/briefing.html)
- **Deep Research Monograph (v2 Full-Corpus Edition):** [`reports/FORTUNE_1000_AI_JOBS_DEEP_RESEARCH.md`](reports/FORTUNE_1000_AI_JOBS_DEEP_RESEARCH.md)
- **Open Data Feeds (CSV / JSON / Atom 1.0 + SHA-256 Manifest):**
  - Live AI Postings CSV: [`docs/exports/fortune1000_ai_postings.csv`](docs/exports/fortune1000_ai_postings.csv)
  - 1,000-Company Audit Receipts CSV: [`docs/exports/fortune1000_receipts.csv`](docs/exports/fortune1000_receipts.csv)
  - Summary JSON: [`docs/exports/fortune1000_summary.json`](docs/exports/fortune1000_summary.json)
  - Atom 1.0 Feed: [`docs/exports/fortune1000_ai_jobs_feed.xml`](docs/exports/fortune1000_ai_jobs_feed.xml)
  - SHA-256 Feed Manifest: [`docs/exports/feed_manifest.json`](docs/exports/feed_manifest.json)
- **Canonical 1,000-Company Registry:** [`data/fortune1000_registry.json`](data/fortune1000_registry.json)
- **Durable SQLite Store (Receipts + Postings + Full JDs):** [`data/fortune1000_jobs.sqlite`](data/fortune1000_jobs.sqlite)
- **Deterministic Analytics, Trends & Sector Scorecard JSON:** [`data/fortune1000_analytics.json`](data/fortune1000_analytics.json), [`data/trend_deltas.json`](data/trend_deltas.json), [`data/sector_scorecard.json`](data/sector_scorecard.json)
- **Live Sweep State:** [`STATE.json`](STATE.json)

## 1-Page Enterprise Target-Company Brief CLI

Generate a deterministic 1-page hiring, ATS, stack, and compensation brief for any Fortune 1000 company (by name substring or exact rank `1–1000`) in Markdown or JSON:

```bash
# By company name (Markdown to stdout)
python scripts/generate_company_brief.py --company "Capital One" --md

# By exact Fortune 1000 rank (JSON to file)
python scripts/generate_company_brief.py --rank 553 --json --out nvidia_brief.json
```

## Quickstart

```bash
# 1. Refresh canonical 1,000-company registry (already committed)
python scripts/fetch_registry.py

# 2. Run resumable full-universe sweep (skips already-audited companies)
python scripts/run_sweep.py --start-rank 1 --end-rank 1000 --workers 12 --max-jds 12

# 3. Backfill Workday tenants after Workday's weekly Saturday maintenance window ends
python scripts/run_sweep.py --retry-status workday_maintenance --workers 10 --max-jds 12

# 4. Recompute analytics, sector scorecard, dashboard, briefing & public feeds
python scripts/analyze_corpus.py
python scripts/build_scorecard.py
python scripts/build_dashboard.py
python scripts/build_exec_brief.py
python scripts/export_public_feeds.py

# 5. Run unit & integrity tests + lint
pytest -q
ruff check src scripts tests
```

## Ethics & Engineering Guardrails

- **Zero anti-bot/CAPTCHA bypassing:** Any `403`, `429`, `503`, Cloudflare/Akamai interstitial, or maintenance page is logged faithfully and never bypassed.
- **Polite concurrency:** Workday CXS calls are gated by a 4-way semaphore with backoff on `429`.
- **Zero fabricated counts:** Every company gets an explicit SQLite receipt; blind spots are reported alongside active hiring metrics.
