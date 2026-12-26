"""Deterministic extraction of job families, seniority, stacks, legacy ERPs, compliance, and salaries."""
from __future__ import annotations

import html
import re
from typing import Any

AI_TITLE_RE = re.compile(
    r"\b("
    r"artificial intelligence|gen\s?ai|generative ai|llm|large language model|"
    r"machine learning|ml\s+engineer|ml\s+scientist|ml\s+platform|mlops|ai\s+engineer|"
    r"ai\s+architect|ai\s+scientist|ai\s+research|ai\s+product|ai\s+governance|"
    r"ai\s+safety|ai\s+security|ai\s+platform|ai\s+infrastructure|ai\s+solutions|"
    r"deep learning|computer vision|nlp|natural language|speech\s+scientist|"
    r"data\s+scientist|applied\s+scientist|research\s+scientist|agentic|"
    r"robotics|autonomy|autonomous|perception\s+engineer|cuda|triton|"
    r"gpu\s+kernel|compiler\s+engineer|inference\s+engineer|rag\s+engineer|"
    r"model\s+risk|prompt\s+engineer|forward\s+deployed"
    r")\b",
    re.IGNORECASE,
)

JOB_FAMILY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("JF09 · Security, Safety & Model Risk", re.compile(r"\b(ai\s+security|red\s?team|model\s+risk|mrm|ai\s+safety|trust\s*&?\s*safety|guardrail|adversarial)\b", re.I)),
    ("JF10 · Clinical, Bio & Regulated AI", re.compile(r"\b(clinical\s+ai|biostat|bioinformatics|computational\s+biolog|genomics|drug\s+discovery|radiology|fhir|hipaa|21\s*cfr)\b", re.I)),
    ("JF08 · Robotics & Physical AI", re.compile(r"\b(robotics|autonomous\s+vehicle|autonomy|slam|manipulation|sim-to-real|embodied|perception|lidar|adas|drone)\b", re.I)),
    ("JF07 · AI Hardware & Custom Silicon", re.compile(r"\b(asic|silicon|rtl|verilog|fpga|chiplet|photonics|soc\s+architect|hardware\s+architect|accelerator\s+architect)\b", re.I)),
    ("JF06 · GPU Kernels, Compilers & Training Infra", re.compile(r"\b(cuda|triton|mlir|llvm|kernel\s+engineer|gpu\s+performance|distributed\s+training|nccl|cutlass|compiler)\b", re.I)),
    ("JF05 · Inference, Serving & AI Platform", re.compile(r"\b(inference|serving|vllm|sglang|tensorrt|ai\s+platform|ml\s+platform|mlops|llmops|ai\s+infrastructure|model\s+deployment)\b", re.I)),
    ("JF04 · Agents & Autonomous Coding", re.compile(r"\b(agentic|multi-agent|ai\s+agent|coding\s+agent|copilot|mcp|tool\s+use|workflow\s+automation)\b", re.I)),
    ("JF02 · Post-Training, RL & Alignment", re.compile(r"\b(post-training|rlhf|dpo|grpo|fine-tun|alignment|reinforcement\s+learning|synthetic\s+data|evaluation|evals)\b", re.I)),
    ("JF01 · Frontier Research & Pre-Training", re.compile(r"\b(research\s+scientist|applied\s+scientist|foundation\s+model|pre-training|world\s+model|interpretability|multimodal\s+research)\b", re.I)),
    ("JF11 · Forward-Deployed & AI Solutions/GTM", re.compile(r"\b(forward\s+deployed|solutions\s+architect|field\s+cto|sales\s+engineer|customer\s+engineer|ai\s+consultant|implementation\s+engineer)\b", re.I)),
    ("JF12 · AI Product, Design & Governance Ops", re.compile(r"\b(product\s+manager|program\s+manager|ai\s+governance|ai\s+policy|responsible\s+ai|ai\s+ethics|ai\s+strategy|ai\s+director|vp.*ai)\b", re.I)),
    ("JF03 · Applied AI, RAG & Data Science", re.compile(r"\b(data\s+scientist|machine\s+learning|rag|retrieval|nlp|computer\s+vision|gen\s?ai|generative\s+ai|llm|ai\s+engineer|deep\s+learning)\b", re.I)),
]

