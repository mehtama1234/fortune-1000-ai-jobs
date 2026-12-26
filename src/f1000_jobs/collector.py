"""Multi-ATS live AI job collector with full JD fetching and resumable SQLite persistence."""
from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from f1000_jobs.db import compute_posting_hash
from f1000_jobs.discovery import USER_AGENT, WORKDAY_SEMAPHORE, discover_company_ats
from f1000_jobs.extractor import analyze_posting, is_ai_posting, strip_html

AI_SEARCH_QUERIES = (
    "artificial intelligence",
    "machine learning",
    "generative ai",
    "data scientist",
)


def _ssl_ctx() -> ssl.SSLContext:
    return ssl.create_default_context()


def _json_request(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 10.0,
) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    is_workday = "myworkdayjobs.com" in url or "myworkdaysite.com" in url
    for attempt in range(2):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            if is_workday:
                with WORKDAY_SEMAPHORE:
                    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
                        raw = resp.read(2_500_000).decode("utf-8", errors="ignore")
                        return int(resp.status), json.loads(raw)
            else:
                with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
                    raw = resp.read(2_500_000).decode("utf-8", errors="ignore")
                    return int(resp.status), json.loads(raw)
        except urllib.error.HTTPError as exc:
            code = int(exc.code)
            if code == 429 and attempt == 0:
                time.sleep(1.5)
                continue
            return code, None
        except Exception:
            return 0, None
    return 429, None


