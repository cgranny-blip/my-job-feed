import json
import os
import re
import html
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import urllib.request
import urllib.parse

SCRAPER_VERSION = "2026-12-10 (36 Boards)"

TITLE_KEYWORDS = [
    "marketing operations", "marketing ops", "gtm operations", "gtm ops",
    "revenue operations", "revops", "sales operations", "sales ops",
    "chief of staff", "business operations", "bizops", "enablement",
    "sales enablement", "revenue enablement", "marketing systems",
    "marketing technology", "martech", "go-to-market", "go to market",
    "commercial operations", "growth operations",
    "strategy & operations", "strategy and operations"
]

GETRO_BOARDS = [
    # Original 14 Getro Boards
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
    # 8 Added VC / Growth Equity Boards
    {"name": "Sapphire Ventures", "url": "https://jobs.sapphireventures.com/jobs"},
    {"name": "Summit Partners", "url": "https://jobs.summitpartners.com/jobs"},
    {"name": "Bain Capital Ventures", "url": "https://jobs.baincapitalventures.com/jobs"},
    {"name": "Norwest Venture Partners", "url": "https://careers.norwest.com/jobs"},
    {"name": "Kleiner Perkins", "url": "https://jobs.kleinerperkins.com/jobs"},
    {"name": "GV (Google Ventures)", "url": "https://jobs.gv.com/jobs"},
    {"name": "NEA", "url": "https://careers.nea.com/jobs"},
    {"name": "Madrona Venture Group", "url": "https://jobs.madrona.com/jobs"},
    # 11 New Getro VC / Growth Equity Boards (Added 2026-12-10)
    {"name": "Scale Venture Partners", "url": "https://jobs.scalevp.com/jobs"},
    {"name": "IVP", "url": "https://careers.ivp.com/jobs"},
    {"name": "Redpoint Ventures", "url": "https://careers.redpoint.com/jobs"},
    {"name": "First Round Capital", "url": "https://jobs.firstround.com/jobs"},
    {"name": "Index Ventures", "url": "https://www.indexventures.com/startup-jobs"},
    {"name": "Benchmark", "url": "https://jobs.benchmark.com/jobs"},
    {"name": "Founders Fund", "url": "https://jobs.foundersfund.com/jobs"},
    {"name": "ICONIQ Capital", "url": "https://jobs.iconiqcapital.com/jobs"},
    {"name": "Felicis Ventures", "url": "https://jobs.felicis.com/jobs"},
    {"name": "K1 Investment Management", "url": "https://jobs.k1.com/jobs"},
    {"name": "PSG Equity", "url": "https://jobs.psgequity.com/jobs"},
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
            print(f"Getro API v2 skip ({board_name}): {e}")
    return collected


def extract_next_data_jobs(page_html, board_name, base_url):
    collected = []
    match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page_html, re.S)
    if not match:
        return collected
    data = json.loads(match.group(1))

    def walk(node):
        if isinstance(node, dict):
            title = node.get("title") or node.get("name")
            if isinstance(title, str) and matches_role(title) and any(k in node for k in ("slug", "url", "locations", "organization", "company", "remote")):
                org = node.get("organization") or node.get("company") or {}
                company = org.get("name", "Portfolio Company") if isinstance(org, dict) else str(org)
                locs = node.get("locations") or []
                loc_str = ", ".join([l.get("name", str(l)) if isinstance(l, dict) else str(l) for l in locs]) if isinstance(locs, list) else str(locs)
                if node.get("remote") and "remote" not in loc_str.lower():
                    loc_str = f"Remote ({loc_str})" if loc_str else "Remote"
                raw_url = node.get("url") or ""
                if not raw_url and node.get("slug"):
                    org_slug = org.get("slug", "") if isinstance(org, dict) else ""
                    raw_url = f"{base_url}/companies/{org_slug}/jobs/{node['slug']}" if org_slug else f"{base_url}/{node['slug']}"
                elif raw_url.startswith("/"):
                    parsed = urllib.parse.urlparse(base_url)
                    raw_url = f"{parsed.scheme}://{parsed.netloc}{raw_url}"
                posted_date = parse_date_string(node.get("created_at") or node.get("createdAt") or node.get("published_at") or node.get("posted_at"))
                desc = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(node.get("description") or node.get("snippet") or ""))).strip()
                if raw_url:
                    collected.append({
                        "title": title.strip(),
                        "company": company.strip() or "Portfolio Company",
                        "location": loc_str or "Location not listed",
                        "source": board_name,
                        "url": raw_url,
                        "posted_date": posted_date,
                        "description": desc[:2500] if desc else f"{title} at {company}"
                    })
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return collected


