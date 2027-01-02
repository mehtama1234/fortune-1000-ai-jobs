"""Build the zero-CDN Signal Desk interactive Target Briefs page (docs/target-briefs.html).

Reads live Fortune 1000 company receipts and open AI requisitions from
data/fortune1000_jobs.sqlite for the 20 flagship target enterprises and renders
a self-contained Ink-and-Paper HTML page with sector filters, live search,
open-role previews, one-click Copy Outreach buttons, links to Markdown briefs
and GitHub proof repos, and an explicit "What This Does Not Show" boundary.
"""
from __future__ import annotations

import argparse
import html
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = REPO_ROOT / "data" / "fortune1000_jobs.sqlite"
DEFAULT_STATE = REPO_ROOT / "STATE.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "target-briefs.html"

GITHUB_OWNER = "mehtama1234"
REPO_NAME = "fortune-1000-ai-jobs"

ATS_LABELS: dict[str, str] = {
    "workday": "Workday CXS",
    "oracle_orc": "Oracle Recruiting Cloud",
    "smartrecruiters": "SmartRecruiters",
    "greenhouse": "Greenhouse",
    "lever": "Lever",
    "ashby": "Ashby",
    "linkedin_scrapecreators": "LinkedIn + Public ATS",
}

FLAGSHIP_PDF_SLUGS: frozenset[str] = frozenset(
    {
        "nvidia",
        "booz-allen",
        "state-street",
        "adobe",
        "capital-one",
        "varian-medical",
        "hp",
        "mastercard",
        "micron",
        "mckesson",
        "intel",
        "merck",
        "general-mills",
        "hartford",
        "chubb",
        "visa",
        "coca-cola",
        "pall",
        "equinix",
        "honeywell",
    }
)

