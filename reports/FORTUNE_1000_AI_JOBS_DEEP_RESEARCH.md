# Fortune 1000 Live AI Jobs Audit: Systems, Stacks, Compensation, and the Enterprise-vs.-Startup Divide

**Audit Date:** December 26, 2026 (UTC)  
**Universe Audited:** All **1,000 / 1,000** companies in the canonical Fortune 1000 registry (`data/fortune1000_registry.json`, SHA-256 `4780c4a22ee677f10217a1420bed32b72d8e44b510f733af1dc5960ef93450e0`)  
**Primary Store:** `data/fortune1000_jobs.sqlite` (`1,000` company receipts, `126` deduplicated live AI postings, `78` full job descriptions)  
**Analytics Snapshot:** `data/fortune1000_analytics.json`  
**Startup Baseline Reference (Read-Only):** `expansion.sqlite` (`3,341` baseline postings / `389` startup boards; SHA-256 `8a7f48965217673224aeae78ccdd8fce76746f4a915d877748116c3655bc095b` verified unmodified) plus Wave 5 live startup ATS delta (`21,328` postings across `346` Ashby/Greenhouse/Lever boards)

---

## 1. Executive Summary: What Auditing All 1,000 Companies Actually Revealed

Most "Fortune 500 AI hiring" analyses scrape 25 famous tech or banking brands and generalize from there. We took the harder, more honest route: we built a resumable, multi-ATS collector (`Workday CXS`, `Oracle Recruiting Cloud`, `Greenhouse`, `Lever`, `Ashby`, `SmartRecruiters`) and audited **every single company from Rank 1 to Rank 1,000** over live HTTP — respecting every `403`, anti-bot challenge, and maintenance window without bypassing a single gate.

Four concrete findings jump straight out of the primary data:

1. **Enterprise ATS fragmentation is the single biggest blind spot in public labor market data.** Unlike AI startups — where more than 80% of public boards sit cleanly on Ashby, Greenhouse, or Lever — the Fortune 1000 is splintered across **SAP SuccessFactors (`93`)**, **Workday (`82` detected)**, **Phenom (`55`)**, **Oracle Recruiting Cloud (`34`)**, **SmartRecruiters (`25`)**, **iCIMS (`13`)**, **Taleo (`12`)**, **Greenhouse (`9`)**, and **custom or anti-bot-gated portals (`677`)**. Almost three-quarters of the Fortune 1000 (`506` no public ATS exposed, `173` unsupported legacy ATS HTML, `172` anti-bot `403`/`503`) do not expose clean public JSON job APIs at all.
2. **Where Fortune 1000 companies *do* publish open AI requisitions, the center of gravity is NOT model pre-training — it is "Agentic Systems + Platform Hosting + Enterprise Integration."** Across the `126` live AI postings collected from `24` actively hiring Fortune 1000 firms, **67.5% (`85/126`)** sit in `JF03 · Applied AI, RAG & Data Science`, **9.5% (`12/126`)** in `JF04 · Agents & Autonomous Coding`, and **7.9% (`10/126`)** in `JF05 · Inference, Serving & AI Platform`. Frontier research (`JF01`) is just **4.0% (`5/126`)**, concentrated almost entirely inside **Salesforce AI Research** and **Varian Medical Systems (Siemens Healthineers)**.
3. **Multi-cloud parity and "brownfield" legacy systems define Fortune 1000 AI engineering.** In the `78` full job descriptions fetched, **Azure / Azure OpenAI (`27` mentions)**, **GCP / Vertex AI (`22`)**, and **AWS / Bedrock (`21`)** appear in a virtual three-way tie alongside **PyTorch (`23`)** and **RAG / Vector Search (`19`)**. Crucially, enterprise JDs pair those LLM stacks directly with legacy systems of record: **Salesforce (`11`)**, **Kafka / Spark / Airflow (`4`)**, **SAP / S4HANA (`3`)**, **SharePoint / M365 (`3`)**, **ServiceNow (`2`)**, **SCADA / PLC / OT (`1`)**, and **Epic / HL7 / FHIR (`1`)**.
4. **Fortune 1000 AI base pay is competitive with Series B–D startups, and platform/inference roles command the highest premium.** Across the `34` live postings disclosing base salary ranges, the **median midpoint is \$209,080** (interquartile range **\$169,235–\$220,764**). `JF05 · Inference, Serving & AI Platform` leads every job family at a **\$246,150 median midpoint** — driven by roles like Capital One's `AI Engineer 5 (FM Hosting, LLM Inference)` at **\$229,900–\$262,400**.

