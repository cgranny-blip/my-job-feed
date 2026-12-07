import json
import re
import html
from datetime import datetime
import urllib.request
import urllib.parse

# Target keywords to pre-filter relevant roles (case-insensitive)
TITLE_KEYWORDS = [
    "marketing operations", "marketing ops", "gtm operations", "gtm ops",
    "revenue operations", "revops", "sales operations", "sales ops",
    "chief of staff", "business operations", "bizops", "enablement",
    "marketing systems", "marketing technology", "martech", "go-to-market"
]

# Getro-powered VC/PE job boards (supports clean public search endpoints)
GETRO_BOARDS = [
    {"name": "Battery Ventures", "domain": "jobs.battery.com"},
    {"name": "Sequoia Capital", "domain": "jobs.sequoiacap.com"},
    {"name": "General Catalyst", "domain": "jobs.generalcatalyst.com"},
    {"name": "Bessemer (BVP)", "domain": "jobs.bvp.com"},
    {"name": "Lightspeed (LSVP)", "domain": "jobs.lsvp.com"},
    {"name": "Insight Partners", "domain": "jobs.insightpartners.com"},
    {"name": "Francisco Partners", "domain": "careers.franciscopartners.com"},
    {"name": "Vista Equity Portfolio", "domain": "jobs.vistaequitypartners.com"},
]

def matches_role(title):
    t = title.lower()
    return any(kw in t for kw in TITLE_KEYWORDS)

def fetch_url(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/json, text/html"
        }
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def scrape_getro_boards():
    collected = []
    search_terms = ["Marketing Operations", "Chief of Staff", "GTM Operations", "Business Operations", "Enablement"]
    
    for board in GETRO_BOARDS:
        for term in search_terms:
            try:
                encoded = urllib.parse.quote(term)
                url = f"https://{board['domain']}/api/v1/jobs?q={encoded}&limit=50"
                raw = fetch_url(url)
                data = json.loads(raw)
                jobs = data.get("jobs", []) if isinstance(data, dict) else []
                
                for j in jobs:
                    title = j.get("title", "")
                    if not matches_role(title):
                        continue
                    company = j.get("organization", {}).get("name", "Portfolio Company")
                    locations = ", ".join(j.get("locations", [])) or ("Remote" if j.get("remote") else "See listing")
                    slug = j.get("slug", "")
                    org_slug = j.get("organization", {}).get("slug", "")
                    job_url = j.get("url") or f"https://{board['domain']}/companies/{org_slug}/jobs/{slug}"
                    desc = re.sub(r"<[^>]+>", " ", j.get("description", "") or "")
                    desc = re.sub(r"\s+", " ", desc).strip()
                    
                    collected.append({
                        "title": title,
                        "company": company,
                        "location": locations,
                        "source": board["name"],
                        "url": job_url,
                        "description": desc[:2500]
                    })
            except Exception as e:
                print(f"Skipping {board['name']} ({term}): {e}")
    return collected

def scrape_html_board(name, url, base_domain):
    collected = []
    try:
        page = fetch_url(url)
        # Extract anchor tags with job links
        links = re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', page, re.S | re.I)
        for href, inner in links:
            clean_title = re.sub(r"<[^>]+>", " ", inner)
            clean_title = html.unescape(re.sub(r"\s+", " ", clean_title)).strip()
            if len(clean_title) < 6 or len(clean_title) > 120:
                continue
            if matches_role(clean_title):
                full_url = href if href.startswith("http") else f"{base_domain}{href}"
                collected.append({
                    "title": clean_title,
                    "company": "See Listing",
                    "location": "Remote / Hybrid",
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
    
    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Executive & Operations Job Feed</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f4f6f8; color: #1e293b; margin: 0; padding: 24px; }}
  .container {{ max-width: 1050px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 1.6rem; color: #0f172a; }}
  .meta {{ color: #64748b; font-size: 0.9rem; }}
  .controls {{ background: #fff; padding: 16px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); display: grid; grid-template-columns: 1fr 1fr 180px; gap: 12px; margin-bottom: 20px; }}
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
  @media (max-width: 700px) {{ .controls {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>VC / PE & Executive Operations Feed</h1>
    <div class="meta">Updated: {updated_at} • Showing <span id="count">0</span> roles</div>
  </header>

  <div class="controls">
    <input type="text" id="titleFilter" placeholder="Filter by Job Title (e.g. Chief of Staff, Marketing Ops)...">
    <input type="text" id="descFilter" placeholder="Search full description (e.g. Salesforce, Pardot, M&A)...">
    <select id="locFilter">
      <option value="all">All Locations</option>
      <option value="remote" selected>Remote Only</option>
    </select>
  </div>

  <div class="pills">
    <button class="pill active" onclick="quickFilter('')">All Matched</button>
    <button class="pill" onclick="quickFilter('Marketing Operations')">Marketing Ops</button>
    <button class="pill" onclick="quickFilter('Chief of Staff')">Chief of Staff</button>
    <button class="pill" onclick="quickFilter('GTM')">GTM Ops</button>
    <button class="pill" onclick="quickFilter('Enablement')">Enablement</button>
    <button class="pill" onclick="quickFilter('Director')">Director+</button>
  </div>

  <div id="results"></div>
</div>

<script>
const JOBS = {jobs_json};

function quickFilter(term) {{
  document.getElementById('titleFilter').value = term;
  document.querySelectorAll('.pill').forEach(p => p.classList.remove('active'));
  event.target.classList.add('active');
  render();
}}

function render() {{
  const tQuery = document.getElementById('titleFilter').value.toLowerCase().trim();
  const dQuery = document.getElementById('descFilter').value.toLowerCase().trim();
  const locMode = document.getElementById('locFilter').value;

  const filtered = JOBS.filter(job => {{
    const matchTitle = !tQuery || job.title.toLowerCase().includes(tQuery);
    const matchDesc = !dQuery || (job.description + ' ' + job.title + ' ' + job.company).toLowerCase().includes(dQuery);
    const matchLoc = locMode === 'all' || job.location.toLowerCase().includes('remote');
    return matchTitle && matchDesc && matchLoc;
  }});

  document.getElementById('count').textContent = filtered.length;
  const container = document.getElementById('results');
  
  if (filtered.length === 0) {{
    container.innerHTML = '<div class="card">No matching roles found. Try switching Location to "All Locations" or clearing a filter.</div>';
    return;
  }}

  container.innerHTML = filtered.map(j => `
    <div class="card">
      <div class="card-top">
        <a class="job-title" href="${{j.url}}" target="_blank" rel="noopener">${{j.title}}</a>
        <span class="badge">${{j.source}}</span>
      </div>
      <div class="sub"><strong>${{j.company}}</strong> • ${{j.location}}</div>
      <div class="desc">${{j.description.slice(0, 260)}}...</div>
    </div>
  `).join('');
}}

document.getElementById('titleFilter').addEventListener('input', render);
document.getElementById('descFilter').addEventListener('input', render);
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