SENIORITY_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("Exec / VP / Director", re.compile(r"\b(vp|vice\s+president|svp|evp|director|head\s+of|chief\s+ai|cto|distinguished|fellow)\b", re.I)),
    ("Staff / Principal / Lead", re.compile(r"\b(staff|principal|lead|architect|manager|sr\.?\s+manager)\b", re.I)),
    ("Senior", re.compile(r"\b(senior|sr\.?|iii|level\s*3|l5|l6)\b", re.I)),
    ("Intern / Entry", re.compile(r"\b(intern|co-op|new\s+grad|entry|junior|associate|i\b)\b", re.I)),
]

CLOUD_AI_PATTERNS: dict[str, re.Pattern[str]] = {
    "AWS / Bedrock": re.compile(r"\b(aws|amazon\s+web\s+services|bedrock|sagemaker)\b", re.I),
    "Azure / Azure OpenAI": re.compile(r"\b(azure|azure\s+openai|microsoft\s+foundry|copilot\s+studio)\b", re.I),
    "GCP / Vertex AI": re.compile(r"\b(gcp|google\s+cloud|vertex\s+ai|bigquery|gemini)\b", re.I),
    "Databricks": re.compile(r"\b(databricks|mlflow|delta\s+lake|unity\s+catalog)\b", re.I),
    "Snowflake": re.compile(r"\b(snowflake|cortex\s+ai)\b", re.I),
    "OpenAI / GPT": re.compile(r"\b(openai|gpt-4|gpt-5|chatgpt)\b", re.I),
    "Anthropic / Claude": re.compile(r"\b(anthropic|claude)\b", re.I),
    "PyTorch": re.compile(r"\b(pytorch)\b", re.I),
    "TensorFlow / JAX": re.compile(r"\b(tensorflow|keras|jax)\b", re.I),
    "vLLM / SGLang / TensorRT": re.compile(r"\b(vllm|sglang|tensorrt|triton\s+inference|onnx\s+runtime)\b", re.I),
    "CUDA / Triton Kernels": re.compile(r"\b(cuda|cutlass|triton|nccl|rocm)\b", re.I),
    "LangChain / LangGraph / MCP": re.compile(r"\b(langchain|langgraph|llamaindex|crewai|autogen|model\s+context\s+protocol|\bmcp\b)\b", re.I),
    "RAG / Vector Search": re.compile(r"\b(\brag\b|retrieval[- ]augmented|vector\s+database|pinecone|weaviate|qdrant|pgvector|faiss|elasticsearch|opensearch)\b", re.I),
    "Fine-Tuning / LoRA / RLHF": re.compile(r"\b(fine-tun|lora|qlora|rlhf|dpo|grpo|peft|post-training)\b", re.I),
    "Kubernetes / Docker": re.compile(r"\b(kubernetes|\bk8s\b|docker|helm|ray\b)\b", re.I),
    "Hugging Face": re.compile(r"\b(hugging\s?face|transformers)\b", re.I),
}

LEGACY_ENTERPRISE_PATTERNS: dict[str, re.Pattern[str]] = {
    "SAP / S4HANA": re.compile(r"\b(\bsap\b|s/4hana|s4hana|abap)\b", re.I),
    "Salesforce": re.compile(r"\b(salesforce|agentforce|apex)\b", re.I),
    "ServiceNow": re.compile(r"\b(servicenow)\b", re.I),
    "Oracle ERP / DB": re.compile(r"\b(oracle\s+erp|oracle\s+cloud|pl/sql|peoplesoft|netsuite)\b", re.I),
    "Workday": re.compile(r"\b(workday\s+hcm|workday\s+financials|workday\s+studio)\b", re.I),
    "Epic / HL7 / FHIR": re.compile(r"\b(\bepic\b|cerner|\bfhir\b|\bhl7\b|\behr\b|\bemr\b)\b", re.I),
    "Mainframe / COBOL": re.compile(r"\b(mainframe|cobol|cics|as/400|ibm\s+z)\b", re.I),
    "SharePoint / M365": re.compile(r"\b(sharepoint|microsoft\s+365|power\s+bi|dynamics\s+365)\b", re.I),
    "SCADA / PLC / OT": re.compile(r"\b(scada|\bplc\b|opc-ua|siemens\s+teamcenter|plm\b)\b", re.I),
    "Kafka / Spark / Airflow": re.compile(r"\b(kafka|pyspark|apache\s+spark|airflow|dbt\b)\b", re.I),
}