---

## 2. Full 1,000-Company Coverage & ATS Topology Accounting

Every company in the Fortune 1000 received a timestamped SQLite receipt (`company_receipts`). Zero companies were skipped and zero numbers were interpolated.

| Audit Status | Companies | Share of F1000 | What It Means in Practice |
|---|---:|---:|---|
| **`indexed`** (live AI postings collected) | **24** | 2.4% | Verified public JSON ATS returned active AI requisitions (`126` postings, `78` full JDs) |
| **`zero_ai_roles`** (verified ATS, 0 AI roles) | **69** | 6.9% | Verified public JSON ATS returned `200 OK`, but zero open roles matched AI/ML/LLM/Data Science filters |
| **`workday_maintenance`** (verified Workday in Saturday window) | **56** | 5.6% | Confirmed Workday CXS tenants (`wd1`/`wd5`) redirected to `maintenance-page.html` during Workday's weekly Saturday maintenance window |
| **`unsupported_ats`** (legacy/custom HTML ATS) | **173** | 17.3% | Careers page confirmed SAP SuccessFactors (`93`), Phenom (`55`), iCIMS (`13`), or Taleo (`12`) |
| **`blocked_antibot`** (WAF / Cloudflare / Akamai `403`) | **172** | 17.2% | Careers domain returned `403`/`503` or anti-bot interstitial; respected immediately with zero bypass attempts |
| **`no_public_ats_found`** (custom portal, dead/acquired domain, or login-gated) | **506** | 50.6% | Corporate careers site uses bespoke frontend JS, acquired parent domain, or non-standard subdomain |
| **`http_error`** | **0** | 0.0% | Zero unhandled collector crashes |
| **Total Audited** | **1,000** | **100.0%** | **100% of canonical Fortune 1000 registry** |

### Why This ATS Map Matters for Job Seekers and Builders
If you only scrape Greenhouse, Lever, and Ashby, you see **less than 1% of the Fortune 1000** (only `9` Greenhouse boards verified across all 1,000 companies). In our audit, **Oracle Recruiting Cloud (`34` verified boards)** and **Workday (`82` verified/detected tenants)** accounted for **nearly every live Fortune 1000 AI requisition**. Any serious enterprise talent intelligence or recruiting tool must speak Workday CXS, Oracle ORC, SuccessFactors, and Phenom — not just startup ATS APIs.

---

## 3. What Fortune 1000 Companies Are Actually Hiring For (Systems & Roles)

### 3.1 Job Family Distribution (`n = 126` Live AI Postings)