FLAGSHIP_TARGETS: list[dict[str, Any]] = [
    {
        "company_slug": "booz-allen-hamilton-holding",
        "brief_file": "booz-allen-brief.md",
        "drill_pack": "JF11 / JF09",
        "focus_tag": "Forward-Deployed, FedRAMP & Agents",
        "proof_repos": ["ai-platform-mesh", "trustplane-firewall"],
        "outreach": (
            "Hi [Name] — I noticed Booz Allen Hamilton is hiring across 66 live AI roles spanning "
            "Applied AI (JF03), Agentic Systems (JF04), Forward-Deployed AI Solutions (JF11), and "
            "AI Security (JF09) under FedRAMP/CMMC mandates. I built ai-platform-mesh (a single-container "
            "Embedded Mode pilot studio with zero-leak memory-only BYOK routing, 24/24 pre-release gates, "
            "41 ms p95 latency, and downloadable SHA-256 Proof Receipts) paired with trustplane-firewall "
            "(blocking 41/42 adversarial prompt-injection probes while explicitly logging its 1 known bypass case). "
            "Would be glad to send over the 90-second interactive tour or walk through how we structure "
            "auditable enterprise AI delivery: https://mehtama1234.github.io/ai-engineering-portfolio/docs/index.html."
        ),
    },
    {
        "company_slug": "nvidia",
        "brief_file": "nvidia-brief.md",
        "drill_pack": "JF06 / JF08",
        "focus_tag": "Kernels, Compilers, Physical AI & Inference",
        "proof_repos": ["triton-kernel-lab", "physai-safety-sim", "inferlens-bench", "dataforge-align"],
        "outreach": (
            "Hi [Name] — I saw Nvidia is actively scaling across AI Compiler/GPU Kernel (JF06), "
            "Autonomous Vehicles/Humanoid Robotics (JF08), Frontier Research (JF01), and AI Safety/Security (JF09) "
            "with 64 live requisitions. I built triton-kernel-lab (autotuned Triton GPU kernel roofline benchmarks), "
            "physai-safety-sim (deterministic physical-AI safety envelopes and kinematic guardrails), and "
            "inferlens-bench (roofline and failover sizing for LLM serving economics) alongside dataforge-align "
            "for controlled DPO alignment sweeps. Happy to share a 2-minute architecture walkthrough or the live "
            "16-slide keynote if relevant to your team: "
            "https://mehtama1234.github.io/ai-engineering-portfolio/docs/keynotes/00_state_of_production_ai_2026_keynote.html."
        ),
    },
    {
        "company_slug": "hp",
        "brief_file": "hp-brief.md",
        "drill_pack": "JF05 / JF11",
        "focus_tag": "Edge Agentic Runtimes, Memory Systems & Applied ML",
        "proof_repos": ["ai-platform-mesh", "inferlens-bench"],
        "outreach": (
            "Hi [Name] — I noticed HP is hiring across 30 live AI requisitions spanning Distributed Agentic "
            "AI Systems and Edge Runtimes (JF04), Applied ML (JF03), and AI Platform PMO (JF05), with 6 roles "
            "disclosing base ranges up to $230k. I built ai-platform-mesh (deterministic multi-agent control "
            "plane with 41 ms p95 routing latency, per-tenant budget caps, and 24/24 pre-release gates) and "
            "inferlens-bench (hardware roofline and memory-bandwidth sizing for local and cloud LLM serving). "
            "Happy to share a 2-minute technical walkthrough or our live Fortune 1000 AI hiring benchmark if "
            "useful for your edge-AI roadmap: https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "state-street-corp",
        "brief_file": "state-street-brief.md",
        "drill_pack": "JF09 / JF05",
        "focus_tag": "Model Risk, Serving & Financial AI",
        "proof_repos": ["trustplane-firewall", "vericite-rag"],
        "outreach": (
            "Hi [Name] — I saw State Street is hiring across Agentic Workflows (JF04), AI Platform/Serving (JF05), "
            "and AI Security/Model Risk (JF09) with 15 of 23 roles disclosing base compensation. I built "
            "trustplane-firewall (runtime prompt-injection shield with 64/64 passing tests and tamper-evident "
            "audit logs) and vericite-rag (citation-verified retrieval engineered to abstain and escalate to a "
            "human reviewer rather than hallucinate under SR 11-7 / Legal review). Happy to share a concise "
            "walkthrough of our deterministic pre-release gates and audit receipts if helpful: "
            "https://mehtama1234.github.io/ai-engineering-portfolio/docs/index.html."
        ),
    },
    {
        "company_slug": "adobe-systems",
        "brief_file": "adobe-brief.md",
        "drill_pack": "JF02 / JF09",
        "focus_tag": "Frontier GenAI, Safety & Governance",
        "proof_repos": ["dataforge-align", "ai-platform-mesh"],
        "outreach": (
            "Hi [Name] — I noticed Adobe is hiring across Applied AI (JF03), Frontier Research (JF01), "
            "AI Safety/Security (JF09), and AI Product/Governance (JF12) across 23 live requisitions (11 disclosing "
            "base pay). I recently published dataforge-align (showing empirically how preference-data curation "
            "prevents alignment collapse under stronger optimization) and ai-platform-mesh (hard per-tenant FinOps "
            "spend caps via HTTP 429 plus 24/24 regression gates), backed by a live 23,893-role market census. "
            "Happy to send over the 16-slide executive deck or interactive 90-topic taxonomy if useful for your "
            "roadmap: https://mehtama1234.github.io/ai-engineering-portfolio/docs/keynotes/taxonomy.html."
        ),
    },
    {
        "company_slug": "mastercard",
        "brief_file": "mastercard-brief.md",
        "drill_pack": "JF05 / JF09",
        "focus_tag": "AI Platform, Graph ML & Fraud Governance",
        "proof_repos": ["ai-platform-mesh", "trustplane-firewall", "vericite-rag"],
        "outreach": (
            "Hi [Name] — I saw MasterCard is expanding across Principal AI Platform Engineering (JF05) and "
            "Applied ML/Graph Data Science (JF03) with 20 live requisitions (6 roles disclosing base bands from "
            "$134k to $266k). I built ai-platform-mesh (multi-tenant inference control plane with hard "
            "HTTP 429 spend caps and SHA-256 Proof Receipts), trustplane-firewall (runtime prompt-injection defense), "
            "and vericite-rag (citation-grounded abstention for regulated financial workflows). Happy to share a "
            "2-minute walkthrough of the control-plane architecture or live Fortune 1000 benchmark if relevant: "
            "https://mehtama1234.github.io/fortune-1000-ai-jobs/."
        ),
    },
    {
        "company_slug": "micron-technology",
        "brief_file": "micron-brief.md",
        "drill_pack": "JF06 / JF09",
        "focus_tag": "Silicon Design, AI Security & Agentic Fab Ops",
        "proof_repos": ["silicon-roofline-rtl", "trustplane-firewall", "inferlens-bench"],
        "outreach": (
            "Hi [Name] — I noticed Micron Technology is hiring across 20 live AI roles spanning GenAI for "
            "Silicon Design (JF07), Principal AI Security (JF09), Agentic Solutions (JF04), and Smart "
            "Manufacturing AI (JF03). I built silicon-roofline-rtl (RTL-to-roofline memory-bandwidth and HBM "
            "bottleneck analyzer for AI accelerators) alongside trustplane-firewall (deterministic runtime "
            "security gates) and inferlens-bench (KV-cache and memory-bound serving economics). Happy to share "
            "a quick walkthrough of the HBM roofline model or our live semiconductor AI hiring brief if useful: "
            "https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "mckesson",
        "brief_file": "mckesson-brief.md",
        "drill_pack": "JF10 / JF05",
        "focus_tag": "Health Care AI Lab, Agentic Ops & ML Engineering",
        "proof_repos": ["clinical-audit-workbench", "ai-platform-mesh", "vericite-rag"],
        "outreach": (
            "Hi [Name] — I saw McKesson is hiring across 18 live AI roles spanning its AI Lab (JF05), "
            "Agentic AI Engineering (JF04), and Commercial Intelligence ML (JF03), with 8 roles disclosing "
            "base ranges up to $258k. I built clinical-audit-workbench (HIPAA Safe Harbor de-identification "
            "with tamper-evident audit exports) paired with ai-platform-mesh (pre-release evaluation gates and "
            "per-tenant spend caps) and vericite-rag (abstention-first clinical/supply-chain retrieval). Happy "
            "to send over a 2-minute architecture walkthrough or the live executive briefing if helpful for your "
            "team: https://mehtama1234.github.io/fortune-1000-ai-jobs/briefing.html."
        ),
    },
    {
        "company_slug": "capital-one-financial",
        "brief_file": "capital-one-brief.md",
        "drill_pack": "JF05",
        "focus_tag": "AI Platform, Agents & Applied ML",
        "proof_repos": ["ai-platform-mesh", "vericite-rag"],
        "outreach": (
            "Hi [Name] — I saw Capital One is expanding its AI Platform (JF05), Agentic Systems (JF04), "
            "and Applied ML (JF03) teams across 17 live requisitions (13 with disclosed base ranges). I built "
            "ai-platform-mesh (CI-verified control plane with 41 ms p95 latency, hard per-tenant budget "
            "enforcement, and 3-role human sign-off) alongside vericite-rag for high-precision citation "
            "verification in regulated financial workflows. Would love to share a 2-minute walkthrough or the "
            "live Fortune 1000 AI hiring benchmark if relevant: https://mehtama1234.github.io/fortune-1000-ai-jobs/."
        ),
    },
    {
        "company_slug": "varian-medical-systems",
        "brief_file": "varian-medical-brief.md",
        "drill_pack": "JF10 / JF08",
        "focus_tag": "Clinical/Regulated AI, Robotics & Post-Training",
        "proof_repos": ["clinical-audit-workbench", "physai-safety-sim", "dataforge-align"],
        "outreach": (
            "Hi [Name] — I noticed Varian Medical Systems is hiring across Clinical/Regulated AI (JF10), "
            "Robotics/Physical AI (JF08), and Post-Training/Alignment (JF02) with 14 live requisitions "
            "(11 disclosing base pay). I built clinical-audit-workbench (HIPAA Safe Harbor de-identification + "
            "21 CFR Part 11 tamper-evident audit exports), physai-safety-sim (deterministic physical-AI safety "
            "bounds), and dataforge-align specifically to bridge ML engineering and FDA/Clinical QA sign-off. "
            "Happy to share a brief walkthrough of the audit export pipeline or live keynote deck if useful: "
            "https://mehtama1234.github.io/ai-engineering-portfolio/docs/keynotes/00_state_of_production_ai_2026_keynote.html."
        ),
    },
    {
        "company_slug": "intel",
        "brief_file": "intel-brief.md",
        "drill_pack": "JF06 / JF08",
        "focus_tag": "Compilers, Physical AI/Robotics & Silicon Architecture",
        "proof_repos": ["triton-kernel-lab", "silicon-roofline-rtl", "physai-safety-sim"],
        "outreach": (
            "Hi [Name] — I saw Intel is hiring across Robotics & Physical AI (JF08), Compiler Engineering (JF06), "
            "Frontier ML Research (JF01), and AI Infrastructure (JF05) across 13 live requisitions. I built "
            "triton-kernel-lab (kernel-level roofline benchmarking and memory coalescing sweeps), "
            "silicon-roofline-rtl (accelerator RTL and memory-hierarchy bottleneck modeling), and "
            "physai-safety-sim (deterministic safety-envelope verification for robotic actuators). Happy to "
            "share a 2-minute technical walkthrough of the kernel/RTL roofline suite if relevant to your roadmap: "
            "https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "merck",
        "brief_file": "merck-brief.md",
        "drill_pack": "JF10 / JF11",
        "focus_tag": "Forward-Deployed Agentic Products & Pharma AI",
        "proof_repos": ["clinical-audit-workbench", "ai-platform-mesh", "vericite-rag"],
        "outreach": (
            "Hi [Name] — I noticed Merck is scaling its Forward-Deployed Engineer (JF11) and Agentic Products "
            "(JF04) teams across 12 live AI requisitions in regulated pharmaceutical workflows. I built "
            "clinical-audit-workbench (HIPAA Safe Harbor de-identification and 21 CFR Part 11 tamper-evident "
            "audit logs), ai-platform-mesh (24/24 deterministic pre-release gates with SHA-256 Proof Receipts), "
            "and vericite-rag (citation-checked retrieval that abstains rather than fabricates claims). Happy "
            "to send over a 2-minute walkthrough of the audit-receipt pipeline or live F1000 benchmark if helpful: "
            "https://mehtama1234.github.io/fortune-1000-ai-jobs/briefing.html."
        ),
    },
    {
        "company_slug": "general-mills",
        "brief_file": "general-mills-brief.md",
        "drill_pack": "JF05 / JF11",
        "focus_tag": "Agentic Commerce, Supply-Chain ML & Model Inference",
        "proof_repos": ["ai-platform-mesh", "inferlens-bench", "vericite-rag"],
        "outreach": (
            "Hi [Name] — I noticed General Mills is hiring across 16 live AI roles spanning Agentic Commerce "
            "and Agentic AI (JF04), Model Inference/MLOps (JF05), and Supply Chain/Trade Optimization Data "
            "Science (JF03, JF01), with 3 roles disclosing base ranges up to $215k. I built ai-platform-mesh "
            "(deterministic multi-agent control plane with 41 ms p95 routing latency, per-tenant budget caps, "
            "and 24/24 pre-release gates), inferlens-bench (serving-cost and latency sizing for production "
            "inference), and vericite-rag (citation-checked retrieval for commercial and supply-chain knowledge "
            "bases). Happy to share a 2-minute architecture walkthrough or our live Fortune 1000 AI hiring brief "
            "if useful for your team: https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "hartford-financial-services-group",
        "brief_file": "hartford-brief.md",
        "drill_pack": "JF09 / JF05",
        "focus_tag": "Model Risk Governance, Agentic Insurance & Applied AI",
        "proof_repos": ["trustplane-firewall", "vericite-rag", "ai-platform-mesh"],
        "outreach": (
            "Hi [Name] — I saw The Hartford is hiring across 13 live AI requisitions spanning Model Risk & AI "
            "Governance (JF09), Agentic Engineering (JF04), Applied AI Science (JF03, JF02), and AI Platform "
            "(JF05), with 6 roles disclosing base ranges up to $166k. I built trustplane-firewall (runtime "
            "prompt-injection shield with 64/64 passing tests and tamper-evident audit logs), vericite-rag "
            "(abstention-first citation verification designed for insurance underwriting and SR 11-7 model risk "
            "review), and ai-platform-mesh (24/24 deterministic pre-release gates with SHA-256 Proof Receipts). "
            "Happy to share a concise 2-minute walkthrough of the governance and audit-receipt pipeline if "
            "helpful: https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "chubb",
        "brief_file": "chubb-brief.md",
        "drill_pack": "JF09 / JF11",
        "focus_tag": "Underwriting & Claims AI, Agentic Systems & AI Product",
        "proof_repos": ["vericite-rag", "trustplane-firewall", "ai-platform-mesh"],
        "outreach": (
            "Hi [Name] — I noticed Chubb is expanding across 13 live AI requisitions covering Underwriting and "
            "Claims Transformation AI (JF03), Agentic Systems (JF04), and AI Product Management (JF12). I built "
            "vericite-rag (citation-grounded retrieval engineered to abstain and escalate to human reviewers "
            "rather than fabricate policy or claims details), trustplane-firewall (deterministic runtime "
            "prompt-injection defense with audit logs), and ai-platform-mesh (multi-tenant routing with hard "
            "HTTP 429 spend caps and 24/24 pre-release gates). Would be glad to share a 2-minute walkthrough of "
            "the abstention and audit architecture or our live Fortune 1000 benchmark if relevant: "
            "https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "visa",
        "brief_file": "visa-brief.md",
        "drill_pack": "JF11 / JF09",
        "focus_tag": "Forward-Deployed AI, Fraud ML & Research",
        "proof_repos": ["ai-platform-mesh", "trustplane-firewall", "inferlens-bench"],
        "outreach": (
            "Hi [Name] — I saw Visa is scaling across 13 live AI roles led by Director and Senior Director of "
            "Forward Deployed Engineering (JF11), Director of AI Engineering and Featurespace Data Science "
            "(JF03), and Staff Research Science (JF01). I built ai-platform-mesh (single-container pilot control "
            "plane with 41 ms p95 routing latency, per-tenant budget enforcement, and downloadable SHA-256 Proof "
            "Receipts), trustplane-firewall (runtime prompt-injection defense for regulated payments workflows), "
            "and inferlens-bench (low-latency serving and failover sizing). Happy to send over a 2-minute "
            "architecture walkthrough or our live Fortune 1000 AI hiring benchmark if useful for your "
            "forward-deployed roadmap: https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "coca-cola",
        "brief_file": "coca-cola-brief.md",
        "drill_pack": "JF05 / JF11",
        "focus_tag": "Supply-Chain Data Science, AI Solutions & Applied ML",
        "proof_repos": ["ai-platform-mesh", "vericite-rag"],
        "outreach": (
            "Hi [Name] — I noticed Coca-Cola is hiring across 12 live AI requisitions spanning Supply Chain Lead "
            "Data Science, AI/ML Solutions Engineering, and Application ML Engineering leadership (JF03). I built "
            "ai-platform-mesh (multi-tenant AI control plane with hard per-tenant HTTP 429 FinOps spend caps, "
            "41 ms p95 routing latency, and 24/24 deterministic pre-release gates) alongside vericite-rag "
            "(citation-verified retrieval for global commercial and supply-chain knowledge bases). Happy to "
            "share a 2-minute walkthrough of the control-plane architecture or our live Fortune 1000 AI hiring "
            "benchmark if helpful: https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "pall",
        "brief_file": "pall-brief.md",
        "drill_pack": "JF10 / JF05",
        "focus_tag": "AI Platform, Computational Bio/Protein Design & AI Security",
        "proof_repos": ["clinical-audit-workbench", "ai-platform-mesh", "trustplane-firewall"],
        "outreach": (
            "Hi [Name] — I saw Pall is hiring across 12 live AI roles spanning AI Platform Architecture (JF05), "
            "Computational Protein Design Bioinformatics (JF10), AI Security (JF09), and Forward-Deployed "
            "Engineering (JF11), with 8 roles disclosing base ranges up to $260k. I built "
            "clinical-audit-workbench (HIPAA Safe Harbor de-identification and 21 CFR Part 11 tamper-evident "
            "audit exports for regulated life-sciences workflows), ai-platform-mesh (24/24 deterministic "
            "pre-release gates and SHA-256 Proof Receipts), and trustplane-firewall (runtime prompt-injection "
            "defense). Happy to share a 2-minute walkthrough of the audit-receipt and platform architecture if "
            "relevant to your team: https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "equinix",
        "brief_file": "equinix-brief.md",
        "drill_pack": "JF05 / JF09",
        "focus_tag": "AI Infrastructure, Trust & Eval, and AI Security",
        "proof_repos": ["inferlens-bench", "trustplane-firewall", "ai-platform-mesh", "dataforge-align"],
        "outreach": (
            "Hi [Name] — I noticed Equinix is expanding across 12 live AI roles spanning AI Infrastructure and "
            "Production Reliability (JF05), Principal AI Security (JF09), Trust & Evaluation (JF02), and Applied "
            "ML leadership (JF03). I built inferlens-bench (hardware roofline, KV-cache, and multi-region "
            "failover sizing for LLM serving economics), trustplane-firewall (runtime prompt-injection shield "
            "blocking 41/42 adversarial probes with full audit logging), and ai-platform-mesh (41 ms p95 routing "
            "with hard per-tenant budget caps) alongside dataforge-align for evaluation and alignment sweeps. "
            "Happy to share a 2-minute technical walkthrough of the serving-roofline and trust stack if useful: "
            "https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
    {
        "company_slug": "honeywell-international",
        "brief_file": "honeywell-brief.md",
        "drill_pack": "JF05 / JF08",
        "focus_tag": "Industrial Agentic AI Platform, Embedded ML & Ops",
        "proof_repos": ["ai-platform-mesh", "physai-safety-sim", "inferlens-bench"],
        "outreach": (
            "Hi [Name] — I saw Honeywell International is hiring across 11 live AI requisitions spanning Senior "
            "AI Platform Engineering for Agentic AI (JF05), AI Product Operations (JF04), and Lead/Senior AI "
            "Software Engineering (JF03). I built ai-platform-mesh (deterministic multi-agent control plane with "
            "24/24 pre-release gates, per-tenant spend caps, and SHA-256 Proof Receipts), physai-safety-sim "
            "(deterministic safety-envelope verification for industrial and physical-AI control loops), and "
            "inferlens-bench (latency and hardware roofline sizing for edge-to-cloud inference). Happy to share "
            "a 2-minute architecture walkthrough or our live Fortune 1000 AI hiring brief if relevant to your "
            "roadmap: https://mehtama1234.github.io/fortune-1000-ai-jobs/target-briefs.html."
        ),
    },
]


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _fmt_salary(sal_min: Any, sal_max: Any) -> str:
    if sal_min and sal_max:
        return f"${int(sal_min):,}–${int(sal_max):,}"
    if sal_min:
        return f"${int(sal_min):,}+"
    if sal_max:
        return f"Up to ${int(sal_max):,}"
    return "Not disclosed"


def load_target_data(db_path: Path, state_path: Path) -> dict[str, Any]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        total_f1000_postings = int(
            conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
        )
        total_hiring_cos = int(
            conn.execute("SELECT COUNT(DISTINCT company_slug) FROM job_postings").fetchone()[0]
        )

        accounts: list[dict[str, Any]] = []
        for cfg in FLAGSHIP_TARGETS:
            slug = cfg["company_slug"]
            rec = conn.execute(
                """
                SELECT company_slug, rank, company_name, sector, industry, domain,
                       ats_provider, status, ai_jobs_found, jds_fetched
                FROM company_receipts
                WHERE company_slug = ?
                """,
                (slug,),
            ).fetchone()
            if rec is None:
                raise KeyError(f"Company slug not found in company_receipts: {slug}")

            rows = conn.execute(
                """
                SELECT title, location, work_mode, url, job_family, seniority,
                       salary_min, salary_max
                FROM job_postings
                WHERE company_slug = ?
                ORDER BY
                    CASE WHEN salary_min IS NOT NULL OR salary_max IS NOT NULL THEN 0 ELSE 1 END,
                    title ASC
                """,
                (slug,),
            ).fetchall()

            roles = [dict(r) for r in rows]
            sal_roles = sum(1 for r in roles if r["salary_min"] or r["salary_max"])
            fam_counts: dict[str, int] = {}
            for r in roles:
                code = (r["job_family"] or "JF03").split(" ")[0]
                fam_counts[code] = fam_counts.get(code, 0) + 1
            top_fams = sorted(fam_counts.items(), key=lambda x: (-x[1], x[0]))

            brief_slug = str(cfg["brief_file"]).removesuffix("-brief.md")
            pdf_href = (
                f"briefs/{brief_slug}_brief_2027.pdf"
                if brief_slug in FLAGSHIP_PDF_SLUGS
                else ""
            )

            accounts.append(
                {
                    "company_slug": slug,
                    "rank": int(rec["rank"]),
                    "company_name": str(rec["company_name"]),
                    "sector": str(rec["sector"]),
                    "industry": str(rec["industry"]),
                    "domain": str(rec["domain"] or ""),
                    "ats_provider": ATS_LABELS.get(
                        str(rec["ats_provider"]), str(rec["ats_provider"])
                    ),
                    "live_roles": len(roles),
                    "salary_roles": sal_roles,
                    "top_families": top_fams,
                    "roles": roles,
                    "brief_file": cfg["brief_file"],
                    "pdf_href": pdf_href,
                    "drill_pack": cfg["drill_pack"],
                    "focus_tag": cfg["focus_tag"],
                    "proof_repos": list(cfg["proof_repos"]),
                    "outreach": cfg["outreach"],
                }
            )
    finally:
        conn.close()

    snapshot_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if state.get("updated_at_utc"):
                snapshot_date = str(state["updated_at_utc"])[:10]
        except Exception:
            pass

    accounts.sort(key=lambda a: (-a["live_roles"], a["rank"]))
    total_target_roles = sum(a["live_roles"] for a in accounts)
    total_target_salary = sum(a["salary_roles"] for a in accounts)
    unique_repos = sorted({repo for a in accounts for repo in a["proof_repos"]})
    sectors = sorted({a["sector"] for a in accounts})

    return {
        "snapshot_date": snapshot_date,
        "total_f1000_postings": total_f1000_postings,
        "total_hiring_cos": total_hiring_cos,
        "total_target_roles": total_target_roles,
        "target_share_pct": (total_target_roles / max(total_f1000_postings, 1)) * 100.0,
        "total_target_salary": total_target_salary,
        "unique_proof_repos": unique_repos,
        "sectors": sectors,
        "accounts": accounts,
    }


def _render_role_row(role: dict[str, Any]) -> str:
    fam_code = (role.get("job_family") or "JF03").split(" ")[0]
    sal_text = _fmt_salary(role.get("salary_min"), role.get("salary_max"))
    sal_cls = "sal-disclosed" if sal_text != "Not disclosed" else "sal-muted"
    url = role.get("url") or ""
    title_html = (
        f'<a href="{_esc(url)}" target="_blank" rel="noopener noreferrer">{_esc(role["title"])}</a>'
        if url
        else _esc(role["title"])
    )
    return (
        "<tr>"
        f'<td class="role-title">{title_html}</td>'
        f'<td><span class="chip chip-fam">{_esc(fam_code)}</span></td>'
        f'<td class="role-sen">{_esc(role.get("seniority") or "—")}</td>'
        f'<td class="num {sal_cls}">{_esc(sal_text)}</td>'
        "</tr>"
    )


def _render_account_card(idx: int, acc: dict[str, Any]) -> str:
    brief_url = (
        f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}/blob/main/"
        f"reports/target-briefs/{acc['brief_file']}"
    )
    fam_badges = "".join(
        f'<span class="chip chip-fam">{_esc(code)} · {cnt}</span>'
        for code, cnt in acc["top_families"][:5]
    )
    repo_links = "".join(
        f'<a class="repo-pill" href="https://github.com/{GITHUB_OWNER}/{_esc(repo)}" '
        f'target="_blank" rel="noopener noreferrer">{_esc(repo)} ↗</a>'
        for repo in acc["proof_repos"]
    )

    preview_roles = acc["roles"][:5]
    remaining_roles = acc["roles"][5:]
    preview_rows = "".join(_render_role_row(r) for r in preview_roles)

    more_html = ""
    if remaining_roles:
        rem_rows = "".join(_render_role_row(r) for r in remaining_roles)
        more_html = (
            f'<details class="more-roles">'
            f"<summary>Show all {acc['live_roles']} live open requisitions "
            f"(+{len(remaining_roles)} more)</summary>"
            '<div class="table-wrap"><table class="role-table"><tbody>'
            f"{rem_rows}"
            "</tbody></table></div>"
            "</details>"
        )

    role_titles_blob = " ".join(r["title"] for r in acc["roles"])
    search_blob = " ".join(
        [
            acc["company_name"],
            acc["sector"],
            acc["industry"],
            acc["focus_tag"],
            acc["drill_pack"],
            " ".join(acc["proof_repos"]),
            " ".join(code for code, _ in acc["top_families"]),
            role_titles_blob,
        ]
    ).lower()

    pdf_btn_html = ""
    if acc.get("pdf_href"):
        pdf_btn_html = (
            f'\n        <a class="btn" href="{_esc(acc["pdf_href"])}" download>'
            "Download Brief PDF</a>"
        )

    outreach_id = f"outreach-{acc['company_slug']}"
    return f"""
<article class="account-card" data-sector="{_esc(acc['sector'])}" data-search="{_esc(search_blob)}">
  <header class="card-head">
    <div class="card-title-group">
      <div class="card-eyebrow">
        <span class="rank-tag">F1000 #{acc['rank']}</span>
        <span class="sep">·</span>
        <span>{_esc(acc['sector'])}</span>
        <span class="sep">·</span>
        <span>{_esc(acc['industry'])}</span>
      </div>
      <h2>{idx}. {_esc(acc['company_name'])}</h2>
      <p class="focus-line">{_esc(acc['focus_tag'])} · Source: {_esc(acc['ats_provider'])}</p>
    </div>
    <div class="card-metrics">
      <div class="mini-stat">
        <span class="mini-val">{acc['live_roles']}</span>
        <span class="mini-lbl">Live AI Roles</span>
      </div>
      <div class="mini-stat">
        <span class="mini-val">{acc['salary_roles']}</span>
        <span class="mini-lbl">Salary Bands</span>
      </div>
    </div>
  </header>

  <div class="meta-strip">
    <div class="meta-group">
      <span class="meta-label">Primary Tracks</span>
      <div class="chip-row">{fam_badges}</div>
    </div>
    <div class="meta-group">
      <span class="meta-label">Matched GitHub Proof Repos</span>
      <div class="chip-row">{repo_links}</div>
    </div>
  </div>

  <section class="roles-section">
    <div class="section-bar">
      <h3>Live Open-Role Preview (Top {len(preview_roles)} of {acc['live_roles']})</h3>
      <span class="drill-note">5-Round Drill Pack: <code>{_esc(acc['drill_pack'])}</code></span>
    </div>
    <div class="table-wrap">
      <table class="role-table">
        <thead>
          <tr>
            <th>Requisition Title</th>
            <th>Track</th>
            <th>Seniority</th>
            <th class="num">Disclosed Base</th>
          </tr>
        </thead>
        <tbody>
          {preview_rows}
        </tbody>
      </table>
    </div>
    {more_html}
  </section>

  <section class="outreach-box">
    <div class="section-bar">
      <h3>3-Sentence Hiring-Manager Outreach Packet</h3>
      <div class="action-row">
        <button type="button" class="btn btn-rust copy-btn" data-target="{_esc(outreach_id)}">
          Copy Outreach
        </button>{pdf_btn_html}
        <a class="btn" href="{_esc(brief_url)}" target="_blank" rel="noopener noreferrer">
          1-Page Brief (.md) ↗
        </a>
      </div>
    </div>
    <blockquote id="{_esc(outreach_id)}" class="outreach-text">{_esc(acc['outreach'])}</blockquote>
  </section>
</article>
""".strip()


def render_html(data: dict[str, Any]) -> str:
    sector_buttons = "".join(
        f'<button type="button" class="filter-pill" data-sector="{_esc(sec)}">{_esc(sec)}</button>'
        for sec in data["sectors"]
    )
    cards_html = "\n\n".join(
        _render_account_card(i + 1, acc) for i, acc in enumerate(data["accounts"])
    )
    outreach_md_url = (
        f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}/blob/main/"
        "reports/target-briefs/OUTREACH_PACKETS.md"
    )
    repo_url = f"https://github.com/{GITHUB_OWNER}/{REPO_NAME}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{len(data['accounts'])} Flagship Target-Company Briefs &amp; Outreach Desk — Signal Desk</title>
<meta name="description" content="Zero-CDN Signal Desk interactive directory of {len(data['accounts'])} flagship Fortune 1000 AI hiring enterprises with live open requisitions, matched proof repos, and copyable 3-sentence outreach packets." />
<style>
  :root {{
    --paper: #f3ede2;
    --paper-card: #faf6ee;
    --paper-inset: #ebe2d3;
    --ink: #1f1b18;
    --ink-muted: #5a5148;
    --ink-faint: #7b7065;
    --rust: #9a4a22;
    --rust-dark: #783717;
    --rust-soft: rgba(154, 74, 34, 0.11);
    --rule: #d5c9b6;
    --rule-strong: #b9aa93;
    --shadow: 0 1px 2px rgba(31, 27, 24, 0.06), 0 6px 18px rgba(31, 27, 24, 0.04);
    --font-serif: Georgia, "Iowan Old Style", "Palatino Linotype", "Times New Roman", serif;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  }}

  * {{ box-sizing: border-box; }}

  html, body {{
    margin: 0;
    padding: 0;
    background: var(--paper);
    color: var(--ink);
    font-family: var(--font-sans);
    line-height: 1.52;
    -webkit-font-smoothing: antialiased;
  }}

  a {{
    color: var(--rust);
    text-decoration: none;
  }}
  a:hover {{
    color: var(--rust-dark);
    text-decoration: underline;
  }}

  code {{
    font-family: var(--font-mono);
    font-size: 0.88em;
    background: var(--paper-inset);
    padding: 1px 5px;
    border-radius: 3px;
    color: var(--ink);
  }}

  .page {{
    max-width: 1120px;
    margin: 0 auto;
    padding: 24px 20px 64px;
  }}

  .masthead {{
    border-top: 3px solid var(--ink);
    border-bottom: 1px solid var(--rule-strong);
    padding: 18px 0 20px;
    margin-bottom: 20px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-end;
    gap: 16px;
  }}

  .eyebrow {{
    font-family: var(--font-mono);
    font-size: 11px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--rust);
    font-weight: 700;
    margin-bottom: 6px;
  }}

  .masthead h1 {{
    font-family: var(--font-serif);
    font-size: clamp(1.6rem, 3vw, 2.25rem);
    font-weight: 700;
    line-height: 1.14;
    letter-spacing: -0.02em;
    margin: 0 0 8px;
    color: var(--ink);
  }}

  .subtitle {{
    margin: 0;
    color: var(--ink-muted);
    font-size: 0.94rem;
    max-width: 700px;
  }}

  .nav-links {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }}

  .btn {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-family: var(--font-mono);
    font-size: 12px;
    font-weight: 600;
    padding: 7px 12px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper-card);
    color: var(--ink);
    cursor: pointer;
    text-decoration: none;
    transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
  }}

  .btn:hover {{
    border-color: var(--rust);
    background: var(--paper-inset);
    color: var(--ink);
    text-decoration: none;
  }}

  .btn-rust {{
    background: var(--rust);
    border-color: var(--rust);
    color: #faf6ee;
  }}

  .btn-rust:hover {{
    background: var(--rust-dark);
    border-color: var(--rust-dark);
    color: #faf6ee;
  }}

  .btn-copied {{
    background: var(--ink);
    border-color: var(--ink);
    color: var(--paper);
  }}

  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 20px;
  }}

  @media (max-width: 900px) {{
    .kpi-grid {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }}
  }}
  @media (max-width: 560px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
  }}

  .kpi {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-top: 3px solid var(--ink);
    border-radius: 6px;
    padding: 12px 14px;
    box-shadow: var(--shadow);
  }}

  .kpi.kpi-rust {{
    border-top-color: var(--rust);
  }}

  .kpi-label {{
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    margin-bottom: 4px;
  }}

  .kpi-val {{
    font-family: var(--font-serif);
    font-size: 1.5rem;
    font-weight: 700;
    line-height: 1.1;
    color: var(--ink);
    margin-bottom: 3px;
    font-variant-numeric: tabular-nums;
  }}

  .kpi-sub {{
    font-size: 11px;
    color: var(--ink-faint);
  }}

  .toolbar {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-radius: 6px;
    padding: 14px 16px;
    margin-bottom: 18px;
    box-shadow: var(--shadow);
    display: flex;
    flex-direction: column;
    gap: 12px;
  }}

  .toolbar-top {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}

  .search-input {{
    flex: 1 1 240px;
    min-width: 0;
    max-width: 100%;
    font-family: var(--font-sans);
    font-size: 0.92rem;
    padding: 8px 12px;
    border-radius: 5px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink);
  }}

  .search-input:focus {{
    outline: 2px solid var(--rust);
    outline-offset: 1px;
  }}

  .result-count {{
    font-family: var(--font-mono);
    font-size: 12px;
    color: var(--ink-muted);
  }}

  .filter-bar {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}

  .filter-pill {{
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 600;
    padding: 5px 10px;
    border-radius: 4px;
    border: 1px solid var(--rule-strong);
    background: var(--paper);
    color: var(--ink-muted);
    cursor: pointer;
  }}

  .filter-pill:hover {{
    border-color: var(--rust);
    color: var(--ink);
  }}

  .filter-pill.active {{
    background: var(--ink);
    border-color: var(--ink);
    color: var(--paper);
  }}

  .accounts-grid {{
    display: flex;
    flex-direction: column;
    gap: 18px;
    min-width: 0;
  }}

  .account-card {{
    background: var(--paper-card);
    border: 1px solid var(--rule);
    border-left: 4px solid var(--rust);
    border-radius: 6px;
    padding: 18px 20px;
    box-shadow: var(--shadow);
    min-width: 0;
    max-width: 100%;
  }}

  .account-card.hidden {{
    display: none;
  }}

  .card-head {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: flex-start;
    gap: 12px;
    padding-bottom: 12px;
    border-bottom: 1px solid var(--rule);
  }}

  .card-eyebrow {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-muted);
    margin-bottom: 4px;
  }}

  .rank-tag {{
    color: var(--rust);
    font-weight: 700;
  }}

  .sep {{
    margin: 0 5px;
    color: var(--rule-strong);
  }}

  .card-head h2 {{
    font-family: var(--font-serif);
    font-size: 1.35rem;
    font-weight: 700;
    margin: 0 0 4px;
    color: var(--ink);
  }}

  .focus-line {{
    margin: 0;
    font-size: 0.88rem;
    color: var(--ink-muted);
  }}

  .card-metrics {{
    display: flex;
    gap: 10px;
  }}

  .mini-stat {{
    background: var(--paper);
    border: 1px solid var(--rule);
    border-radius: 5px;
    padding: 6px 12px;
    text-align: right;
    min-width: 96px;
  }}

  .mini-val {{
    display: block;
    font-family: var(--font-serif);
    font-size: 1.25rem;
    font-weight: 700;
    color: var(--ink);
    line-height: 1.1;
  }}

  .mini-lbl {{
    display: block;
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--ink-muted);
  }}

  .meta-strip {{
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
    padding: 12px 0;
    border-bottom: 1px solid var(--rule);
  }}

  @media (max-width: 720px) {{
    .meta-strip {{ grid-template-columns: 1fr; }}
  }}

  .meta-label {{
    display: block;
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-faint);
    margin-bottom: 6px;
  }}

  .chip-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }}

  .chip {{
    font-family: var(--font-mono);
    font-size: 11px;
    padding: 3px 8px;
    border-radius: 4px;
    border: 1px solid var(--rule);
    background: var(--paper);
    color: var(--ink);
  }}

  .chip-fam {{
    font-weight: 600;
  }}

  .repo-pill {{
    font-family: var(--font-mono);
    font-size: 11px;
    font-weight: 600;
    padding: 3px 8px;
    border-radius: 4px;
    border: 1px solid rgba(154, 74, 34, 0.35);
    background: var(--rust-soft);
    color: var(--rust-dark);
    text-decoration: none;
  }}

  .repo-pill:hover {{
    background: var(--rust);
    color: #faf6ee;
    text-decoration: none;
  }}

  .roles-section {{
    padding: 14px 0 12px;
    border-bottom: 1px solid var(--rule);
    min-width: 0;
    max-width: 100%;
  }}

  .section-bar {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 10px;
  }}

  .section-bar h3 {{
    font-family: var(--font-mono);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: var(--ink-muted);
    margin: 0;
  }}

  .drill-note {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-faint);
    overflow-wrap: anywhere;
  }}

  .table-wrap {{
    overflow-x: auto;
    max-width: 100%;
    -webkit-overflow-scrolling: touch;
  }}

  .role-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.86rem;
  }}

  .role-table th {{
    text-align: left;
    font-family: var(--font-mono);
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink-faint);
    border-bottom: 1px solid var(--rule-strong);
    padding: 6px 8px 6px 0;
  }}

  .role-table td {{
    padding: 6px 8px 6px 0;
    border-bottom: 1px solid var(--paper-inset);
    vertical-align: top;
  }}

  .role-table tr:last-child td {{
    border-bottom: none;
  }}

  .role-title a {{
    color: var(--ink);
    font-weight: 500;
  }}

  .role-title a:hover {{
    color: var(--rust);
  }}

  .role-sen {{
    color: var(--ink-muted);
    white-space: nowrap;
  }}

  .num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }}

  .sal-disclosed {{
    font-family: var(--font-mono);
    font-size: 11.5px;
    font-weight: 600;
    color: var(--rust-dark);
  }}

  .sal-muted {{
    font-size: 11.5px;
    color: var(--ink-faint);
  }}

  .more-roles {{
    margin-top: 8px;
  }}

  .more-roles summary {{
    font-family: var(--font-mono);
    font-size: 11.5px;
    color: var(--rust);
    cursor: pointer;
    padding: 4px 0;
    font-weight: 600;
  }}

  .outreach-box {{
    padding-top: 14px;
    min-width: 0;
    max-width: 100%;
  }}

  .action-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }}

  .outreach-text {{
    margin: 0;
    padding: 12px 14px;
    background: var(--paper);
    border: 1px solid var(--rule);
    border-left: 3px solid var(--ink);
    border-radius: 4px;
    font-family: var(--font-serif);
    font-size: 0.94rem;
    line-height: 1.56;
    color: var(--ink);
    overflow-wrap: anywhere;
    word-break: break-word;
    max-width: 100%;
  }}

  .empty-state {{
    display: none;
    background: var(--paper-card);
    border: 1px dashed var(--rule-strong);
    border-radius: 6px;
    padding: 28px 20px;
    text-align: center;
    color: var(--ink-muted);
    font-family: var(--font-mono);
    font-size: 13px;
  }}

  .boundary-footer {{
    margin-top: 32px;
    background: var(--paper-card);
    border: 1px solid var(--rule-strong);
    border-top: 3px solid var(--ink);
    border-radius: 6px;
    padding: 18px 20px;
    box-shadow: var(--shadow);
  }}

  .boundary-footer h2 {{
    font-family: var(--font-serif);
    font-size: 1.12rem;
    margin: 0 0 10px;
    color: var(--ink);
  }}

  .boundary-footer ul {{
    margin: 0 0 12px;
    padding-left: 20px;
    font-size: 0.88rem;
    color: var(--ink-muted);
  }}

  .boundary-footer li {{
    margin-bottom: 6px;
  }}

  .boundary-footer li strong {{
    color: var(--ink);
  }}

  .colophon {{
    font-family: var(--font-mono);
    font-size: 11px;
    color: var(--ink-faint);
    border-top: 1px solid var(--rule);
    padding-top: 10px;
    margin: 0;
  }}