def scrape_getro_boards():
    all_found = []
    qps = [
        "",
        "?q=Marketing+Operations",
        "?q=Chief+of+Staff",
        "?q=GTM+Operations",
        "?q=Revenue+Operations",
        "?q=Enablement",
        "?q=Business+Operations"
    ]
    for board in GETRO_BOARDS:
        base_url = board["url"].replace("/jobs", "")
        board_jobs = []
        network_id = None
        for qp in qps:
            try:
                page = fetch_url(f"{board['url']}{qp}")
                if not network_id:
                    network_id = extract_network_id(page)
                board_jobs.extend(extract_next_data_jobs(page, board["name"], base_url))
            except Exception:
                break
        if not board_jobs and network_id:
            board_jobs.extend(query_getro_v2_api(network_id, board["name"], base_url))
        print(f"{board['name']}: {len(board_jobs)} matches")
        all_found.extend(board_jobs)
    return all_found


def scrape_html_board(name, url, base_domain):
    collected = []
    try:
        page = fetch_url(url)
        next_jobs = extract_next_data_jobs(page, name, base_domain)
        if next_jobs:
            print(f"{name}: {len(next_jobs)} matches")
            return next_jobs
        for href, inner in re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.S | re.I):
            clean_title = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inner))).strip()
            if 6 <= len(clean_title) <= 130 and matches_role(clean_title):
                full_url = href if href.startswith("http") else f"{base_domain}{href}"
                collected.append({
                    "title": clean_title,
                    "company": "See Listing",
                    "location": "Check Listing",
                    "source": name,
                    "url": full_url,
                    "posted_date": None,
                    "description": clean_title
                })
        print(f"{name}: {len(collected)} matches")
    except Exception as e:
        print(f"Error on {name}: {e}")
    return collected


if __name__ == "__main__":
    seen_history = load_seen_jobs()
    now_utc = datetime.utcnow()
    now_central = datetime.now(ZoneInfo("America/Chicago"))
    cutoff_dt = now_utc - timedelta(hours=48)

    all_jobs = []
    all_jobs.extend(scrape_getro_boards())
    all_jobs.extend(scrape_html_board("a16z Jobs", "https://jobs.a16z.com/", "https://jobs.a16z.com"))
    all_jobs.extend(scrape_html_board("Chief of Staff Network", "https://www.chiefofstaff.network/jobs", "https://www.chiefofstaff.network"))
    all_jobs.extend(scrape_html_board("Chief of Staff Job", "https://www.chiefofstaffjob.com/", "https://www.chiefofstaffjob.com"))

    if os.path.exists("browser_jobs.json"):
        try:
            with open("browser_jobs.json", "r", encoding="utf-8") as bf:
                browser_items = json.load(bf)
                print(f"Merged {len(browser_items)} browser-scraped jobs.")
                all_jobs.extend(browser_items)
        except Exception as e:
            print(f"Browser jobs merge warning: {e}")

    seen_urls = set()
    unique_jobs = []
    for job in all_jobs:
        url = job["url"]
        if url in seen_urls:
            continue
        seen_urls.add(url)
        if url not in seen_history:
            seen_history[url] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
        first_dt = datetime.strptime(seen_history[url], "%Y-%m-%dT%H:%M:%SZ")
        job["first_seen"] = first_dt.strftime("%Y-%m-%d")
        job["is_new"] = first_dt >= cutoff_dt
        unique_jobs.append(job)

    unique_jobs.sort(key=lambda x: (x.get("posted_date") or x["first_seen"]), reverse=True)
    save_seen_jobs(seen_history)

    sources = sorted(list(set(j["source"] for j in unique_jobs)))
    source_options = "\n".join([f'<option value="{html.escape(s)}">{html.escape(s)}</option>' for s in sources])
    new_count = sum(1 for j in unique_jobs if j.get("is_new"))
    jobs_json = json.dumps(unique_jobs).replace("</script>", "<\\/script>")
    updated_stamp = f"{now_central.strftime('%Y-%m-%d %I:%M %p %Z')} | Scraper code last updated: {SCRAPER_VERSION}"

    with open("template.html", "r", encoding="utf-8") as f:
        page_html = f.read()

    page_html = (
        page_html
        .replace("__UPDATED_AT__", updated_stamp)
        .replace("__SCRAPER_VERSION__", SCRAPER_VERSION)
        .replace("__TOTAL_JOBS__", str(len(unique_jobs)))
        .replace("__SOURCE_COUNT__", str(len(sources)))
        .replace("__SOURCE_OPTIONS__", source_options)
        .replace("__NEW_COUNT__", str(new_count))
        .replace("__JOBS_JSON__", jobs_json)
    )

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(page_html)

    print(f"Built index.html with {len(unique_jobs)} unique jobs.")
