"""Multi-ATS auto-discovery for Fortune 1000 companies (polite, zero anti-bot bypass)."""
from __future__ import annotations

import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# Polite concurrency gate for shared Workday CXS shards to avoid HTTP 429 rate-limiting.
WORKDAY_SEMAPHORE = threading.Semaphore(4)

# Known public Workday / SmartRecruiters / Greenhouse / Lever endpoints keyed by normalized domain.
# Every entry is still live-verified over HTTP during collection.
KNOWN_ATS_BY_DOMAIN: dict[str, tuple[str, str]] = {
    "walmart.com": ("workday", "https://walmart.wd5.myworkdayjobs.com/wday/cxs/walmart/WalmartExternal/jobs"),
    "target.com": ("workday", "https://target.wd5.myworkdayjobs.com/wday/cxs/target/targetcareers/jobs"),
    "pfizer.com": ("workday", "https://pfizer.wd1.myworkdayjobs.com/wday/cxs/pfizer/PfizerCareers/jobs"),
    "nvidia.com": ("workday", "https://nvidia.wd5.myworkdayjobs.com/wday/cxs/nvidia/NVIDIAExternalCareerSite/jobs"),
    "salesforce.com": ("workday", "https://salesforce.wd12.myworkdayjobs.com/wday/cxs/salesforce/External_Career_Site/jobs"),
    "capitalone.com": ("workday", "https://capitalone.wd12.myworkdayjobs.com/wday/cxs/capitalone/Capital_One/jobs"),
    "gm.com": ("workday", "https://generalmotors.wd5.myworkdayjobs.com/wday/cxs/generalmotors/Careers_GM/jobs"),
    "boeing.com": ("workday", "https://boeing.wd1.myworkdayjobs.com/wday/cxs/boeing/EXTERNAL_CAREERS/jobs"),
    "dell.com": ("workday", "https://dell.wd1.myworkdayjobs.com/wday/cxs/dell/External/jobs"),
    "delltechnologies.com": ("workday", "https://dell.wd1.myworkdayjobs.com/wday/cxs/dell/External/jobs"),
    "comcastcorporation.com": ("workday", "https://comcast.wd5.myworkdayjobs.com/wday/cxs/comcast/Comcast_Careers/jobs"),
    "comcast.com": ("workday", "https://comcast.wd5.myworkdayjobs.com/wday/cxs/comcast/Comcast_Careers/jobs"),
    "verizon.com": ("workday", "https://verizon.wd12.myworkdayjobs.com/wday/cxs/verizon/verizon-careers/jobs"),
    "att.com": ("workday", "https://att.wd1.myworkdayjobs.com/wday/cxs/att/ATTGeneral/jobs"),
    "thewaltdisneycompany.com": ("workday", "https://disney.wd5.myworkdayjobs.com/wday/cxs/disney/disneycareer/jobs"),
    "disney.com": ("workday", "https://disney.wd5.myworkdayjobs.com/wday/cxs/disney/disneycareer/jobs"),
    "humana.com": ("workday", "https://humana.wd5.myworkdayjobs.com/wday/cxs/humana/Humana_External_Career_Site/jobs"),
    "cigna.com": ("workday", "https://cigna.wd5.myworkdayjobs.com/wday/cxs/cigna/cignacareers/jobs"),
    "thecignagroup.com": ("workday", "https://cigna.wd5.myworkdayjobs.com/wday/cxs/cigna/cignacareers/jobs"),
    "cvshealth.com": ("workday", "https://cvshealth.wd1.myworkdayjobs.com/wday/cxs/cvshealth/CVS_Health_Careers/jobs"),
    "chevron.com": ("workday", "https://chevron.wd5.myworkdayjobs.com/wday/cxs/chevron/jobs/jobs"),
    "intel.com": ("workday", "https://intel.wd1.myworkdayjobs.com/wday/cxs/intel/External/jobs"),
    "adobe.com": ("workday", "https://adobe.wd5.myworkdayjobs.com/wday/cxs/adobe/external_experienced/jobs"),
    "paypal.com": ("workday", "https://paypal.wd1.myworkdayjobs.com/wday/cxs/paypal/jobs/jobs"),
    "mastercard.com": ("workday", "https://mastercard.wd1.myworkdayjobs.com/wday/cxs/mastercard/CorporateCareers/jobs"),
    "bankofamerica.com": ("workday", "https://ghr.wd1.myworkdayjobs.com/wday/cxs/ghr/Lateral-US/jobs"),
    "wellsfargo.com": ("workday", "https://wd1.myworkdaysite.com/wday/cxs/wf/WellsFargoJobs/jobs"),
    "citigroup.com": ("workday", "https://citi.wd5.myworkdayjobs.com/wday/cxs/citi/2/jobs"),
    "blackrock.com": ("workday", "https://blackrock.wd1.myworkdayjobs.com/wday/cxs/blackrock/BlackRock_Professional/jobs"),
    "prudential.com": ("workday", "https://prudential.wd5.myworkdayjobs.com/wday/cxs/prudential/global/jobs"),
    "allstate.com": ("workday", "https://allstate.wd5.myworkdayjobs.com/wday/cxs/allstate/allstate_careers/jobs"),
    "travelers.com": ("workday", "https://travelers.wd5.myworkdayjobs.com/wday/cxs/travelers/External/jobs"),
    "3m.com": ("workday", "https://3m.wd1.myworkdayjobs.com/wday/cxs/3m/Search/jobs"),
    "caterpillar.com": ("workday", "https://cat.wd5.myworkdayjobs.com/wday/cxs/cat/CaterpillarCareers/jobs"),
    "cat.com": ("workday", "https://cat.wd5.myworkdayjobs.com/wday/cxs/cat/CaterpillarCareers/jobs"),
    "nike.com": ("workday", "https://nike.wd1.myworkdayjobs.com/wday/cxs/nike/nke/jobs"),
    "hpe.com": ("workday", "https://hpe.wd5.myworkdayjobs.com/wday/cxs/hpe/Jobsathpe/jobs"),
    "hp.com": ("workday", "https://hp.wd5.myworkdayjobs.com/wday/cxs/hp/ExternalCareerSite/jobs"),
    "amgen.com": ("workday", "https://amgen.wd1.myworkdayjobs.com/wday/cxs/amgen/Careers/jobs"),
    "abbvie.com": ("workday", "https://abbvie.wd5.myworkdayjobs.com/wday/cxs/abbvie/External/jobs"),
    "merck.com": ("workday", "https://msd.wd5.myworkdayjobs.com/wday/cxs/msd/SearchJobs/jobs"),
    "lilly.com": ("workday", "https://lilly.wd5.myworkdayjobs.com/wday/cxs/lilly/Lilly_External/jobs"),
    "bms.com": ("workday", "https://bristolmyerssquibb.wd5.myworkdayjobs.com/wday/cxs/bristolmyerssquibb/BMS/jobs"),
    "ge.com": ("workday", "https://ge.wd5.myworkdayjobs.com/wday/cxs/ge/GE_ExternalSite/jobs"),
    "geaerospace.com": ("workday", "https://ge.wd5.myworkdayjobs.com/wday/cxs/ge/GE_ExternalSite/jobs"),
    "rtx.com": ("workday", "https://globalhr.wd5.myworkdayjobs.com/wday/cxs/globalhr/REC_RTX_Ext_Gateway_Us/jobs"),
    "raytheon.com": ("workday", "https://globalhr.wd5.myworkdayjobs.com/wday/cxs/globalhr/REC_RTX_Ext_Gateway_Us/jobs"),
    "utc.com": ("workday", "https://globalhr.wd5.myworkdayjobs.com/wday/cxs/globalhr/REC_RTX_Ext_Gateway_Us/jobs"),
    "northropgrumman.com": ("workday", "https://ngc.wd1.myworkdayjobs.com/wday/cxs/ngc/Northrop_Grumman_External_Site/jobs"),
    "gd.com": ("workday", "https://gdit.wd5.myworkdayjobs.com/wday/cxs/gdit/External_Career_Site/jobs"),
    "boozallen.com": ("workday", "https://bah.wd1.myworkdayjobs.com/wday/cxs/bah/BAH_Jobs/jobs"),
    "centene.com": ("workday", "https://centene.wd5.myworkdayjobs.com/wday/cxs/centene/Centene_External/jobs"),
    "molinahealthcare.com": ("workday", "https://molina.wd5.myworkdayjobs.com/wday/cxs/molina/External/jobs"),
    "cardinalhealth.com": ("workday", "https://cardinalhealth.wd1.myworkdayjobs.com/wday/cxs/cardinalhealth/EXT/jobs"),
    "cardinal.com": ("workday", "https://cardinalhealth.wd1.myworkdayjobs.com/wday/cxs/cardinalhealth/EXT/jobs"),
    "mckesson.com": ("workday", "https://mckesson.wd3.myworkdayjobs.com/wday/cxs/mckesson/External_Careers/jobs"),
    "amerisourcebergen.com": ("workday", "https://cencora.wd5.myworkdayjobs.com/wday/cxs/cencora/Cencora_Careers/jobs"),
    "cencora.com": ("workday", "https://cencora.wd5.myworkdayjobs.com/wday/cxs/cencora/Cencora_Careers/jobs"),
    "bestbuy.com": ("workday", "https://bestbuy.wd5.myworkdayjobs.com/wday/cxs/bestbuy/External/jobs"),
    "lowes.com": ("workday", "https://lowes.wd5.myworkdayjobs.com/wday/cxs/lowes/LWS_External_Site/jobs"),
    "thekrogerco.com": ("workday", "https://kroger.wd1.myworkdayjobs.com/wday/cxs/kroger/Kroger/jobs"),
    "kroger.com": ("workday", "https://kroger.wd1.myworkdayjobs.com/wday/cxs/kroger/Kroger/jobs"),
    "pepsico.com": ("workday", "https://pepsico.wd1.myworkdayjobs.com/wday/cxs/pepsico/PepsiCo_Careers/jobs"),
    "pg.com": ("workday", "https://pg.wd5.myworkdayjobs.com/wday/cxs/pg/1000/jobs"),
    "coca-colacompany.com": ("workday", "https://coke.wd1.myworkdayjobs.com/wday/cxs/coke/coca-cola-global-careers/jobs"),
    "visa.com": ("smartrecruiters", "https://api.smartrecruiters.com/v1/companies/Visa/postings"),
    "servicenow.com": ("smartrecruiters", "https://api.smartrecruiters.com/v1/companies/ServiceNow/postings"),
    "airbnb.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/airbnb/jobs?content=true"),
    "stripe.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/stripe/jobs?content=true"),
    "databricks.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/databricks/jobs?content=true"),
    "coinbase.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/coinbase/jobs?content=true"),
    "doordash.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/doordash/jobs?content=true"),
    "block.xyz": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/block/jobs?content=true"),
    "lyft.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/lyft/jobs?content=true"),
    "pinterest.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/pinterest/jobs?content=true"),
    "dropbox.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/dropbox/jobs?content=true"),
    "twilio.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/twilio/jobs?content=true"),
    "cloudflare.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/cloudflare/jobs?content=true"),
    "datadoghq.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/datadog/jobs?content=true"),
    "okta.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/okta/jobs?content=true"),
    "purestorage.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/purestorage/jobs?content=true"),
    "zscaler.com": ("greenhouse", "https://boards-api.greenhouse.io/v1/boards/zscaler/jobs?content=true"),
    "netflix.com": ("lever", "https://api.lever.co/v0/postings/netflix?mode=json"),
    "palantir.com": ("lever", "https://api.lever.co/v0/postings/palantir?mode=json"),
}
KNOWN_ATS_SEEDS = KNOWN_ATS_BY_DOMAIN