</style>
</head>
<body>
<main class="page">
  <header class="masthead">
    <div>
      <div class="eyebrow">Signal Desk · Fortune 1000 AI Hiring Audit · {_esc(data['snapshot_date'])}</div>
      <h1>{len(data['accounts'])} Flagship Target-Company Briefs &amp; Outreach Desk</h1>
      <p class="subtitle">
        Live SQLite-backed requisitions, matched CI-verified proof repositories, and ready-to-send
        3-sentence hiring-manager outreach packets across {len(data['accounts'])} flagship Fortune 1000 AI hirers.
      </p>
    </div>
    <nav class="nav-links" aria-label="Desk navigation">
      <a class="btn" href="index.html">← Live Dashboard</a>
      <a class="btn" href="briefing.html">Executive Briefing</a>
      <a class="btn" href="{_esc(outreach_md_url)}" target="_blank" rel="noopener noreferrer">OUTREACH_PACKETS.md ↗</a>
    </nav>
  </header>

  <section class="kpi-grid" aria-label="Portfolio summary">
    <div class="kpi kpi-rust">
      <div class="kpi-label">Flagship Accounts</div>
      <div class="kpi-val">{len(data['accounts'])}</div>
      <div class="kpi-sub">Across {len(data['sectors'])} F1000 sectors</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Live AI Roles</div>
      <div class="kpi-val">{data['total_target_roles']:,}</div>
      <div class="kpi-sub">{data['target_share_pct']:.1f}% of {data['total_f1000_postings']:,} F1000 roles</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Disclosed Base Bands</div>
      <div class="kpi-val">{data['total_target_salary']:,}</div>
      <div class="kpi-sub">Base pay parsed from live JDs</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Matched Proof Repos</div>
      <div class="kpi-val">{len(data['unique_proof_repos'])}</div>
      <div class="kpi-sub">Public CI-verified repositories</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Audited F1000 Corpus</div>
      <div class="kpi-val">{data['total_hiring_cos']:,}</div>
      <div class="kpi-sub">Active hiring enterprises</div>
    </div>
  </section>

  <section class="toolbar" aria-label="Filter and search target accounts">
    <div class="toolbar-top">
      <input
        id="search-input"
        class="search-input"
        type="search"
        placeholder="Search company, sector, proof repo (e.g. triton-kernel-lab), track (JF06), or role title..."
        aria-label="Search flagship target accounts"
      />
      <span id="result-count" class="result-count">Showing {len(data['accounts'])} of {len(data['accounts'])} accounts</span>
    </div>
    <div class="filter-bar" role="group" aria-label="Filter by sector">
      <button type="button" class="filter-pill active" data-sector="ALL">All Sectors ({len(data['accounts'])})</button>
      {sector_buttons}
    </div>
  </section>

  <section id="accounts-grid" class="accounts-grid">
    {cards_html}
  </section>

  <div id="empty-state" class="empty-state">
    No flagship accounts match the active sector filter and search query.
  </div>

  <footer class="boundary-footer">
    <h2>What This Does Not Show</h2>
    <ul>
      <li><strong>Internal headcount &amp; backfills:</strong> Public ATS and LinkedIn listings reflect externally advertised requisitions captured on {_esc(data['snapshot_date'])}, not confidential internal transfers, executive search mandates, or closed requisitions.</li>
      <li><strong>Total compensation equity &amp; bonus:</strong> Disclosed salary ranges reflect base-salary bands stated in public job descriptions only; RSU grants, sign-on packages, and annual bonuses are excluded unless explicitly quoted.</li>
      <li><strong>Commercial endorsement:</strong> Inclusion of any enterprise on this page represents independent public job-market research and technical interview preparation, not an existing vendor relationship or endorsement.</li>
      <li><strong>Unindexed private portals:</strong> Companies behind WAF/anti-bot gates or non-public career portals are logged explicitly in the main audit ledger with zero bypass attempts.</li>
    </ul>
    <p class="colophon">
      Signal Desk · Zero-CDN Static Build · Generated deterministically from <code>data/fortune1000_jobs.sqlite</code> ·
      <a href="{_esc(repo_url)}" target="_blank" rel="noopener noreferrer">{_esc(GITHUB_OWNER)}/{_esc(REPO_NAME)} ↗</a>
    </p>
  </footer>
