# Fortune 1000 Live AI Jobs Audit (v2 Full-Corpus Edition): The Saturday Maintenance Effect, Enterprise Stacks, Compensation, and the 21-Sector Map

**Edition:** v2 Full-Corpus Edition (Monday Post-Maintenance Sweep)  
**Audit Window:** December 26–28, 2026 (UTC; analytics generated December 30, 2026 UTC)  
**Universe Audited:** All **1,000 / 1,000** companies in the canonical Fortune 1000 registry (`data/fortune1000_registry.json`, SHA-256 `4780c4a22ee677f10217a1420bed32b72d8e44b510f733af1dc5960ef93450e0`)  
**Primary Store:** `data/fortune1000_jobs.sqlite` (`1,000` company receipts, `577` deduplicated live AI postings, `420` full job descriptions)  
**Structured Data Products:** `data/fortune1000_analytics.json`, `data/sector_scorecard.json`, `data/trend_deltas.json`  
**Startup Baseline Reference (Read-Only):** `expansion.sqlite` (`3,341` baseline postings / `389` startup boards; verified unmodified) plus Wave 5 live startup ATS delta (`21,328` postings across `346` Ashby/Greenhouse/Lever boards)

---

## 1. Executive Summary: What the Full 1,000-Company Monday Sweep Revealed

Most "Fortune 500 AI hiring" reports scrape 25 recognizable tech or banking brands and extrapolate to the entire economy. We took the slower, verifiable route: we built a resumable, multi-ATS collector (`Workday CXS`, `Oracle Recruiting Cloud`, `Greenhouse`, `Lever`, `Ashby`, `SmartRecruiters`) and audited **every single company from Rank 1 to Rank 1,000** over live HTTP — recording an explicit SQLite receipt for all 1,000 companies and respecting every `403`, anti-bot challenge, and maintenance page without bypassing a single gate.

Re-running the sweep on Monday, December 28 — after Workday's weekly Saturday maintenance window closed — expanded the verified corpus more than fourfold and exposed five concrete empirical findings:

1. **The "Saturday Maintenance Effect" caused a `+347%` jump in observable Fortune 1000 AI hiring (`129` → `577` postings).** On Saturday, December 26, Workday's `wd1` and `wd5` shards redirected API requests to `maintenance-page.html`, leaving `95` verified public ATS boards and `129` live AI postings across `25` companies. Once `wd1`/`wd5` came back online on Monday, December 28, verified public JSON ATS boards more than doubled to **`216`** (`+121`), actively hiring enterprises jumped to **`91`** (`+66`), live AI postings surged by **`+448` (`+347.3%`) to `577`**, and full job descriptions climbed from `80` to **`420`** (`+340`). Any labor-market tracker that schedules its weekly Fortune 1000 scrape on a Saturday systematically misses three-quarters of public Workday demand.
2. **Workday CXS and Oracle Recruiting Cloud are the real backbone of public Fortune 1000 AI hiring.** Across all 1,000 companies, **Workday (`151` verified/detected tenants; `518` postings, `89.8%`)** and **Oracle Recruiting Cloud (`34` verified boards; `56` postings, `9.7%`)** account for **99.5% of all collected Fortune 1000 AI requisitions**. By contrast, Greenhouse accounts for just `9` verified boards and `2` AI postings across the entire Fortune 1000. Meanwhile, **`784` companies (`78.4%`)** still sit behind unsupported legacy HTML ATS portals (`172`), anti-bot/WAF blocks (`146`), or custom/private career sites (`466`).
3. **Enterprise AI hiring centers on applied RAG, agentic operations, and internal inference platforms — not frontier pre-training.** Across `577` live AI postings, **`60.7%` (`350`)** sit in `JF03 · Applied AI, RAG & Data Science`, **`12.1%` (`70`)** in `JF04 · Agents & Autonomous Coding`, and **`6.1%` (`35`)** in `JF05 · Inference, Serving & AI Platform`. Frontier research (`JF01`) is **`5.2%` (`30`)**, concentrated at **Nvidia**, **Salesforce AI Research**, **Adobe**, **Intel**, and **Varian Medical Systems**, while `JF11 · Forward-Deployed & AI Solutions/GTM` (`28`, `4.9%`) and `JF09 · Security, Safety & Model Risk` (`19`, `3.3%`) have emerged as permanent Fortune 1000 functions.
4. **Multi-cloud parity, explicit Claude/OpenAI model mentions, and brownfield ERP integration define the 420 full JDs.** Across all `420` full job descriptions, **AWS / Bedrock (`162`)**, **RAG / Vector Search (`138`)**, **Azure / Azure OpenAI (`133`)**, and **GCP / Vertex AI (`117`)** lead the cloud stack, followed by **LangChain / LangGraph / MCP (`94`)**, **PyTorch (`94`)**, and **Databricks (`83`)**. Notably, **Anthropic / Claude (`36` mentions)** edged ahead of **OpenAI / GPT (`28`)** in explicit JD requirements. Those modern stacks are wired directly into legacy enterprise plumbing: **Kafka / Spark / Airflow (`45`)**, **SharePoint / M365 (`28`)**, **Salesforce (`14`)**, **SAP / S4HANA (`12`)**, **Epic / HL7 / FHIR (`12`)**, **ServiceNow (`6`)**, **SCADA / PLC / OT (`3`)**, and **Mainframe / COBOL (`1`)**.
5. **Broader national coverage reset the median USD base salary to \$168,750, while AI Platform/Inference (`\$228,675`) and Forward-Deployed Engineering (`\$222,775`) lead pay.** Across **`98`** postings disclosing USD base salary ranges, the **median midpoint is \$168,750** (interquartile range **\$137,188–\$211,112**). `JF05 · Inference, Serving & AI Platform` remains the highest-paying job family at a **\$228,675 median midpoint** (`n = 8`), just ahead of `JF11 · Forward-Deployed & AI Solutions/GTM` (**\$222,775**, `n = 3`), with individual roles reaching **\$206,400–\$384,675** (Adobe) and **\$242,100–\$332,900** (Ameriprise Financial).