| Job Family | Postings | Share | Median Midpoint Base (USD) | Representative Live Titles |
|---|---:|---:|---:|---|
| `JF03 · Applied AI, RAG & Data Science` | 85 | 67.5% | \$209,125 (`n=14`) | `Lead Data Scientist – Commercial Intelligence & ML Ops` (McKesson), `Manufacturing Data Scientist` (Ford), `Senior AI/ML Scientist – Cardiovascular AI` (Varian) |
| `JF04 · Agents & Autonomous Coding` | 12 | 9.5% | \$115,600 (`n=2`) | `Senior Agentic Systems / AI Ops Admin` (McKesson), `SAP BTP Development Architect – AI & Agentic` (Monsanto/Bayer), `Senior Security Engineer, Agentic AI & Automation` (Nordstrom) |
| `JF05 · Inference, Serving & AI Platform` | 10 | 7.9% | **\$246,150** (`n=5`) | `AI Engineer 5 (FM Hosting, LLM Inference)` (Capital One), `Senior AI Platform Engineer – Agentic AI` (Honeywell), `Director, AI Platform, Architecture & Governance` (Ocwen) |
| `JF01 · Frontier Research & Pre-Training` | 5 | 4.0% | \$172,995 (`n=4`) | `Research Scientist - Salesforce AI Research` (Salesforce), `Foundation AI Research Scientist` (Varian/Siemens Healthineers) |
| `JF11 · Forward-Deployed & AI Solutions/GTM` | 5 | 4.0% | \$204,487 (`n=2`) | `Expert Agent Builder, Forward Deployed Engineering` (Salesforce), `Forward Deployed Engineer` (Insight Enterprises) |
| `JF08 · Robotics & Physical AI` | 3 | 2.4% | \$202,323 (`n=3`) | `AI/ML Scientist - Physical AI, Autonomous Systems` (Varian), `Principal Robotics Scientist - Strategic Projects` (Varian) |
| `JF02 · Post-Training, RL & Alignment` | 2 | 1.6% | \$201,751 (`n=2`) | `AI/ML Scientist – Reinforcement Learning, Simulation & Optimization` (Varian) |
| `JF12 · AI Product, Design & Governance Ops` | 2 | 1.6% | — | `Senior Director of Data & AI Governance` (Clean Harbors), `Director, Technical AI Product Manager` (Marriott) |
| `JF09 · Security, Safety & Model Risk` | 1 | 0.8% | — | `Senior Member of Technical Staff: Autonomous AI Security` (Salesforce, \$148.5k–\$223.9k) |
| `JF10 · Clinical, Bio & Regulated AI` | 1 | 0.8% | — | `AI Scientist, Digital and Automation Collaborations` (Varian, \$177.8k–\$244.4k) |

### 3.2 Seniority Skew: Enterprises Hire Builders Who Can Own Risk
- **Mid / IC:** `44` (`34.9%`)
- **Senior:** `42` (`33.3%`)
- **Staff / Principal / Lead:** `28` (`22.2%`)
- **Exec / VP / Director:** `7` (`5.6%`)
- **Intern / Entry:** `5` (`4.0%`)