COMPLIANCE_PATTERNS: dict[str, re.Pattern[str]] = {
    "HIPAA / PHI": re.compile(r"\b(hipaa|\bphi\b|hitrust)\b", re.I),
    "SOC 2 / ISO 27001": re.compile(r"\b(soc\s?2|iso\s?27001|iso\s?42001)\b", re.I),
    "NIST AI RMF": re.compile(r"\b(nist|ai\s+rmf)\b", re.I),
    "EU AI Act": re.compile(r"\b(eu\s+ai\s+act)\b", re.I),
    "SR 11-7 / Model Risk": re.compile(r"\b(sr\s?11-7|model\s+risk\s+management|\bmrm\b|finra|sec\s+compliance)\b", re.I),
    "FDA / 21 CFR Part 11 / GxP": re.compile(r"\b(21\s*cfr|fda\b|gxp|gcp\s+clinical|samd)\b", re.I),
    "FedRAMP / Clearance / CMMC": re.compile(r"\b(fedramp|cmmc|secret\s+clearance|top\s+secret|itar|il5|il6)\b", re.I),
    "GDPR / CCPA / Privacy": re.compile(r"\b(gdpr|ccpa|pii\b|data\s+privacy)\b", re.I),
    "PCI-DSS / SOX": re.compile(r"\b(pci[- ]dss|\bsox\b|sarbanes)\b", re.I),
}

SALARY_RANGE_RE = re.compile(
    r"\$\s*([0-9]{2,3}(?:,[0-9]{3})+)\s*(?:[-–—to]+)\s*\$?\s*([0-9]{2,3}(?:,[0-9]{3})+)",
    re.IGNORECASE,
)


def strip_html(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def is_ai_posting(title: str, description: str = "") -> bool:
    if AI_TITLE_RE.search(title or ""):
        return True
    # Only match description if title is clearly technical/product/analytics AND description has strong AI signals
    tech_title = re.search(
        r"\b(engineer|scientist|architect|researcher|developer|analyst|product\s+manager|director|vp|lead|specialist)\b",
        title or "",
        re.I,
    )
    if tech_title and description:
        hits = len(
            re.findall(
                r"\b(large language model|\bllm\b|generative ai|gen\s?ai|pytorch|rag\b|fine-tun|machine learning|deep learning|vllm|bedrock|azure openai)\b",
                description,
                re.I,
            )
        )
        return hits >= 2
    return False


def classify_job_family(title: str, description: str = "") -> str:
    t = title or ""
    for family, pat in JOB_FAMILY_RULES:
        if pat.search(t):
            return family
    combined = f"{t} {description[:1500]}"
    for family, pat in JOB_FAMILY_RULES:
        if pat.search(combined):
            return family
    return "JF03 · Applied AI, RAG & Data Science"


def classify_seniority(title: str) -> str:
    t = title or ""
    for level, pat in SENIORITY_RULES:
        if pat.search(t):
            return level
    return "Mid / IC"


def classify_work_mode(location: str, description: str = "") -> str:
    loc = f"{location} {description[:600]}".lower()
    if "remote" in loc and "hybrid" not in loc:
        return "Remote"
    if "hybrid" in loc:
        return "Hybrid"
    if "on-site" in loc or "onsite" in loc or "in-office" in loc:
        return "Onsite"
    return "Unspecified"


def extract_salary_range(text: str) -> tuple[int | None, int | None]:
    if not text:
        return None, None
    best_lo: int | None = None
    best_hi: int | None = None
    for m in SALARY_RANGE_RE.finditer(text):
        lo = int(m.group(1).replace(",", ""))
        hi = int(m.group(2).replace(",", ""))
        if 45_000 <= lo <= hi <= 900_000:
            best_lo, best_hi = lo, hi
            break
    return best_lo, best_hi


def extract_tags(text: str, catalog: dict[str, re.Pattern[str]]) -> list[str]:
    if not text:
        return []
    return [name for name, pat in catalog.items() if pat.search(text)]


def analyze_posting(title: str, location: str, description: str) -> dict[str, Any]:
    clean_desc = strip_html(description)
    combined = f"{title}\n{clean_desc}"
    sal_lo, sal_hi = extract_salary_range(clean_desc)
    return {
        "job_family": classify_job_family(title, clean_desc),
        "seniority": classify_seniority(title),
        "work_mode": classify_work_mode(location, clean_desc),
        "salary_min": sal_lo,
        "salary_max": sal_hi,
        "cloud_ai_tags": extract_tags(combined, CLOUD_AI_PATTERNS),
        "legacy_tags": extract_tags(combined, LEGACY_ENTERPRISE_PATTERNS),
        "compliance_tags": extract_tags(combined, COMPLIANCE_PATTERNS),
    }