---

## 2. The "Saturday Maintenance Effect": A Cautionary Tale for Labor-Market Scrapers

A methodological discovery from running two full-universe sweeps 48 hours apart (`data/trend_deltas.json`) deserves its own section because it explains why many published enterprise job-market datasets disagree by 3x–4x.

Workday hosts a large share of Fortune 1000 career portals on its `wd1` and `wd5` multi-tenant shards, which undergo routine weekend maintenance on Saturdays. During our Saturday, December 26 sweep, `56` confirmed Workday tenants returned `maintenance-page.html` — temporarily hiding **Booz Allen Hamilton, Nvidia, HP, Adobe, State Street, MasterCard, Micron, Pall, Intel, Allstate, General Mills, Visa, Merck, Equinix, Northrop Grumman, Nike, 3M, Coca-Cola, and Ameriprise Financial**, while `wd3`/`wd12` tenants (such as Capital One, McKesson, Salesforce, and Varian) stayed online.

When we re-ran the sweep on Monday, December 28, `workday_maintenance` dropped to **`0`** and the full-corpus picture snapped into focus:

| Metric | Saturday Dec 26 (`wd1`/`wd5` Maintenance) | Monday Dec 28 (Full Corpus) | Delta | % Change |
|---|---:|---:|---:|---:|
| **Companies Audited** | 1,000 | 1,000 | 0 | 0.0% |
| **Verified Public JSON ATS Boards** | 95 | **216** | +121 | +127.4% |
| **Actively Hiring AI Enterprises (`indexed`)** | 25 | **91** | +66 | +264.0% |
| **Live AI Postings Collected** | 129 | **577** | **+448** | **+347.3%** |
| **Postings with Full Job Descriptions** | 80 | **420** | +340 | +425.0% |
| **Postings Disclosing USD Base Salary** | 34 | **98** | +64 | +188.2% |
| **Median Midpoint Base Salary (USD)** | \$209,080 | **\$168,750** | -\$40,330 | -19.3% |

### Why Did the Median Base Salary Shift Down by \$40,330?
The drop from \$209,080 to \$168,750 is a **sample-composition correction, not a pay cut**. On Saturday, the `34` salary disclosures came almost exclusively from high-cost HQ/platform bands at Capital One, Salesforce, and Varian Medical Systems. Once Monday brought `64` additional disclosed bands online across **State Street, Pall, General Mills, Hartford, 3M, HP, MasterCard, Adobe, and McKesson**, the median reflected the real national Fortune 1000 distribution — including Midwest/East Coast corporate data science and agentic operations bands — while top-of-market engineering and leadership bands actually moved higher (e.g., Adobe's `Director of Engineering – Machine Learning & AI Products` at **\$206,400–\$384,675** and Ameriprise Financial's `Vice President - Forward Deployed Engineer` at **\$242,100–\$332,900**).

---

## 3. Full 1,000-Company Coverage & ATS Topology Accounting

Every company in the Fortune 1000 received a timestamped SQLite receipt (`company_receipts`). Zero companies were skipped and zero figures were extrapolated.

| Audit Status | Companies | Share of F1000 | What It Means in Practice |
|---|---:|---:|---|
| **`indexed`** (live AI postings collected) | **91** | 9.1% | Verified public JSON ATS returned active AI requisitions (`577` postings, `420` full JDs) |
| **`zero_ai_roles`** (verified ATS, 0 AI roles) | **125** | 12.5% | Verified public JSON ATS returned `200 OK`, but zero open roles matched AI/ML/LLM/Data Science filters |
| **`workday_maintenance`** | **0** | 0.0% | All Workday shards online during the Monday sweep |
| **`unsupported_ats`** (legacy/custom HTML ATS) | **172** | 17.2% | Careers page confirmed SAP SuccessFactors (`92`), Phenom (`55`), iCIMS (`13`), or Oracle Taleo (`12`) |
| **`blocked_antibot`** (WAF / Cloudflare / Akamai `403`) | **146** | 14.6% | Careers domain returned `403`/`503` or anti-bot interstitial; respected immediately with zero bypass attempts |
| **`no_public_ats_found`** (custom portal, acquired, or login-gated) | **466** | 46.6% | Bespoke frontend JS, acquired parent domain, or holding company without a public JSON ATS |
| **`http_error`** | **0** | 0.0% | Zero unhandled collector crashes |
| **Total Audited** | **1,000** | **100.0%** | **100% of canonical Fortune 1000 registry** |

