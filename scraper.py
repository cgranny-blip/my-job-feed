import json
import os
import re
import html
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import urllib.request
import urllib.parse

TITLE_KEYWORDS = [
    "marketing operations", "marketing ops", "gtm operations", "gtm ops",
    "revenue operations", "revops", "sales operations", "sales ops",
    "chief of staff", "business operations", "bizops", "enablement",
    "marketing systems", "marketing technology", "martech", "go-to-market",
    "go to market", "commercial operations", "growth operations"
]

GETRO_BOARDS = [
    {"name": "Battery Ventures", "url": "https://jobs.battery.com/jobs"},
    {"name": "Sequoia Capital", "url": "https://jobs.sequoiacap.com/jobs"},
    {"name": "General Catalyst", "url": "https://jobs.generalcatalyst.com/jobs"},
    {"name": "Bessemer (BVP)", "url": "https://jobs.bvp.com/jobs"},
    {"name": "Lightspeed (LSVP)", "url": "https://jobs.lsvp.com/jobs"},
    {"name": "Insight Partners", "url": "https://jobs.insightpartners.com/jobs"},
    {"name": "Francisco Partners", "url": "https://careers.franciscopartners.com/jobs"},
    {"name": "Vista Equity Portfolio", "url": "https://jobs.vistaequitypartners.com/jobs"},
    {"name": "Accel", "url": "https://jobs.accel.com/jobs"},
    {"name": "Khosla Ventures", "url": "https://jobs.khoslaventures.com/jobs"},
    {"name": "Craft Ventures", "url": "https://jobs.craftventures.com/jobs"},
    {"name": "Jobs in VC", "url": "https://jobsinvc.getro.com/jobs"},
    {"name": "Greylock Partners", "url": "https://jobs.greylock.com/jobs"},
    {"name": "Menlo Ventures", "url": "https://jobs.menloventures.com/jobs"},
]

SEEN_FILE = "seen_jobs.json"


def load_seen_jobs():
    if not os.path.exists(SEEN_FILE):
        return {}
    with open(SEEN_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_seen_jobs(seen_dict):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(seen_dict, f, indent=2, sort_keys=True)


def matches_role(title):
    t = title.lower()
    return any(kw in t for kw in TITLE_KEYWORDS)


def parse_date_string(raw_val):
    if not raw_val:
        return None
    if isinstance(raw_val, (int, float)):
        ts = raw_val / 1000.0 if raw_val > 1e11 else raw_val
        return datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d")
    if isinstance(raw_val, str):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw_val.strip())
        if m:
            return m.group(1)
    return None


def fetch_url(url, data=None, headers=None):
    default_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/json,*/*;q=0.8"
    }
    if headers:
        default_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=default_headers)
    with urllib.request.urlopen(req, timeout=12) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def extract_network_id(page_html):
    for pat in [r'"networkId"\s*:\s*(\d+)', r'"network_id"\s*:\s*(\d+)', r'"collectionId"\s*:\s*(\d+)', r'collections/(\d+)']:
        m = re.search(pat, page_html)
        if m:
            return m.group(1)
    return None


def query_getro_v2_api(network_id, board_name, base_url):
    collected = []
    terms = ["Marketing Operations", "Chief of Staff", "GTM Operations", "Enablement", "Business Operations", "Revenue Operations"]
    api_url = f"https://api.getro.com/api/v2/collections/{network_id}/search/jobs"
    for term in terms:
        try:
            payload = json.dumps({"hitsPerPage": 50, "page": 0, "query": term, "filters": {}}).encode("utf-8")
            raw = fetch_url(api_url, data=payload, headers={"Content-Type": "application/json", "Origin": base_url})
            data = json.loads(raw)
            results = data.get("results", {}).get("jobs", []) or data.get("jobs", []) or data.get("hits", [])
            for j in results:
                title = j.get("title") or ""
                if not matches_role(title):
                    continue
                org = j.get("organization") or {}
                company = org.get("name", "Portfolio Company") if isinstance(org, dict) else "Portfolio Company"
                locs = j.get("locations") or []
                loc_str = ", ".join([l.get("name", str(l)) if isinstance(l, dict) else str(l) for l in locs])
                if j.get("remote") and "remote" not in loc_str.lower():
                    loc_str = f"Remote ({loc_str})" if loc_str else "Remote"
                slug = j.get("slug", "")
                org_slug = org.get("slug", "") if isinstance(org, dict) else ""
                job_url = j.get("url") or (f"{base_url}/companies/{org_slug}/jobs/{slug}" if org_slug and slug else "")
                if job_url.startswith("/"):
                    job_url = f"{base_url}{job_url}"
                posted_date = parse_date_string(j.get("created_at") or j.get("published_at") or j.get("posted_at"))
                desc = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(j.get("description") or j.get("snippet") or ""))).strip()
                if job_url:
                    collected.append({
                        "title": title.strip(),
                        "company": company.strip(),
                        "location": loc_str or "Location not listed",
                        "source": board_name,
                        "url": job_url,
                        "posted_date": posted_date,
                        "description": desc[:2500] if desc else f"{title} at {company}"
                    })
        except Exception as e:
            print(f"Get