WORKDAY_URL_RE = re.compile(
    r"https?://([a-z0-9-]+)\.(wd\d+)\.myworkdayjobs\.com(?:/[a-z]{2}-[A-Z]{2})?/([A-Za-z0-9_-]+)",
    re.I,
)
WORKDAY_SITE_RE = re.compile(
    r"https?://(wd\d+)\.myworkdaysite\.com/recruiting/([A-Za-z0-9_-]+)/([A-Za-z0-9_-]+)",
    re.I,
)
GREENHOUSE_URL_RE = re.compile(
    r"https?://(?:job-)?boards(?:\.eu)?\.greenhouse\.io/([A-Za-z0-9_-]+)",
    re.I,
)
LEVER_URL_RE = re.compile(r"https?://jobs\.lever\.co/([A-Za-z0-9_-]+)", re.I)
ASHBY_URL_RE = re.compile(r"https?://jobs\.ashbyhq\.com/([A-Za-z0-9_-]+)", re.I)
SMARTRECRUITERS_URL_RE = re.compile(r"https?://jobs\.smartrecruiters\.com/([A-Za-z0-9_-]+)", re.I)
ORACLE_ORC_RE = re.compile(
    r"(https?://[a-z0-9.-]+\.fa\.[a-z0-9.-]+\.oraclecloud\.com)/hcmUI/CandidateExperience/[a-zA-Z-]+/sites/([A-Za-z0-9_]+)",
    re.I,
)
ANTIBOT_MARKERS = (
    "cf-browser-verification",
    "attention required! | cloudflare",
    "akamai ghost",
    "access denied",
    "captcha",
    "verify you are human",
)