### Enterprise ATS Concentration
Among the `216` verified public JSON ATS boards (`91` indexed + `125` zero AI roles), the distribution across vendors is stark:
- **Workday CXS:** `151` detected tenants (`75` indexed, `75` zero AI roles, `1` WAF-blocked) → **`518` live AI postings (`89.8%`)**
- **Oracle Recruiting Cloud (ORC):** `34` verified boards (`15` indexed, `19` zero AI roles) → **`56` live AI postings (`9.7%`)**
- **SmartRecruiters:** `23` verified boards → **`1` live AI posting (`0.2%`)**
- **Greenhouse:** `9` verified boards (`1` indexed, `8` zero AI roles) → **`2` live AI postings (`0.3%`)**
- **Lever / Ashby:** `0` verified boards in the Fortune 1000

Any recruiting tool, candidate search engine, or macro labor tracker that only integrates Ashby, Greenhouse, and Lever sees **fewer than 1% of Fortune 1000 companies** and **0.3% of live public Fortune 1000 AI postings**.

---

## 4. Top 20 Hiring Fortune 1000 Enterprises (Real Titles & Disclosed Pay)

The table below lists the **top 20 actively hiring Fortune 1000 enterprises** directly from `data/fortune1000_jobs.sqlite`, showing their Fortune rank, sector, ATS vendor, live AI posting count, full JDs fetched, and representative live titles with exact disclosed USD base salary ranges where published.

| # | F1000 Rank | Company | Sector | ATS | Live AI Roles | Full JDs | Representative Live Titles & Disclosed USD Base Ranges |
|---:|---:|---|---|---|---:|---:|---|
| 1 | 475 | **Booz Allen Hamilton Holding** | Technology | Workday | **57** | 12 | `Artificial Intelligence and Machine Learning Engineer, Senior`; `Artificial Intelligence Solutions Architect, Lead`; `Artificial Intelligence and Optimization Engineer` |
| 2 | 553 | **Nvidia** | Technology | Workday | **55** | 12 | `AI Research Scientist`; `Senior Research Scientist, User Simulation and Advanced Synthetic Data Generation`; `Senior Compiler Engineer, Machine Learning – GPU`; `Applied Machine Learning Engineer, AI for VLSI Design` |
| 3 | 19 | **HP** | Technology | Workday | **20** | 12 | `Software Engineering - Distributed Agentic AI Systems` (**\$130,700–\$205,200**); `Data Scientist` (**\$105,050–\$161,800**); `AI Data Scientist` |
| 4 | 605 | **Adobe Systems** | Technology | Workday | **20** | 11 | `Director of Engineering – Machine Learning & AI Products` (**\$206,400–\$384,675**); `Sr Staff Machine Learning Engineer, Adobe Firefly Services` (**\$190,200–\$345,650**); `Lead Machine Learning Engineer - Incubation` (**\$169,700–\$321,100**) |
| 5 | 11 | **McKesson** | Wholesalers | Workday | **17** | 13 | `Lead Data Scientist – Commercial Intelligence & ML Operations` (**\$155,300–\$258,800**); `Strategic Data Scientist` (**\$108,800–\$181,300**); `Senior Agentic Systems / AI Ops Admin` (**\$99,100–\$132,100**) |
| 6 | 278 | **State Street Corp.** | Financials | Workday | **17** | 12 | `Agentic AI Engineer, Vice President` (**\$120,000–\$217,500**); `CDAIO AI Governance, Vice President` (**\$120,000–\$217,500**); `Generative AI Platform Manager, Vice President` (**\$120,000–\$217,500**) |
| 7 | 126 | **Capital One Financial** | Financials | Workday | **16** | 12 | `AI Engineer 5 (FM Hosting, LLM Inference)` (**\$229,900–\$262,400**); `AI Engineer 5 (Gen AI Platform Services: Agentic AI)` (**\$229,900–\$262,400**); `Machine Learning Engineer 5 - Finance Tech` (**\$229,900–\$262,400**) |
| 8 | 308 | **MasterCard** | Business Services | Workday | **16** | 12 | `Principal Data Scientist` (**\$154,000–\$247,000**); `Lead AI Engineer (AI & Data Strategy)` (**\$134,000–\$214,000**); `Lead Data Scientist (Graph Machine Learning)` (**\$134,000–\$214,000**) |
| 9 | 745 | **Varian Medical Systems** | Health Care | Workday | **14** | 12 | `Senior AI/ML Scientist – Neurointerventional` (**\$185,340–\$254,848**); `Principal Robotics Scientist - Strategic Projects` (**\$170,380–\$234,267**); `AI/ML Scientist - Physical AI, Autonomous Systems` (**\$159,000–\$218,625**) |
| 10 | 190 | **Micron Technology** | Technology | Workday | **12** | 10 | `Staff GenAI Engineer - Silicon Design`; `Principal AI Security Technologist`; `AI Product Owner` |
| 11 | 796 | **Pall** | Industrials | Workday | **12** | 11 | `Director, AI Product Manager` (**\$190,000–\$260,000**); `AI Platform Architect - Onsite` (**\$170,000–\$230,000**); `AI Platform Engineer` (**\$150,000–\$200,000**); `Senior Bioinformatics Data Scientist - Computational Protein Design` |
| 12 | 52 | **Intel** | Technology | Workday | **11** | 11 | `AI Applied Research Scientist`; `Senior Compiler Engineer`; `Chief Robotics Application Engineer`; `Memory Research Scientist / Engineer` |
| 13 | 89 | **Allstate** | Financials | Workday | **11** | 11 | `Data Scientist Manager - Remote` (**\$146,000–\$190,000**); `Applied Machine Learning Engineer Consultant II – Software Engineering Emphasis`; `Data Scientist Senior Consultant (Hybrid)` |
| 14 | 171 | **General Mills** | Food, Bev. & Tobacco | Workday | **11** | 11 | `Lead Operations Research Scientist - Trade Optimization` (**\$128,900–\$214,900**); `Sr. D&T Data Scientist - Supply Chain/Manufacturing` (**\$110,800–\$184,800**); `Agentic Commerce Strategist` (**\$110,800–\$166,300**) |
| 15 | 215 | **Chubb** | Financials | Oracle ORC | **11** | 0 | `AI Product Owner - Underwriting`; `Claims Transformation AI Product Owner`; `Lead AI/ML Engineer` |
| 16 | 238 | **Visa** | Business Services | Workday | **11** | 11 | `Director, AI Engineer` (multiple openings); `Data Scientist, Featurespace` |
| 17 | 71 | **Merck** | Health Care | Workday | **10** | 10 | `Associate Specialist - AI Engineer, Agentic Products-FDE` (cohort hiring for internal Forward-Deployed Agentic Engineering) |
| 18 | 74 | **Honeywell International** | Industrials | Oracle ORC | **10** | 9 | `Lead AI Engineer`; `AI Product Operations Lead`; `AI Engineer II`; `Artificial Intelligence/Machine Learning - Summer 2027 Intern` |
| 19 | 197 | **Monsanto (Bayer)** | Chemicals | Workday | **10** | 10 | `Head of Machine Learning Research`; `Lead Software Engineer Agentic AI Platform`; `SAP BTP Development Architect – AI & Agentic` |
| 20 | 483 | **salesforce.com** | Technology | Workday | **10** | 10 | `Research Scientist - Salesforce AI Research` (**\$117,200–\$313,700**); `Expert Agent Builder, Forward Deployed Engineering` (**\$157,640–\$287,910**); `Lead AI Engineer - Agent Optimization & RL` (**\$172,500–\$260,100**) |