def _collect_workday(endpoint: str, max_jds: int = 12) -> tuple[int, list[dict[str, Any]], int]:
    """Query Workday CXS across AI keywords and fetch full JDs for top matches."""
    base_url = endpoint.rsplit("/jobs", 1)[0]
    parsed = urllib.parse.urlparse(endpoint)
    host_origin = f"{parsed.scheme}://{parsed.netloc}"
    seen: dict[str, dict[str, Any]] = {}
    last_status = 0

    for q in AI_SEARCH_QUERIES:
        status, data = _json_request(
            endpoint,
            method="POST",
            payload={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": q},
            timeout=9.0,
        )
        last_status = status or last_status
        if status != 200 or not isinstance(data, dict):
            continue
        for item in data.get("jobPostings", []) or []:
            title = str(item.get("title") or "").strip()
            ext_path = str(item.get("externalPath") or "").strip()
            if not title or not ext_path:
                continue
            if not is_ai_posting(title):
                continue
            if ext_path not in seen:
                seen[ext_path] = {
                    "external_id": str((item.get("bulletFields") or [ext_path])[0]),
                    "title": title,
                    "location": str(item.get("locationsText") or "").strip(),
                    "posted_at": str(item.get("postedOn") or "").strip(),
                    "external_path": ext_path,
                    "url": f"{host_origin}{ext_path}" if ext_path.startswith("/") else ext_path,
                    "description_text": "",
                }

    postings = list(seen.values())
    jds_fetched = 0
    for p in postings[:max_jds]:
        detail_url = f"{base_url}{p['external_path']}"
        d_status, d_data = _json_request(detail_url, method="GET", timeout=7.0)
        if d_status == 200 and isinstance(d_data, dict):
            info = d_data.get("jobPostingInfo") or {}
            desc = strip_html(str(info.get("jobDescription") or ""))
            if desc:
                p["description_text"] = desc[:12000]
                jds_fetched += 1
            if info.get("externalUrl"):
                p["url"] = str(info["externalUrl"])
            if info.get("location") and not p["location"]:
                p["location"] = str(info["location"])
    return last_status, postings, jds_fetched


def _collect_greenhouse(endpoint: str) -> tuple[int, list[dict[str, Any]], int]:
    status, data = _json_request(endpoint, timeout=12.0)
    if status != 200 or not isinstance(data, dict):
        return status, [], 0
    out: list[dict[str, Any]] = []
    jds = 0
    for item in data.get("jobs", []) or []:
        title = str(item.get("title") or "").strip()
        desc = strip_html(str(item.get("content") or ""))
        if not is_ai_posting(title, desc):
            continue
        loc = str((item.get("location") or {}).get("name") or "").strip()
        if desc:
            jds += 1
        out.append(
            {
                "external_id": str(item.get("id") or ""),
                "title": title,
                "location": loc,
                "posted_at": str(item.get("updated_at") or ""),
                "url": str(item.get("absolute_url") or ""),
                "description_text": desc[:12000],
            }
        )
    return status, out, jds


def _collect_lever(endpoint: str) -> tuple[int, list[dict[str, Any]], int]:
    status, data = _json_request(endpoint, timeout=12.0)
    if status != 200 or not isinstance(data, list):
        return status, [], 0
    out: list[dict[str, Any]] = []
    jds = 0
    for item in data:
        title = str(item.get("text") or "").strip()
        desc = strip_html(str(item.get("descriptionPlain") or item.get("description") or ""))
        if not is_ai_posting(title, desc):
            continue
        loc = str((item.get("categories") or {}).get("location") or "").strip()
        if desc:
            jds += 1
        out.append(
            {
                "external_id": str(item.get("id") or ""),
                "title": title,
                "location": loc,
                "posted_at": str(item.get("createdAt") or ""),
                "url": str(item.get("hostedUrl") or ""),
                "description_text": desc[:12000],
            }
        )
    return status, out, jds


def _collect_ashby(endpoint: str) -> tuple[int, list[dict[str, Any]], int]:
    status, data = _json_request(endpoint, timeout=12.0)
    if status != 200 or not isinstance(data, dict):
        return status, [], 0
    out: list[dict[str, Any]] = []
    jds = 0
    for item in data.get("jobs", []) or []:
        title = str(item.get("title") or "").strip()
        desc = strip_html(str(item.get("descriptionPlain") or item.get("descriptionHtml") or ""))
        if not is_ai_posting(title, desc):
            continue
        loc = str(item.get("location") or "").strip()
        if desc:
            jds += 1
        out.append(
            {
                "external_id": str(item.get("id") or ""),
                "title": title,
                "location": loc,
                "posted_at": str(item.get("publishedAt") or ""),
                "url": str(item.get("jobUrl") or ""),
                "description_text": desc[:12000],
            }
        )
    return status, out, jds


def _collect_smartrecruiters(endpoint: str, max_jds: int = 12) -> tuple[int, list[dict[str, Any]], int]:
    seen: dict[str, dict[str, Any]] = {}
    last_status = 0
    for q in ("artificial intelligence", "machine learning", "data scientist"):
        url = f"{endpoint}?q={urllib.parse.quote(q)}&limit=25"
        status, data = _json_request(url, timeout=9.0)
        last_status = status or last_status
        if status != 200 or not isinstance(data, dict):
            continue
        for item in data.get("content", []) or []:
            pid = str(item.get("id") or "")
            title = str(item.get("name") or "").strip()
            if not pid or not title or not is_ai_posting(title):
                continue
            if pid not in seen:
                loc_obj = item.get("location") or {}
                loc = ", ".join(filter(None, [loc_obj.get("city"), loc_obj.get("region"), loc_obj.get("country")]))
                seen[pid] = {
                    "external_id": pid,
                    "title": title,
                    "location": loc,
                    "posted_at": str(item.get("releasedDate") or ""),
                    "url": str(item.get("ref") or ""),
                    "description_text": "",
                }
    postings = list(seen.values())
    jds = 0
    for p in postings[:max_jds]:
        if p["url"].startswith("http"):
            ds, dd = _json_request(p["url"], timeout=7.0)
            if ds == 200 and isinstance(dd, dict):
                sections = ((dd.get("jobAd") or {}).get("sections") or {})
                parts = [
                    strip_html(str((sections.get(k) or {}).get("text") or ""))
                    for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation")
                ]
                desc = " ".join(x for x in parts if x).strip()
                if desc:
                    p["description_text"] = desc[:12000]
                    jds += 1
    return last_status, postings, jds


def _collect_oracle_orc(endpoint: str) -> tuple[int, list[dict[str, Any]], int]:
    seen: dict[str, dict[str, Any]] = {}
    last_status = 0
    for q in ("artificial intelligence", "machine learning", "data scientist"):
        url = f"{endpoint},limit=25,keyword={urllib.parse.quote(q)}"
        status, data = _json_request(url, timeout=9.0)
        last_status = status or last_status
        if status != 200 or not isinstance(data, dict):
            continue
        items = data.get("items") or []
        reqs = (items[0].get("requisitionList") or []) if items else []
        for item in reqs:
            rid = str(item.get("Id") or "")
            title = str(item.get("Title") or "").strip()
            if not rid or not title or not is_ai_posting(title):
                continue
            if rid not in seen:
                desc = strip_html(
                    f"{item.get('ShortDescriptionStr') or ''} {item.get('ExternalQualificationsStr') or ''}"
                )
                seen[rid] = {
                    "external_id": rid,
                    "title": title,
                    "location": str(item.get("PrimaryLocation") or ""),
                    "posted_at": str(item.get("PostedDate") or ""),
                    "url": endpoint.split("/hcmRestApi")[0],
                    "description_text": desc[:12000],
                }
    postings = list(seen.values())
    jds = sum(1 for p in postings if len(p["description_text"]) >= 120)
    return last_status, postings, jds


def collect_company(company: dict[str, Any], max_jds: int = 12) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Discover ATS and collect AI job postings + full JDs for a single Fortune 1000 company."""
    t0 = time.perf_counter()
    now_utc = datetime.now(timezone.utc).isoformat()
    disc = discover_company_ats(company)
    prov = disc["ats_provider"]
    ep = disc["ats_endpoint"]
    disc_status = disc["discovery_status"]
    http_status = int(disc.get("http_status", 0))

    raw_posts: list[dict[str, Any]] = []
    jds_fetched = 0
    final_status = disc_status
    err_note = ""

    if disc_status == "verified":
        if prov == "workday":
            http_status, raw_posts, jds_fetched = _collect_workday(ep, max_jds=max_jds)
        elif prov == "greenhouse":
            http_status, raw_posts, jds_fetched = _collect_greenhouse(ep)
        elif prov == "lever":
            http_status, raw_posts, jds_fetched = _collect_lever(ep)
        elif prov == "ashby":
            http_status, raw_posts, jds_fetched = _collect_ashby(ep)
        elif prov == "smartrecruiters":
            http_status, raw_posts, jds_fetched = _collect_smartrecruiters(ep, max_jds=max_jds)
        elif prov == "oracle_orc":
            http_status, raw_posts, jds_fetched = _collect_oracle_orc(ep)

        if http_status == 200:
            final_status = "indexed" if raw_posts else "zero_ai_roles"
        elif http_status in (403, 429):
            final_status = "blocked_antibot"
            err_note = f"HTTP {http_status}"
        else:
            final_status = "http_error"
            err_note = f"HTTP {http_status}"

    enriched_posts: list[dict[str, Any]] = []
    for p in raw_posts:
        analysis = analyze_posting(p["title"], p.get("location", ""), p.get("description_text", ""))
        enriched_posts.append(
            {
                "posting_hash": compute_posting_hash(
                    company["slug"], p["external_id"], p["title"], p.get("location", "")
                ),
                "company_slug": company["slug"],
                "rank": int(company["rank"]),
                "company_name": company["name"],
                "sector": company["sector"],
                "industry": company["industry"],
                "ats_provider": prov,
                "external_id": p["external_id"],
                "title": p["title"],
                "location": p.get("location", ""),
                "work_mode": analysis["work_mode"],
                "posted_at": p.get("posted_at", ""),
                "url": p.get("url", ""),
                "description_text": p.get("description_text", ""),
                "job_family": analysis["job_family"],
                "seniority": analysis["seniority"],
                "salary_min": analysis["salary_min"],
                "salary_max": analysis["salary_max"],
                "collected_at_utc": now_utc,
            }
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    receipt = {
        "company_slug": company["slug"],
        "rank": int(company["rank"]),
        "company_name": company["name"],
        "sector": company["sector"],
        "industry": company["industry"],
        "domain": company.get("domain", ""),
        "ats_provider": prov,
        "ats_endpoint": ep,
        "status": final_status,
        "http_status": http_status,
        "ai_jobs_found": len(enriched_posts),
        "jds_fetched": jds_fetched,
        "elapsed_ms": elapsed_ms,
        "error_note": err_note,
        "checked_at_utc": now_utc,
    }
    return receipt, enriched_posts