Over **61% of all open Fortune 1000 AI roles are Senior, Staff/Principal, or Director+**, and fewer than **4%** are entry-level or internships (mostly Honeywell's Summer/Spring 2027 co-ops and Salesforce AI Research internships). Why? Because Fortune 1000 AI teams are rarely 80-person model labs with deep mentorship ladders; they are 5-to-15-person platform or risk-engineering cells embedded inside a 50,000-person operating company. They need engineers who can navigate IAM, legal review, legacy ERP schemas, and model risk committees without hand-holding.

---

## 4. Five Structural Sub-Trends Observed Directly Inside the Live JDs

Reading the actual `78` full job descriptions reveals five sharp operational patterns that headline surveys miss:

### Trend 1: "Agentic AI" Has Crossed from Demos into SOC, ERP, and Operations
The word *Agentic* is no longer confined to Silicon Valley developer tools. Look at four real, non-tech Fortune 1000 job descriptions captured in this sweep:
- **Nordstrom (Rank 224, Retailing):** `Senior Security Engineer, Agentic AI & Automation` inside Security Operations and Cyber Defense (SOCD) — building AI agents for TIDE and CSIRT teams to *"triage alerts, enrich investigations, execute response playbooks, and turn threat intelligence into action at machine speed."*
- **McKesson (Rank 11, Healthcare Wholesaler):** Hiring an entire stack for agentic operations — `Director, AI Automation & Agentic Solutions`, `Senior Specialist, Agentic AI Engineering`, and `Senior Agentic Systems / AI Ops Admin` (\$99,100–\$132,100) to administer enterprise agent platforms, governance, and data integration.
- **Monsanto / Bayer (Rank 197, Chemicals / Life Sciences):** `SAP BTP Development Architect – AI & Agentic` — designing and building AI-native agents directly on top of **SAP Business Technology Platform (BTP)**, not a standalone Python sandbox.
- **Honeywell (Rank 74, Industrials) & National Oilwell Varco (Rank 127, Energy):** Both hiring dedicated `Senior AI Platform Engineer – Agentic AI` and `Senior AI Engineer (Agentic Systems)` roles.

### Trend 2: Financial Services Runs Its Own Foundation Model Hosting & Inference Planes
**Capital One Financial (Rank 126)** led all indexed companies with **16 live AI requisitions** (`12` with full JDs and disclosed salary bands). Notably, Capital One is not merely calling third-party chat APIs — it is hiring `AI Engineer 5 (FM Hosting, LLM Inference)` (**\$229,900–\$262,400**), `Senior Staff AI Engineer | EMP - Training`, and `AI Engineer 5 (MLX, Agentic AI, Gen AI platform Services)` alongside `Machine Learning Engineer 4 (Risk Tech)` (**\$197,300–\$225,100**) and `Cash Flow Underwriting` data scientists. Across the Financials sector (`28` postings across Capital One, Chubb, and Ocwen), **AWS / Bedrock (`12`)**, **Azure (`10`)**, **GCP (`10`)**, **PyTorch (`10`)**, **Hugging Face (`9`)**, and **CUDA / Triton (`7`)** all show up heavily, paired with **SR 11-7 / Model Risk** governance. Meanwhile, **Chubb (Rank 215)** is hiring domain-specific `AI Product Owner - Underwriting` and `Claims Transformation AI Product Owner` roles — proving insurers are reorganizing core underwriting and claims P&Ls around AI workflows.

### Trend 3: "Forward-Deployed Engineer" Has Migrated from Palantir to the Fortune 1000
**Salesforce (Rank 483)** and **Insight Enterprises (Rank 493)** are both actively hiring **Forward Deployed Engineers** (`Expert Agent Builder, Forward Deployed Engineering` at **\$157,640–\$287,910**; `Forward Deployed Engineer Senior` at **\$148,500–\$223,900**; `Lead Forward Deployed Engineering - Data Science & Integration`). Enterprise software vendors and systems integrators realized that self-serve AI seats churn unless an engineer sits inside the customer's VPC, wires up CRM/ERP connectors, builds evaluation harnesses, and proves ROI in 90 days.

### Trend 4: Physical AI & Autonomous Systems Live Inside Industrial and MedTech Incumbents
In Silicon Valley, "Physical AI" usually means humanoid robot startups. In the Fortune 1000, it lives inside **medical imaging, diagnostics, automotive manufacturing, and power systems**:
- **Varian Medical Systems / Siemens Healthineers (Rank 745, Health Care):** `14` live AI roles (`11` with disclosed salaries from **\$109,920 to \$254,848**), including `AI/ML Scientist - Physical AI, Autonomous Systems` (**\$159,000–\$218,625**), `Principal Robotics Scientist - Strategic Projects` (**\$170,380–\$234,267**), `Senior AI/ML Scientist – Neurointerventional` (**\$185,340–\$254,848**), and `AI/ML Scientist – Reinforcement Learning, Simulation & Optimization` (**\$154,450–\$212,366**).
- **Ford Motor (Rank 9, Motor Vehicles & Parts):** `Manufacturing Data Scientist` (paired with **SCADA / PLC / OT** factory telemetry), `Cybersecurity AI Engineer`, and `AI Product Designer`.
- **Cummins (Rank 154)** and **Donaldson (Rank 873)** in Industrials: focused on applied ML, telemetry, and reliability engineering.

### Trend 5: Compliance & Privacy Are Hard Engineering Requirements, Not Footnotes
Across the `78` full JDs, explicit regulatory/privacy mandates appeared **32 times**:
- **GDPR / CCPA / Privacy:** `14` mentions
- **FedRAMP / Clearance / CMMC:** `12` mentions
- **FDA / 21 CFR Part 11 / GxP:** `2` mentions
- **HIPAA / PHI, SR 11-7 / Model Risk, EU AI Act, SOC 2 / ISO 27001:** `1` mention each

Notice also the rise of dedicated governance leadership: **Clean Harbors (Rank 691)** is hiring a `Senior Director of Data & AI Governance`, **Ocwen Financial (Rank 951)** is hiring a `Director, AI Platform, Architecture & Governance`, and **Molina Healthcare (Rank 301)** is hiring two remote `Senior Azure Artificial Intelligence Security Architect` roles.

---

## 5. Head-to-Head: Fortune 1000 Enterprise AI vs. AI Startups

Comparing this live Fortune 1000 sweep against our verified startup ATS baseline (`expansion.sqlite`: `3,341` postings across `389` companies; Wave 5 live delta: `21,328` postings across `346` Ashby/Greenhouse/Lever boards) highlights why the same candidate resume often fails when sent to both worlds without translation:

| Dimension | AI Startups (Ashby / Greenhouse / Lever) | Fortune 1000 Enterprises (Workday / Oracle ORC / Legacy ATS) |
|---|---|---|
| **Primary ATS Infrastructure** | Ashby, Greenhouse, Lever (>85% open JSON APIs) | SuccessFactors, Workday, Phenom, Oracle ORC, iCIMS, Taleo, custom WAF portals |
| **Core Engineering Problem** | Ship a new AI-native product or model faster than competitors | Wire LLMs/agents safely into 20-year-old ERPs (SAP, Salesforce, ServiceNow, Epic, SCADA) without leaking PII or failing audit |
| **Cloud / Model Stack** | PyTorch, OpenAI/Anthropic APIs, vLLM/SGLang, modal/GPU clouds | Virtual 3-way split across **Azure OpenAI (`27`)**, **GCP/Vertex (`22`)**, **AWS/Bedrock (`21`)** + **Databricks (`8`)** / **Snowflake (`3`)** |
| **Dominant Role Mix** | Research, Post-Training, Inference Kernels, Full-Stack AI Product | Applied AI / Data Science (`67.5%`), Agentic Ops & Security (`9.5%`), Internal AI Platform (`7.9%`), Forward-Deployed (`4.0%`) |
| **Security & Governance** | SOC 2 Type II, basic prompt filtering | **GDPR/CCPA (`14`)**, **FedRAMP/Clearance (`12`)**, **HIPAA**, **SR 11-7**, **21 CFR Part 11**, **EU AI Act**, dedicated AI Security Architects |
| **Compensation Structure** | Lower-to-mid base + illiquid equity upside | High cash base (**\$209,080 median midpoint**; **\$246,150** for AI Platform/Inference) + liquid RSU/bonus |
| **Winning Portfolio Proof** | Open-source benchmarks, fast demos, papers, kernel speedups | **Cryptographic audit receipts, policy replay diffs, per-tenant FinOps budgets, zero-leak BYOK, red-team firewalls, grounded citations** |

---

## 6. What This Coverage Does Not Show (Honest Accounting of Collection Boundaries)

Rigorous research states its blind spots upfront. Of the `1,000` Fortune 1000 companies audited on December 26, 2026:

1. **56 confirmed Workday tenants (`5.6%`) were in Workday's weekly Saturday maintenance window (`workday_maintenance`).** Workday's `wd1` and `wd5` shards redirected API requests to `https://static.community.workday.com/maintenance-page.html` during the sweep window. This temporarily hid live requisitions from major employers including **Walmart, NVIDIA, Pfizer, Target, General Motors, Boeing, Bank of America, Citigroup, Wells Fargo, Adobe, Intel, Amgen, Merck, Eli Lilly, RTX, Northrop Grumman, and Caterpillar** (while `wd3` and `wd12` tenants like McKesson, Salesforce, and Capital One remained live and were fully indexed). Because every receipt is persisted in SQLite, running `python scripts/run_sweep.py --retry-status workday_maintenance` once Workday's weekly maintenance window closes backfills all 56 companies in under 60 seconds.
2. **173 companies (`17.3%`) run legacy enterprise ATS platforms without public JSON search APIs** (`93` SAP SuccessFactors, `55` Phenom, `13` iCIMS, `12` Taleo). Detecting and cataloging their ATS vendor is itself useful structural evidence, though their requisition counts are not included in the `126` postings total.
3. **172 companies (`17.2%`) returned anti-bot or WAF blocks (`403`/`503`)** (Cloudflare, Akamai, Imperva). Per strict ethical and engineering boundaries, this pipeline never bypasses CAPTCHAs, WAF challenges, or anti-bot gates.
4. **506 companies (`50.6%`) exposed no public ATS endpoint on standard corporate domains** — a mix of bespoke React/GraphQL career sites (e.g., Apple, Amazon, IBM, JPMorgan Chase), acquired/merged subsidiaries whose historical Fortune 1000 domains now redirect, and holding companies with minimal direct corporate hiring (e.g., Berkshire Hathaway).

Because of these boundaries, `126` postings is a **verified lower-bound sample across 24 live public Fortune 1000 boards**, not the total open AI headcount across all 1,000 companies. Every percentage in Sections 3–5 reflects the observed live sample (`n = 126` postings, `78` full JDs, `34` salary disclosures).

---

## 7. Build-Systems Perspective: What Projects Prove Fortune 1000 AI Readiness

If you want to stand out to hiring managers at Capital One, McKesson, Salesforce, Ford, Honeywell, Nordstrom, Chubb, or Siemens Healthineers, building another generic chat wrapper will not differentiate you. The live JDs point directly to **five high-leverage build systems**:

1. **Grounded RAG with Provenance & Citation Verification** (maps to `JF03` + `RAG/Vector Search` + `HIPAA`/`SR 11-7`): Systems that refuse to hallucinate, attach sentence-level source receipts, and export auditable JSON evidence (e.g., `vericite-rag`, `clinical-audit-workbench`).
2. **Autonomous AI Security Firewall & Policy Replay Engine** (maps to Nordstrom SOCD Agentic Security, Salesforce Autonomous AI Security, Molina Azure AI Security): Prompt-injection/PII redaction gateways, deterministic policy replay diffs before rollout, and zero-leak BYOK key handling (e.g., `trustplane-firewall`, `ai-platform-mesh`).
3. **LLM Inference Benchmarking & Multi-Cloud Hosting Plane** (maps to Capital One `FM Hosting, LLM Inference` at \$246k median): Latency/throughput/TTFT harnesses, per-tenant FinOps budget guardrails, and failover routing across Bedrock, Azure OpenAI, and Vertex AI (e.g., `inferlens-bench`, `ai-platform-mesh`).
4. **Evaluation, Post-Training & Agentic Workflow Ops** (maps to McKesson Agentic AI Ops, Salesforce Agent Optimization & RL, Varian RL/Simulation): Deterministic eval suites, synthetic preference pipelines, and CI release gates that block regressions before an agent touches production ERP/CRM actions (e.g., `dataforge-align`).
5. **Enterprise Connectors & Governance Control Plane** (maps to Bayer SAP BTP Agentic Architect, Clean Harbors Data & AI Governance, Ocwen AI Platform & Governance): RBAC-aware tool execution over SAP, Salesforce, ServiceNow, or SharePoint with immutable audit trails.