*Just outside the top 20 (tied at 10 or 9 postings):* **Equinix** (Rank 884, Telecommunications, `10` roles including `AI Engineer, Trust & Evaluation`), **Ford Motor** (Rank 9, `9` roles), **Express Scripts** (Rank 22, `9` roles), **Cigna** (Rank 90, `9` roles), and **Hartford Financial Services Group** (Rank 160, `9` roles including `Sr. Analyst Model Risk & AI, Model Governance` at **\$108,000–\$162,000**). Notable non-tech Workday giants also surfaced in the 6–7 posting tier: **Nike** (`7` roles including `Lead Data Scientist - Nike Sports Research Lab`), **Northrop Grumman** (`7` roles including `Space Systems Principal/Sr Principal AI Engineer Software`), **Travelers** (`7`), **AIG** (`6`), **Coca-Cola** (`6`), and **3M** (`6`, including `Agentic AI Architect, Enterprise Applications` at **\$221,591–\$270,834**).

---

## 5. What Fortune 1000 Companies Are Actually Hiring For (Job Families, Seniority & Pay)

### 5.1 Complete 12-Family Distribution (`n = 577` Live AI Postings)

Every single job family in our 12-family taxonomy is now populated in the live Fortune 1000 corpus — including `JF06 · GPU Kernels, Compilers & Training Infra` (`6`) and `JF07 · AI Hardware & Custom Silicon` (`3`), which had zero postings during Saturday maintenance before Nvidia, Intel, and Micron came back online.