def _ssl_ctx() -> ssl.SSLContext:
    return ssl.create_default_context()


def _http_get(url: str, timeout: float = 6.0) -> tuple[int, str, str]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
            final_url = resp.geturl()
            body = resp.read(200_000).decode("utf-8", errors="ignore")
            return int(resp.status), final_url, body
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(8192).decode("utf-8", errors="ignore")
        except Exception:
            pass
        return int(exc.code), url, body
    except Exception:
        return 0, url, ""


def _probe_workday_cxs(endpoint: str, timeout: float = 6.0) -> tuple[bool, int]:
    """Return (ok, http_status). Uses special code 503 if redirected to Workday maintenance page."""
    payload = json.dumps({"appliedFacets": {}, "limit": 1, "offset": 0, "searchText": ""}).encode("utf-8")
    for attempt in range(2):
        with WORKDAY_SEMAPHORE:
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={
                    "User-Agent": USER_AGENT,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
                    final_url = resp.geturl()
                    raw = resp.read(32_768).decode("utf-8", errors="ignore")
                    if "maintenance-page.html" in final_url or "workday is currently unavailable" in raw.lower():
                        return False, 503
                    data = json.loads(raw)
                    return isinstance(data, dict) and "jobPostings" in data, int(resp.status)
            except urllib.error.HTTPError as exc:
                code = int(exc.code)
                if code == 429 and attempt == 0:
                    time.sleep(1.5)
                    continue
                return False, code
            except Exception:
                return False, 0
    return False, 429


def _probe_json_get(
    url: str,
    key: str | None = None,
    *,
    require_nonempty: bool = False,
    timeout: float = 5.0,
) -> tuple[bool, int]:
    status, _, body = _http_get(url, timeout=timeout)
    if status != 200 or not body:
        return False, status
    try:
        data = json.loads(body)
        if key is None:
            if not isinstance(data, list):
                return False, status
            return (len(data) > 0 if require_nonempty else True), status
        if not (isinstance(data, dict) and key in data):
            return False, status
        if require_nonempty:
            val = data.get(key)
            total = data.get("totalFound", data.get("total", len(val) if isinstance(val, list) else 0))
            return bool(total and int(total) > 0), status
        return True, status
    except Exception:
        return False, status


def _extract_ats_from_text(final_url: str, body: str) -> tuple[str, str] | None:
    haystack = f"{final_url}\n{body}"
    m = WORKDAY_URL_RE.search(haystack)
    if m:
        tenant, wd, site = m.group(1), m.group(2).lower(), m.group(3)
        if site.lower() not in ("wday", "cxs", "en-us", "login", "robots.txt"):
            return "workday", f"https://{tenant}.{wd}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs"
    m = WORKDAY_SITE_RE.search(haystack)
    if m:
        wd, tenant, site = m.group(1).lower(), m.group(2), m.group(3)
        return "workday", f"https://{wd}.myworkdaysite.com/wday/cxs/{tenant}/{site}/jobs"
    m = GREENHOUSE_URL_RE.search(haystack)
    if m:
        board = m.group(1)
        if board.lower() not in ("embed", "jobs", "api"):
            return "greenhouse", f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
    m = LEVER_URL_RE.search(haystack)
    if m:
        return "lever", f"https://api.lever.co/v0/postings/{m.group(1)}?mode=json"
    m = ASHBY_URL_RE.search(haystack)
    if m:
        return "ashby", f"https://api.ashbyhq.com/posting-api/job-board/{m.group(1)}"
    m = SMARTRECRUITERS_URL_RE.search(haystack)
    if m:
        return "smartrecruiters", f"https://api.smartrecruiters.com/v1/companies/{m.group(1)}/postings"
    m = ORACLE_ORC_RE.search(haystack)
    if m:
        host, site = m.group(1), m.group(2)
        return (
            "oracle_orc",
            f"{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
            f"?onlyData=true&expand=requisitionList.secondaryLocations&finder=findReqs;siteNumber={site}",
        )
    low = haystack.lower()
    if "successfactors.com" in low or "successfactors.eu" in low:
        return "successfactors_unsupported", final_url
    if "icims.com" in low:
        return "icims_unsupported", final_url
    if "taleo.net" in low:
        return "taleo_unsupported", final_url
    if "phenom" in low and "careers" in low:
        return "phenom_unsupported", final_url
    return None


def _verify_candidate(provider: str, endpoint: str) -> tuple[bool, int]:
    if provider == "workday":
        return _probe_workday_cxs(endpoint)
    if provider == "greenhouse":
        return _probe_json_get(endpoint, key="jobs")
    if provider == "lever":
        return _probe_json_get(endpoint, key=None)
    if provider == "ashby":
        return _probe_json_get(endpoint, key="jobs")
    if provider == "smartrecruiters":
        return _probe_json_get(endpoint, key="content", require_nonempty=True)
    if provider == "oracle_orc":
        return _probe_json_get(endpoint + ",limit=1", key="items")
    return False, 0


def discover_company_ats(company: dict[str, Any]) -> dict[str, Any]:
    slug = company["slug"]
    domain = (company.get("domain") or "").lower().removeprefix("www.")
    token = domain.split(".")[0] if domain else slug.replace("-", "")
    token = re.sub(r"[^a-z0-9]", "", token.lower())

    # 1. Domain-keyed seed first (live-verified over HTTP)
    if domain in KNOWN_ATS_BY_DOMAIN:
        prov, ep = KNOWN_ATS_BY_DOMAIN[domain]
        ok, status = _verify_candidate(prov, ep)
        if ok:
            return {"ats_provider": prov, "ats_endpoint": ep, "discovery_status": "verified", "http_status": status}
        if prov == "workday" and status == 503:
            return {
                "ats_provider": "workday",
                "ats_endpoint": ep,
                "discovery_status": "workday_maintenance",
                "http_status": 503,
            }

    # 2. Inspect company's own careers / jobs landing pages FIRST (avoids hammering Workday shards)
    saw_antibot = False
    last_status = 0
    detected_unsupported: tuple[str, str] | None = None
    detected_wd_maint: str | None = None
    if domain:
        for url in (f"https://careers.{domain}", f"https://jobs.{domain}", f"https://www.{domain}/careers"):
            status, final_url, body = _http_get(url, timeout=5.5)
            last_status = status or last_status
            if "maintenance-page.html" in final_url:
                detected_wd_maint = final_url
                continue
            if status in (403, 429, 503):
                low = body.lower()
                if any(m in low for m in ANTIBOT_MARKERS) or status == 403:
                    saw_antibot = True
                continue
            if status == 200 and body:
                found = _extract_ats_from_text(final_url, body)
                if found:
                    prov, ep = found
                    if prov.endswith("_unsupported"):
                        detected_unsupported = (prov.replace("_unsupported", ""), ep)
                    else:
                        ok, vstatus = _verify_candidate(prov, ep)
                        if ok:
                            return {"ats_provider": prov, "ats_endpoint": ep, "discovery_status": "verified", "http_status": vstatus}
                        if prov == "workday" and vstatus == 503:
                            detected_wd_maint = ep

    if detected_wd_maint:
        return {
            "ats_provider": "workday",
            "ats_endpoint": detected_wd_maint,
            "discovery_status": "workday_maintenance",
            "http_status": 503,
        }

    # 3. Polite direct ATS API fallback (only if careers page didn't expose a verified endpoint)
    if token and len(token) >= 2 and not detected_unsupported:
        gh_ep = f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
        ok, status = _probe_json_get(gh_ep, key="jobs", timeout=3.5)
        if ok:
            return {"ats_provider": "greenhouse", "ats_endpoint": gh_ep, "discovery_status": "verified", "http_status": status}

        sr_ep = f"https://api.smartrecruiters.com/v1/companies/{token}/postings"
        ok, status = _probe_json_get(sr_ep, key="content", require_nonempty=True, timeout=3.5)
        if ok:
            return {"ats_provider": "smartrecruiters", "ats_endpoint": sr_ep, "discovery_status": "verified", "http_status": status}

        # Throttled single-site probe on wd5 & wd1 only
        for wd in ("wd5", "wd1"):
            ep = f"https://{token}.{wd}.myworkdayjobs.com/wday/cxs/{token}/External/jobs"
            ok, status = _probe_workday_cxs(ep, timeout=3.5)
            if ok:
                return {"ats_provider": "workday", "ats_endpoint": ep, "discovery_status": "verified", "http_status": status}
            if status in (429, 503):
                break

    if detected_unsupported:
        return {
            "ats_provider": detected_unsupported[0],
            "ats_endpoint": detected_unsupported[1],
            "discovery_status": "unsupported_ats",
            "http_status": last_status,
        }
    if saw_antibot:
        return {
            "ats_provider": "unknown",
            "ats_endpoint": f"https://careers.{domain}" if domain else "",
            "discovery_status": "blocked_antibot",
            "http_status": last_status,
        }
    return {
        "ats_provider": "unknown",
        "ats_endpoint": f"https://www.{domain}/careers" if domain else "",
        "discovery_status": "no_public_ats_found",
        "http_status": last_status,
    }
