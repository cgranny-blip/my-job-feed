import json
import re
import html
from datetime import datetime
import urllib.request
import urllib.parse

# Broadened keyword matching for Marketing Ops, GTM Ops, RevOps, Enablement & Chief of Staff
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
]

def matches_role(title):
    t = title.lower()
    return any(kw in t for kw in TITLE_KEYWORDS)

def fetch_url(url, data=None, headers=None):
    default_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9"
    }
    if headers:
        default_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=default_headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def extract_next_data_jobs(page_html, board_name, base_url):
    """Extracts preloaded job JSON from Next.js __NEXT_DATA__ script tags used by Getro & modern boards."""
    collected = []
    match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page_html, re.S)
    if not match:
        return collected

    try:
        data = json.loads(match.group(1))
    except Exception:
        return collected

    # Recursively walk JSON tree to find job objects
    def walk(node):
        if isinstance(node, dict):
            # Check if this dict looks like a job posting
            title = node.get("title") or node.get("name")
            if isinstance(title, str) and matches_role(title):
                # Avoid matching company names or category filters by verifying job-like fields
                if any(k in node for k in ("slug", "url", "locations", "organization", "company", "remote", "compensation")):
                    org = node.get("organization") or node.get("company") or {}
                    company = org.get("name", "Portfolio Company") if isinstance(org, dict) else str(org)
                    
                    locs = node.get("locations") or []
                    if isinstance(locs, list):
                        loc_str = ", ".join([l.get("name", str(l)) if isinstance(l, dict) else str(l) for l in locs])
                    else:
                        loc_str = str(locs)
                    if node.get("remote") and "remote" not in loc_str.lower():
                        loc_str = f"Remote ({loc_str})" if loc_str else "Remote"
                    if not loc_str:
                        loc_str = "Location not listed"

                    raw_url = node.get("url") or ""
                    if not raw_url and node.get("slug"):
                        org_slug = org.get("slug", "") if isinstance(org, dict) else ""
                        if org_slug:
                            raw_url = f"{base_url.rstrip('/')}/companies/{org_slug}/jobs/{node['slug']}"
                        else:
                            raw_url = f"{base_url.rstrip('/')}/{node['slug']}"
                    elif raw_url.startswith("/"):
                        parsed = urllib.parse.urlparse(base_url)
                        raw_url = f"{parsed.scheme}://{parsed.netloc}{raw_url}"

                    desc = node.get("description") or node.get("snippet") or ""
                    desc = re.sub(r"<[^>]+>", " ", str(desc))
                    desc = re.sub(r"\s+", " ", desc).strip()

                    if raw_url:
                        collected.append({
                            "title": title.strip(),
                            "company": company.strip() or "Portfolio Company",
                            "location": loc_str,
                            "source": board_name,
                            "url": raw_url,
                            "description": desc[:2500] if desc else f"{title} at {company} ({loc_str})"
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
    # Query both base /jobs page and keyword-filtered URLs so Next.js preloads matching jobs
    query_params = [
        "",
        "?q=Marketing+Operations",
        "?q=Chief+of+Staff",
        "?q=GTM+Operations",
        "?q=Enablement",
        "?q=Business+Operations"
    ]
    for board in GETRO_BOARDS:
        board_count = 0
        for qp in query_params:
            target_url = f"{board['url']}{qp}"
            try:
                page = fetch_url(target_url)
                jobs = extract_next_data_jobs(page, board["name"], board["url"].replace("/jobs", ""))
                all_found.extend(jobs)
                board_count += len(jobs)
            except Exception as e:
                print(f"Warning on {target_url}: {e}")
        print(f"{board['name']}: extracted {board_count} raw matches")
    return all_found

def scrape_html_board(name, url, base_domain):
    collected = []
    try:
        page = fetch_url(url)
        # First check if __NEXT_DATA__ exists on this board too
        next_jobs = extract_next_data_jobs(page, name, base_domain)
        if next_jobs:
            return next_jobs

        links = re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.S | re.I)
        for href, inner in links:
            clean_title = re.sub(r"<[^>]+>", " ", inner)
            clean_title = html.unescape(re.sub(r"\s+", " ", clean_title)).strip()
            if len(clean_title) < 6 or len(clean_title) > 130:
                continue
            if matches_role(clean_title):
                full_url = href if href.startswith("http") else f"{base_domain}{href}"
                collected.append({
                    "title": clean_title,
                    "company": "See Listing",
                    "location": "Check Listing",
                    "source": name,
                    "url": full_url,
                    "description": clean_title
                })
    except Exception as e:
        print(f"Error scraping {name}: {e}")
    return collected

def build_html(jobs):
    updated_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    jobs_json = json.dumps(jobs)
    sources = sorted(list(set(j["source"] for j in jobs)))
    source_options = "\n".join([f'<option value="{html.escape(s)}">{html.escape(s)}</option>' for s in sources])

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Executive & Operations Job Feed</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f4f6f8; color: #1e293b; margin: 0; padding: 24px; }}
  .container {{ max-width: 1100px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 1.6rem; color: #0f172a; }}
  .meta {{ color: #64748b; font-size: 0.9rem; }}
  .controls {{ background: #fff; padding: 16px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); display: grid; grid-template-columns: 1fr 1fr 180px 180px; gap: 12px; margin-bottom: 16px; }}
  input, select {{ padding: 10px 12px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 0.95rem; width: 100%; box-sizing: border-box; }}
  .pills {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }}
  .pill {{ background: #e2e8f0; border: none; padding: 6px 12px; border-radius: 999px; font-size: 0.85rem; cursor: pointer; color: #334155; }}
  .pill.active, .pill:hover {{ background: #0f172a; color: #fff; }}
  .card {{ background: #fff; padding: 18px 20px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); margin-bottom: 12px; border-left: 4px solid #2563eb; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }}
  .job-title {{ font-size: 1.1rem; font-weight: 600; color: #1d4ed8; text-decoration: none; }}
  .job-title:hover {{ text-decoration: underline; }}
  .badge {{ background: #eff6ff; color: #1e40af; padding: 3px 9px; border-radius: 5px; font-size: 0.8rem; font-weight: 500; white-space: nowrap; }}
  .sub {{ margin-top: 6px; font-size: 0.9rem; color: #475569; }}
  .desc {{ margin-top: 10px; font-size: 0.88rem; color: #64748b; line-height: 1.45; }}
  @media (max-width: 850px) {{ .controls {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>VC / PE & Executive Operations Feed</h1>
    <div class="meta">Updated: {updated_at} • Showing <span id="count">0</span> of {len(jobs)} roles</div>
  </header>

  <div class="controls">
    <input type="text" id="titleFilter" placeholder="Filter by Title (e.g. Marketing, Chief of Staff)...">
    <input type="text" id="descFilter" placeholder="Search keyword (company, Salesforce, description)...">
    <select id="sourceFilter">
      <option value="all">All Boards ({len(sources)})</option>
      {source_options}
    </select>
    <select id="locFilter">
      <option value="all" selected>All Locations</option>
      <option value="remote">Remote Tagged</option>
    </select>
  </div>

  <div class="pills">
    <button class="pill active" onclick="quickFilter('', this)">All Matched</button>
    <button class="pill" onclick="quickFilter('Marketing', this)">Marketing Ops</button>
    <button class="pill" onclick="quickFilter('Chief of Staff', this)">Chief of Staff</button>
    <button class="pill" onclick="quickFilter('GTM', this)">GTM / RevOps</button>
    <button class="pill" onclick="quickFilter('Enablement', this)">Enablement</button>
    <button class="pill" onclick="quickFilter('Business Operations', this)">BizOps</button>
    <button class="pill" onclick="quickFilter('Director', this)">Director+</button>
  </div>

  <div id="results"></div>
</div>

<script>
const JOBS = {jobs_json};

function quickFilter(term, btn) {{
  document.getElementById('titleFilter').value = term;
  document.querySelectorAll('.pill').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  render();
}}

function render() {{
  const tQuery = document.getElementById('titleFilter').value.toLowerCase().trim();
  const dQuery = document.getElementById('descFilter').value.toLowerCase().trim();
  const srcMode = document.getElementById('sourceFilter').value;
  const locMode = document.getElementById('locFilter').value;

  const filtered = JOBS.filter(job => {{
    const matchTitle = !tQuery || job.title.toLowerCase().includes(tQuery);
    const matchDesc = !dQuery || (job.description + ' ' + job.title + ' ' + job.company + ' ' + job.location).toLowerCase().includes(dQuery);
    const matchSrc = srcMode === 'all' || job.source === srcMode;
    const matchLoc = locMode === 'all' || job.location.toLowerCase().includes('remote');
    return matchTitle && matchDesc && matchSrc && matchLoc;
  }});

  document.getElementById('count').textContent = filtered.length;
  const container = document.getElementById('results');

  if (filtered.length === 0) {{
    container.innerHTML = '<div class="card">No matching roles found for this filter combination.</div>';
    return;
  }}

  container.innerHTML = filtered.map(j => `
    <div class="card">
      <div class="card-top">
        <a class="job-title" href="${{j.url}}" target="_blank" rel="noopener">${{j.title}}</a>
        <span class="badge">${{j.source}}</span>
      </div>
      <div class="sub"><strong>${{j.company}}</strong> • ${{j.location}}</div>
      <div class="desc">${{j.description.slice(0, 260)}}${{j.description.length > 260 ? '...' : ''}}</div>
    </div>
  `).join('');
}}

document.getElementById('titleFilter').addEventListener('input', render);
document.getElementById('descFilter').addEventListener('input', render);
document.getElementById('sourceFilter').addEventListener('change', render);
document.getElementById('locFilter').addEventListener('change', render);
render();
</script>
</body>
</html>"""
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(page_html)

if __name__ == "__main__":
    all_jobs = []
    all_jobs.extend(scrape_getro_boards())
    all_jobs.extend(scrape_html_board("a16z Jobs", "https://jobs.a16z.com/", "https://jobs.a16z.com"))
    all_jobs.extend(scrape_html_board("Chief of Staff Network", "https://www.chiefofstaff.network/jobs", "https://www.chiefofstaff.network"))
    all_jobs.extend(scrape_html_board("Chief of Staff Job", "https://www.chiefofstaffjob.com/", "https://www.chiefofstaffjob.com"))

    # Deduplicate by URL
    seen = set()
    unique_jobs = []
    for job in all_jobs:
        if job["url"] not in seen:
            seen.add(job["url"])
            unique_jobs.append(job)

    build_html(unique_jobs)
    print(f"Built index.html with {len(unique_jobs)} unique jobs.")