| Job Family | Postings | Share | Disclosed Pay (`n`) | Median Midpoint (USD) | Representative Live Roles |
|---|---:|---:|---:|---:|---|
| `JF03 · Applied AI, RAG & Data Science` | **350** | 60.7% | 51 | \$157,500 | `Director of Engineering – ML & AI Products` (Adobe, \$206.4k–\$384.7k); `Lead Data Scientist` (McKesson, \$155.3k–\$258.8k) |
| `JF04 · Agents & Autonomous Coding` | **70** | 12.1% | 10 | \$131,150 | `Agentic AI Architect, Enterprise Applications` (3M, \$221.6k–\$270.8k); `Agentic AI Engineer, VP` (State Street, \$120k–\$217.5k); `Distributed Agentic AI Systems` (HP, \$130.7k–\$205.2k) |
| `JF05 · Inference, Serving & AI Platform` | **35** | 6.1% | 8 | **\$228,675** | `AI Engineer 5 (FM Hosting, LLM Inference)` (Capital One, \$229.9k–\$262.4k); `AI Platform Architect` (Pall, \$170k–\$230k) |
| `JF01 · Frontier Research & Pre-Training` | **30** | 5.2% | 10 | \$164,620 | `Research Scientist - Salesforce AI Research` (\$117.2k–\$313.7k); `PhD Research Scientist, Fundamental Generative AI` (Nvidia) |
| `JF11 · Forward-Deployed & AI Solutions/GTM` | **28** | 4.9% | 3 | \$222,775 | `VP - Forward Deployed Engineer` (Ameriprise Financial, \$242.1k–\$332.9k); `Expert Agent Builder, FDE` (Salesforce, \$157.6k–\$287.9k); `VP, Forward Deployed AI Engineering` (Prudential) |
| `JF09 · Security, Safety & Model Risk` | **19** | 3.3% | 4 | \$144,800 | `SMTS: Autonomous AI Security` (Salesforce, \$148.5k–\$223.9k); `Sr Lead Software Engineer, AI Security Platform` (Northern Trust, \$114.5k–\$194.7k); `AVP, Artificial Intelligence Audit` (State Street, \$80k–\$140k) |
| `JF08 · Robotics & Physical AI` | **17** | 2.9% | 3 | \$202,323 | `Principal Robotics Scientist` (Varian, \$170.4k–\$234.3k); `Chief Robotics Application Engineer` (Intel); `Developer Relations Manager - Robotics & GenAI` (Nvidia) |
| `JF12 · AI Product, Design & Governance Ops` | **12** | 2.1% | 6 | \$163,037 | `Director, AI Product Manager` (Pall, \$190k–\$260k); `CDAIO AI Governance, VP` (State Street, \$120k–\$217.5k); `Lead AI Product Manager` (Voya, \$131k–\$183.7k) |
| `JF06 · GPU Kernels, Compilers & Training Infra` | **6** | 1.0% | 0 | — | `Senior Compiler Engineer, ML – GPU` (Nvidia); `Senior ML Applications and Compiler Engineer, LPX` (Nvidia); `Senior Compiler Engineer` (Intel) |
| `JF02 · Post-Training, RL & Alignment` | **5** | 0.9% | 2 | \$201,751 | `Senior AI/ML Scientist – Neurointerventional` (Varian, \$185.3k–\$254.8k); `AI Engineer, Trust & Evaluation` (Equinix); `Senior Research Scientist, User Simulation & Synthetic Data` (Nvidia) |
| `JF07 · AI Hardware & Custom Silicon` | **3** | 0.5% | 0 | — | `Staff GenAI Engineer - Silicon Design` (Micron); `Senior Hardware Architect Artificial Intelligence` (Nvidia) |
| `JF10 · Clinical, Bio & Regulated AI` | **2** | 0.3% | 1 | — | `AI Scientist, Digital and Automation Collaborations` (Varian, \$177.8k–\$244.4k); `Senior Bioinformatics Data Scientist - Computational Protein Design` (Pall) |

### 5.2 Seniority Skew & Work-Mode Disclosure (`n = 577`)
- **Mid / IC:** `210` (`36.4%`)
- **Staff / Principal / Lead:** `163` (`28.2%`)
- **Senior:** `131` (`22.7%`)
- **Exec / VP / Director:** `38` (`6.6%`)
- **Intern / Entry:** `35` (`6.1%`)