</main>

<script>
(function () {{
  var activeSector = "ALL";
  var searchInput = document.getElementById("search-input");
  var resultCount = document.getElementById("result-count");
  var emptyState = document.getElementById("empty-state");
  var cards = Array.prototype.slice.call(document.querySelectorAll(".account-card"));
  var pills = Array.prototype.slice.call(document.querySelectorAll(".filter-pill"));
  var total = cards.length;

  function applyFilters() {{
    var q = (searchInput.value || "").trim().toLowerCase();
    var visible = 0;
    cards.forEach(function (card) {{
      var sec = card.getAttribute("data-sector") || "";
      var hay = card.getAttribute("data-search") || "";
      var matchSector = activeSector === "ALL" || sec === activeSector;
      var matchQuery = !q || hay.indexOf(q) !== -1;
      if (matchSector && matchQuery) {{
        card.classList.remove("hidden");
        visible += 1;
      }} else {{
        card.classList.add("hidden");
      }}
    }});
    resultCount.textContent = "Showing " + visible + " of " + total + " accounts";
    emptyState.style.display = visible === 0 ? "block" : "none";
  }}

  pills.forEach(function (pill) {{
    pill.addEventListener("click", function () {{
      activeSector = pill.getAttribute("data-sector") || "ALL";
      pills.forEach(function (p) {{ p.classList.remove("active"); }});
      pill.classList.add("active");
      applyFilters();
    }});
  }});

  searchInput.addEventListener("input", applyFilters);

  function copyText(text, btn) {{
    function markCopied() {{
      var orig = btn.textContent;
      btn.textContent = "Copied ✓";
      btn.classList.add("btn-copied");
      window.setTimeout(function () {{
        btn.textContent = orig;
        btn.classList.remove("btn-copied");
      }}, 1800);
    }}
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(text).then(markCopied).catch(function () {{
        fallbackCopy(text, markCopied);
      }});
    }} else {{
      fallbackCopy(text, markCopied);
    }}
  }}

  function fallbackCopy(text, onDone) {{
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    try {{
      document.execCommand("copy");
      onDone();
    }} finally {{
      document.body.removeChild(ta);
    }}
  }}

  var copyBtns = Array.prototype.slice.call(document.querySelectorAll(".copy-btn"));
  copyBtns.forEach(function (btn) {{
    btn.addEventListener("click", function () {{
      var targetId = btn.getAttribute("data-target");
      var el = document.getElementById(targetId);
      if (el) {{
        copyText(el.textContent.trim(), btn);
      }}
    }});
  }});
}})();
</script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build docs/target-briefs.html from data/fortune1000_jobs.sqlite."
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)

    data = load_target_data(args.db, args.state)
    html_out = render_html(data)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html_out, encoding="utf-8", newline="\n")
    print(
        f"[OK] Wrote {args.out} ({len(data['accounts'])} accounts, "
        f"{data['total_target_roles']} live AI roles, {len(html_out):,} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