**57.5% (`332 / 577`) of all open Fortune 1000 AI roles are Senior, Staff/Principal/Lead, or Director/VP+**, while only **`6.1%` (`35`)** are entry-level or internships (notably Merck's `Associate Specialist - AI Engineer, Agentic Products-FDE` cohort, Nvidia/Adobe 2026–2027 New College Grad research tracks, and Honeywell co-ops). On work mode, **`537` (`93.1%`)** leave remote/hybrid policy unspecified in structured ATS metadata, with **`19` Hybrid**, **`18` Remote**, and **`3` Onsite** explicitly tagged.

---

## 6. Cloud/AI Stack, Legacy ERP & Compliance Breakdown (`n = 420` Full JDs)

Extracting deterministic technical, legacy-system, and regulatory signals across all **`420` full job descriptions** shows exactly what Fortune 1000 AI engineers touch on Monday morning.

### 6.1 Cloud, Framework & Model Stack Mentions (`n = 420` Full JDs)

| Stack / Framework | Mentions | Share of Full JDs | Delta vs. Saturday | Practical Takeaway |
|---|---:|---:|---:|---|
| **AWS / Bedrock** | **162** | 38.6% | +140 | #1 enterprise cloud target once Workday `wd1`/`wd5` reopened |
| **RAG / Vector Search** | **138** | 32.9% | +118 | Grounded retrieval over proprietary docs is the #1 architecture pattern |
| **Azure / Azure OpenAI** | **133** | 31.7% | +104 | Co-dominant with AWS inside Financials, Wholesalers, and Industrials |
| **GCP / Vertex AI** | **117** | 27.9% | +94 | Strong #3; leads in Food & Beverage, Auto, Retail, and Telecom |
| **LangChain / LangGraph / MCP** | **94** | 22.4% | +83 | Tied with PyTorch; MCP & graph orchestration entered enterprise specs |
| **PyTorch** | **94** | 22.4% | +71 | Default deep learning runtime across Tech, Health Care, and Defense |
| **Databricks** | **83** | 19.8% | +74 | Leads Snowflake (`25`) by more than 3-to-1 in live Fortune 1000 AI JDs |
| **TensorFlow / JAX** | **72** | 17.1% | +58 | Still heavily maintained in legacy enterprise ML estates |
| **Kubernetes / Docker** | **63** | 15.0% | +53 | Standard deployment substrate for internal AI platforms |
| **Anthropic / Claude** | **36** | 8.6% | +34 | Surged from `2` to `36`, **surpassing OpenAI / GPT (`28`)** in explicit mentions |
| **Hugging Face** | **36** | 8.6% | +25 | Open-weights model hub for private VPC hosting and evals |
| **OpenAI / GPT** | **28** | 6.7% | +24 | Often referenced via Azure OpenAI (`133`) rather than direct API |
| **Snowflake** | **25** | 6.0% | +22 | Secondary enterprise data warehouse behind Databricks (`83`) |
| **CUDA / Triton Kernels** | **22** | 5.2% | +14 | Concentrated in Nvidia, Intel, Capital One, and Adobe |
| **vLLM / SGLang / TensorRT** | **16** | 3.8% | +15 | Self-hosted serving engines for latency/cost-sensitive workloads |
| **Fine-Tuning / LoRA / RLHF** | **12** | 2.9% | +7 | Niche compared to RAG (`138`) — enterprises prefer retrieval over retraining |

### 6.2 Brownfield Legacy Enterprise Systems (`n = 420` Full JDs)
Fortune 1000 AI engineering is brownfield integration work. Across the `420` full JDs, legacy systems of record appeared **121 times**:
- **Kafka / Spark / Airflow:** `45` mentions (`10.7%` of full JDs) — the data-streaming backbone feeding enterprise RAG and feature stores.
- **SharePoint / M365:** `28` mentions (`6.7%`) — where unstructured corporate knowledge actually lives.
- **Salesforce:** `14` mentions (`3.3%`) — CRM workflows and Agentforce/FDE integrations.
- **SAP / S4HANA:** `12` mentions (`2.9%`) — ERP, supply chain, and SAP BTP agentic architectures (General Mills, Bayer/Monsanto, McKesson, Honeywell).
- **Epic / HL7 / FHIR:** `12` mentions (`2.9%`) — clinical and health-plan records across Health Care and Financials/Insurance.
- **ServiceNow:** `6` mentions (`1.4%`) — IT service management and enterprise ticketing automation.
- **SCADA / PLC / OT:** `3` mentions — factory floor and industrial telemetry (Ford, Aerospace, Financials/Industrial risk).
- **Mainframe / COBOL:** `1` mention — core banking/insurance modernization.

### 6.3 Compliance & Regulatory Mandates (`n = 420` Full JDs)
Governance is an explicit engineering requirement across **111 mandate mentions**:
- **GDPR / CCPA / Privacy:** `36` mentions (`8.6%` of full JDs)
- **FedRAMP / Clearance / CMMC:** `23` mentions (`5.5%`) — driven by Booz Allen Hamilton, Northrop Grumman, and federal health/cloud teams
- **FDA / 21 CFR Part 11 / GxP:** `12` mentions (`2.9%`) — life sciences, medtech, and regulated manufacturing (Varian, Pall, Merck, Bayer)
- **SR 11-7 / Model Risk:** `10` mentions (`2.4%`) — banking and insurance model validation (Capital One, State Street, Hartford, MasterCard)
- **SOC 2 / ISO 27001:** `10` mentions (`2.4%`)
- **NIST AI RMF:** `8` mentions (`1.9%`) — jumped from `0` on Saturday to `8` on Monday
- **HIPAA / PHI:** `6` mentions (`1.4%`)
- **EU AI Act:** `5` mentions (`1.2%`)
- **PCI-DSS / SOX:** `1` mention

---

## 7. Updated 21-Sector Scorecard Summary

Our deterministic sector scorecard (`data/sector_scorecard.json`) classifies all **21 Fortune 1000 sectors** by public ATS openness, live AI hiring volume, dominant stack, and compliance burden: **12 High Signal**, **6 Emerging**, and **3 Opaque / Low Public ATS**.

| Tier | Sector | F1000 Cos | Verified ATS | Openness | AI Postings | Roles / Verified Co | Top Cloud Stack | Top Compliance |
|---|---|---:|---:|---:|---:|---:|---|---|
| **High Signal** | Technology | 92 | 16 | 17.4% | **196** | 12.25 | PyTorch, AWS, Azure | FedRAMP, SOC 2, GDPR |
| **High Signal** | Financials | 137 | 41 | 29.9% | **112** | 2.73 | AWS, RAG, Azure | GDPR, SR 11-7, NIST AI RMF |
| **High Signal** | Health Care | 69 | 18 | 26.1% | **60** | 3.33 | AWS, RAG, PyTorch | GDPR, FedRAMP, FDA/GxP |
| **High Signal** | Industrials | 46 | 11 | 23.9% | **39** | 3.55 | RAG, Azure, K8s | FDA/GxP, HIPAA, SOC 2 |
| **High Signal** | Business Services | 48 | 9 | 18.8% | **38** | 4.22 | RAG, Databricks, LangChain | GDPR, SOC 2, NIST AI RMF |
| **High Signal** | Wholesalers | 44 | 11 | 25.0% | **29** | 2.64 | Azure, RAG, GCP | GDPR, HIPAA |
| **High Signal** | Food, Beverages & Tobacco | 47 | 13 | 27.7% | **21** | 1.62 | GCP, Azure, AWS | GDPR |
| **High Signal** | Aerospace & Defense | 22 | 3 | 13.6% | **14** | 4.67 | PyTorch, AWS, Azure | FedRAMP, SOC 2, NIST |
| **High Signal** | Chemicals | 34 | 13 | 38.2% | **11** | 0.85 | AWS, Azure, PyTorch | FDA/GxP, EU AI Act, GDPR |
| **High Signal** | Household Products | 25 | 5 | 20.0% | **11** | 2.20 | AWS, Azure, GCP | — |
| **High Signal** | Motor Vehicles & Parts | 25 | 5 | 20.0% | **11** | 2.20 | GCP, AWS, LangChain | — |
| **High Signal** | Telecommunications | 17 | 4 | 23.5% | **10** | 2.50 | GCP, K8s, PyTorch | SOC 2, NIST AI RMF |
| **Emerging** | Apparel | 15 | 2 | 13.3% | **7** | 3.50 | AWS, Databricks, K8s | — |
| **Emerging** | Retailing | 83 | 10 | 12.0% | **7** | 0.70 | GCP, AWS, Azure | GDPR |
| **Emerging** | Energy | 139 | 21 | 15.1% | **6** | 0.29 | AWS, Azure | — |
| **Emerging** | Hotels, Restaurants & Leisure | 22 | 5 | 22.7% | **3** | 0.60 | — | — |
| **Emerging** | Media | 20 | 7 | 35.0% | **1** | 0.14 | Databricks, Snowflake | — |
| **Emerging** | Materials | 41 | 6 | 14.6% | **1** | 0.17 | AWS, Snowflake, RAG | — |
| **Opaque** | Transportation | 34 | 9 | 26.5% | **0** | 0.00 | — | — |
| **Opaque** | Engineering & Construction | 24 | 5 | 20.8% | **0** | 0.00 | — | — |
| **Opaque** | Food & Drug Stores | 16 | 2 | 12.5% | **0** | 0.00 | — | — |

Three sector insights stand out:
- **Financials (`112` postings across `41` verified boards)** is the broadest non-tech AI employer in the Fortune 1000 — spanning banking (State Street, Capital One), insurance (Allstate, Chubb, Hartford, Travelers, AIG, Unum), and wealth/asset management (Ameriprise, Prudential, Northern Trust, Voya).
- **Retailing (`12.0%` ATS openness, `83` F1000 firms)** and **Energy (`15.1%` openness, `139` F1000 firms)** look artificially quiet in public JSON APIs not because they lack AI budgets, but because their largest employers run custom career portals or SuccessFactors/Phenom stacks.
- **Transportation, Engineering & Construction, and Food & Drug Stores** remain `Opaque / Low Public ATS` (`0` observed AI postings across `16` verified public boards), making them prime candidates for future HTML/Phenom/SuccessFactors connector work or direct investor-call analysis.

---

## 8. Head-to-Head: Fortune 1000 Enterprise AI vs. AI Startups

Comparing this `577`-posting Fortune 1000 corpus against our read-only startup ATS baseline (`expansion.sqlite`: `3,341` postings across `389` startup boards; Wave 5 live delta: `21,328` postings across `346` Ashby/Greenhouse/Lever boards) shows why the same engineering resume rarely converts in both markets without reframing:

| Dimension | AI Startups (Ashby / Greenhouse / Lever) | Fortune 1000 Enterprises (Workday / Oracle ORC / Legacy ATS) |
|---|---|---|
| **Primary ATS Infrastructure** | Ashby, Greenhouse, Lever (>85% open JSON APIs) | Workday (`89.8%` of public postings), Oracle ORC (`9.7%`), plus SuccessFactors/Phenom/iCIMS/Taleo (`172` HTML portals) |
| **Core Engineering Problem** | Ship a new AI-native product or model faster than peers | Wire LLMs/agents safely into Kafka, SharePoint, SAP, Salesforce, Epic, and ServiceNow without leaking PII or failing audit |
| **Cloud & Model Stack** | PyTorch, direct OpenAI/Anthropic APIs, vLLM/SGLang, GPU clouds | Three-way cloud split (**AWS `162`**, **Azure `133`**, **GCP `117`**) + **RAG (`138`)**, **LangGraph/MCP (`94`)**, **Databricks (`83`)**, **Claude (`36`) > OpenAI (`28`)** |
| **Dominant Role Mix** | Research, Post-Training, Inference Kernels, Full-Stack AI Product | Applied AI/RAG (`60.7%`), Agentic Ops (`12.1%`), Internal AI Platform (`6.1%`), Research (`5.2%`), Forward-Deployed (`4.9%`), Security/Model Risk (`3.3%`) |
| **Security & Governance** | SOC 2 Type II, basic prompt filtering | **GDPR/CCPA (`36`)**, **FedRAMP/Clearance (`23`)**, **FDA/GxP (`12`)**, **SR 11-7 (`10`)**, **SOC 2 (`10`)**, **NIST AI RMF (`8`)**, **HIPAA (`6`)**, **EU AI Act (`5`)** |
| **Compensation Structure** | Lower-to-mid cash base + illiquid equity upside | Liquid cash base (**\$168,750 median midpoint**, IQR **\$137k–\$211k**; **\$228,675** for AI Platform/Inference, **\$222,775** for Forward-Deployed) + liquid RSU/bonus |
| **Winning Portfolio Proof** | Open-source benchmarks, fast demos, papers, kernel speedups | **Cryptographic audit receipts, grounded citations, policy replay diffs, per-tenant FinOps budgets, zero-leak BYOK, red-team firewalls** |

---

## 9. Honest Accounting of Remaining Blind Spots

Even with `workday_maintenance` resolved to `0` and `577` live postings collected across `91` Fortune 1000 companies, **78.4% of the Fortune 1000 (`784` companies)** still do not expose open JSON job feeds:

1. **`172` companies (`17.2%`) run legacy HTML ATS platforms without public JSON search APIs** (`92` SAP SuccessFactors, `55` Phenom, `13` iCIMS, `12` Oracle Taleo). Cataloging their vendor gives a structural map of enterprise recruiting infrastructure, but their open headcount is not in the `577` postings total.
2. **`146` companies (`14.6%`) returned WAF or anti-bot blocks (`403`/`503`)** (Cloudflare, Akamai, Imperva). Per strict engineering and ethical boundaries, this collector never bypasses CAPTCHAs, WAF challenges, or anti-bot gates.
3. **`466` companies (`46.6%`) exposed no public ATS endpoint on standard corporate domains** — a mix of bespoke React/GraphQL career sites (e.g., Apple, Amazon, Google/Alphabet, Microsoft, IBM, JPMorgan Chase), acquired/merged subsidiaries whose historical Fortune 1000 domains redirect, and holding companies with minimal direct corporate hiring.
4. **Full-JD fetch cap (`--max-jds 12` per company):** To stay polite to enterprise servers, the collector fetches up to `12` full job descriptions per company per pass (`420 / 577` = `72.8%` full-JD coverage). High-volume employers like Booz Allen (`57` postings, `12` full JDs) and Nvidia (`55` postings, `12` full JDs) are therefore sampled cleanly rather than hammered with hundreds of sequential detail requests.

Because of these boundaries, **`577` postings is a verified lower-bound floor across `91` live public Fortune 1000 boards**, not the total open AI headcount across all 1,000 companies. Every figure in Sections 4–8 reflects the observed, auditable corpus stored in `data/fortune1000_jobs.sqlite`.

---

## 10. Build-Systems Perspective: What Portfolio Proof Converts Fortune 1000 Hiring Managers

If you are targeting AI roles at **Adobe, Booz Allen, Capital One, State Street, McKesson, MasterCard, Nvidia, Varian, Pall, 3M, General Mills, or Salesforce**, generic chat wrappers will not differentiate you. The `420` live job descriptions point directly to **five concrete engineering proof systems**:

1. **Grounded RAG with Provenance & Citation Verification** (`JF03`, `138` RAG mentions, `FDA`/`HIPAA`/`SR 11-7`): Systems that refuse unsupported claims, attach sentence-level source receipts, and export auditable JSON evidence (`vericite-rag`, `clinical-audit-workbench`).
2. **Autonomous AI Security Firewall & Policy Replay Engine** (`JF09`, `36` GDPR + `23` FedRAMP + `8` NIST AI RMF mentions; Salesforce Autonomous AI Security, Northern Trust AI Security Platform, State Street AI Audit): Prompt-injection/PII redaction gateways, deterministic policy replay diffs before rollout, and zero-leak BYOK key handling (`trustplane-firewall`, `ai-platform-mesh`).
3. **LLM Inference Benchmarking & Multi-Cloud Hosting Plane** (`JF05` at **\$228,675 median**; Capital One `FM Hosting, LLM Inference`, Pall `AI Platform Architect`, `16` vLLM/SGLang/TensorRT mentions): Latency/throughput/TTFT harnesses, per-tenant FinOps budget guardrails, and failover routing across Bedrock, Azure OpenAI, and Vertex AI (`inferlens-bench`, `ai-platform-mesh`).
4. **Evaluation, Synthetic Data & Agentic Release Gates** (`JF04` `70` postings + `JF02`; Equinix `Trust & Evaluation`, Nvidia `User Simulation & Synthetic Data`, 3M `Agentic AI Architect`, HP `Distributed Agentic AI Systems`): Deterministic eval suites and CI release gates that block regressions before an agent touches production ERP/CRM actions (`dataforge-align`).
5. **Brownfield Enterprise Connectors & Governance Control Plane** (`45` Kafka/Spark/Airflow, `28` SharePoint/M365, `14` Salesforce, `12` SAP, `12` Epic/FHIR mentions): RBAC-aware tool execution over legacy systems of record with immutable audit logs.
