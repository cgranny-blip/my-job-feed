import json
import os
import re
import html
from datetime import datetime, timedelta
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
]

SEEN_FILE = "seen_jobs.json"

def load_seen_jobs():
    if os.path.exists(SEEN_FILE):
        try:
            with open(SEEN_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_seen_jobs(seen_dict):
    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(seen_dict, f, indent=2, sort_keys=True)

def matches_role(title):
    t = title.lower()
    return any(kw in t for kw in TITLE_KEYWORDS)

def parse_date_string(raw_val):
    """Normalizes ISO timestamps or epoch integers into YYYY-MM-DD."""
    if not raw_val:
        return None
    try:
        if isinstance(raw_val, (int, float)):
            # Handle milliseconds vs seconds
            ts = raw_val / 1000.0 if raw_val > 1e11 else raw_val
            return datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d")
        if isinstance(raw_val, str):
            # Match YYYY-MM-DD prefix from ISO strings like 2026-12-05T14:22:10Z
            m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw_val.strip())
            if m:
                return m.group(1)
    except Exception:
        return None
    return None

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
    collected = []
    match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page_html, re.S)
    if not match:
        return collected

    try:
        data = json.loads(match.group(1))
    except Exception:
        return collected

    def walk(node):
        if isinstance(node, dict):
            title = node.get("title") or node.get("name")
            if isinstance(title, str) and matches_role(title):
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

                    # Extract posted date from Getro JSON fields if present
                    posted_raw = (
                        node.get("created_at")
                        or node.get("createdAt")
                        or node.get("published_at")
                        or node.get("publishedAt")
                        or node.get("posted_at")
                        or node.get("postedAt")
                    )
                    posted_date = parse_date_string(posted_raw)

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
                            "posted_date": posted_date,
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
    query_params = [
        "",
        "?q=Marketing+Operations",
        "?q=Chief+of+Staff",
        "?q=GTM+Operations",
        "?q=Enablement",
        "?q=Business+Operations"
    ]
    for board in GETRO_BOARDS:
        for qp in query_params:
            target_url = f"{board['url']}{qp}"
            try:
                page = fetch_url(target_url)
                jobs = extract_next_data_jobs(page, board["name"], board["url"].replace("/jobs", ""))
                all_found.extend(jobs)
            except Exception as e:
                print(f"Warning on {target_url}: {e}")
    return all_found

def scrape_html_board(name, url, base_domain):
    collected = []
    try:
        page = fetch_url(url)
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
                    "posted_date": None,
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
    new_count = sum(1 for j in jobs if j.get("is_new"))

    page_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Executive & Operations Job Feed</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f4f6f8; color: #1e293b; margin: 0; padding: 24px; }}
  .container {{ max-width: 1180px; margin: 0 auto; }}
  header {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }}
  h1 {{ margin: 0; font-size: 1.6rem; color: #0f172a; }}
  .meta-wrap {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .meta {{ color: #64748b; font-size: 0.9rem; }}
  .sync-btn {{ background: #fff; border: 1px solid #cbd5e1; color: #334155; padding: 5px 10px; border-radius: 6px; font-size: 0.8rem; cursor: pointer; }}
  .sync-btn:hover {{ background: #f1f5f9; }}
  .controls {{ background: #fff; padding: 16px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); display: grid; grid-template-columns: 1fr 1fr 150px 155px 145px 175px; gap: 10px; margin-bottom: 16px; }}
  input[type="text"], select {{ padding: 10px 11px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 0.9rem; width: 100%; box-sizing: border-box; }}
  .pills {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }}
  .pill {{ background: #e2e8f0; border: none; padding: 6px 12px; border-radius: 999px; font-size: 0.85rem; cursor: pointer; color: #334155; font-weight: 500; }}
  .pill.active, .pill:hover {{ background: #0f172a; color: #fff; }}
  .pill.new-pill {{ background: #dcfce7; color: #166534; }}
  .pill.new-pill.active, .pill.new-pill:hover {{ background: #16a34a; color: #fff; }}
  .card {{ background: #fff; padding: 18px 20px; border-radius: 10px; box-shadow: 0 1px 3px rgba(0,0,0,0.06); margin-bottom: 12px; border-left: 4px solid #2563eb; transition: opacity 0.15s ease; }}
  .card.is-new {{ border-left-color: #16a34a; }}
  .card.is-applied {{ opacity: 0.62; border-left-color: #94a3b8; background: #f8fafc; }}
  .card-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }}
  .title-wrap {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .job-title {{ font-size: 1.08rem; font-weight: 600; color: #1d4ed8; text-decoration: none; }}
  .job-title:hover {{ text-decoration: underline; }}
  .new-badge {{ background: #16a34a; color: #fff; padding: 2px 7px; border-radius: 4px; font-size: 0.72rem; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; }}
  .right-controls {{ display: flex; align-items: center; gap: 10px; flex-shrink: 0; }}
  .badge {{ background: #eff6ff; color: #1e40af; padding: 3px 9px; border-radius: 5px; font-size: 0.8rem; font-weight: 500; white-space: nowrap; }}
  .applied-label {{ display: inline-flex; align-items: center; gap: 5px; font-size: 0.83rem; font-weight: 600; color: #475569; cursor: pointer; background: #f1f5f9; padding: 4px 9px; border-radius: 6px; border: 1px solid #cbd5e1; user-select: none; }}
  .applied-label.checked {{ background: #e0f2fe; border-color: #7dd3fc; color: #0369a1; }}
  .applied-label input {{ width: 15px; height: 15px; margin: 0; cursor: pointer; }}
  .sub {{ margin-top: 6px; font-size: 0.9rem; color: #475569; }}
  .desc {{ margin-top: 10px; font-size: 0.88rem; color: #64748b; line-height: 1.45; }}
  @media (max-width: 1050px) {{ .controls {{ grid-template-columns: 1fr 1fr; }} }}
  @media (max-width: 600px) {{ .controls {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>VC / PE & Executive Operations Feed</h1>
    <div class="meta-wrap">
      <div class="meta">Updated: {updated_at} • Showing <span id="count">0</span> of {len(jobs)} roles (<span id="appliedCount">0</span> applied)</div>
      <button class="sync-btn" onclick="exportApplied()" title="Copy applied list to transfer between devices">Backup Applied</button>
      <button class="sync-btn" onclick="importApplied()" title="Paste applied list from another device">Restore</button>
    </div>
  </header>

  <div class="controls">
    <input type="text" id="titleFilter" placeholder="Filter by Title (e.g. Marketing, Chief of Staff)...">
    <input type="text" id="descFilter" placeholder="Search keyword (company, Salesforce, description)...">
    <select id="statusFilter">
      <option value="unapplied" selected>Unapplied Only</option>
      <option value="all">All Roles</option>
      <option value="applied">Applied Only</option>
    </select>
    <select id="sourceFilter">
      <option value="all">All Boards ({len(sources)})</option>
      {source_options}
    </select>
    <select id="locFilter">
      <option value="all" selected>All Locations</option>
      <option value="remote">Remote Tagged</option>
    </select>
    <select id="sortFilter">
      <option value="posted_desc" selected>Sort: Newest Posted</option>
      <option value="seen_desc">Sort: First Seen</option>
      <option value="company_asc">Sort: Company (A–Z)</option>
    </select>
  </div>

  <div class="pills">
    <button class="pill active" onclick="quickFilter('', false, this)">All Matched</button>
    <button class="pill new-pill" onclick="quickFilter('', true, this)">New Today ({new_count})</button>
    <button class="pill" onclick="quickFilter('Marketing', false, this)">Marketing Ops</button>
    <button class="pill" onclick="quickFilter('Chief of Staff', false, this)">Chief of Staff</button>
    <button class="pill" onclick="quickFilter('GTM', false, this)">GTM / RevOps</button>
    <button class="pill" onclick="quickFilter('Enablement', false, this)">Enablement</button>
    <button class="pill" onclick="quickFilter('Business Operations', false, this)">BizOps</button>
    <button class="pill" onclick="quickFilter('Director', false, this)">Director+</button>
  </div>

  <div id="results"></div>
</div>

<script>
const JOBS = {jobs_json};
const STORAGE_KEY = "carly_applied_jobs_v1";
let onlyNewMode = false;

function getAppliedSet() {{
  try {{
    return new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"));
  }} catch (e) {{
    return new Set();
  }}
}}

function toggleApplied(url) {{
  const applied = getAppliedSet();
  if (applied.has(url)) {{
    applied.delete(url);
  }} else {{
    applied.add(url);
  }}
  localStorage.setItem(STORAGE_KEY, JSON.stringify([...applied]));
  render();
}}

function exportApplied() {{
  const data = localStorage.getItem(STORAGE_KEY) || "[]";
  prompt("Copy this backup code to paste on another browser/device:", data);
}}

function importApplied() {{
  const raw = prompt("Paste your applied jobs backup code:");
  if (!raw) return;
  try {{
    const arr = JSON.parse(raw);
    if (Array.isArray(arr)) {{
      localStorage.setItem(STORAGE_KEY, JSON.stringify(arr));
      render();
      alert("Restored " + arr.length + " applied roles.");
    }}
  }} catch (e) {{
    alert("Invalid backup format.");
  }}
}}

function quickFilter(term, isNewOnly, btn) {{
  document.getElementById('titleFilter').value = term;
  onlyNewMode = isNewOnly;
  document.querySelectorAll('.pill').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  render();
}}

function escapeAttr(str) {{
  return str.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/'/g, "&#39;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}}

function render() {{
  const tQuery = document.getElementById('titleFilter').value.toLowerCase().trim();
  const dQuery = document.getElementById('descFilter').value.toLowerCase().trim();
  const statusMode = document.getElementById('statusFilter').value;
  const srcMode = document.getElementById('sourceFilter').value;
  const locMode = document.getElementById('locFilter').value;
  const sortMode = document.getElementById('sortFilter').value;
  const appliedSet = getAppliedSet();

  document.getElementById('appliedCount').textContent = appliedSet.size;

  const filtered = JOBS.filter(job => {{
    const isApplied = appliedSet.has(job.url);
    if (statusMode === 'unapplied' && isApplied) return false;
    if (statusMode === 'applied' && !isApplied) return false;
    if (onlyNewMode && !job.is_new) return false;

    const matchTitle = !tQuery || job.title.toLowerCase().includes(tQuery);
    const matchDesc = !dQuery || (job.description + ' ' + job.title + ' ' + job.company + ' ' + job.location).toLowerCase().includes(dQuery);
    const matchSrc = srcMode === 'all' || job.source === srcMode;
    const matchLoc = locMode === 'all' || job.location.toLowerCase().includes('remote');
    return matchTitle && matchDesc && matchSrc && matchLoc;
  }});

  filtered.sort((a, b) => {{
    if (sortMode === 'posted_desc') {{
      const da = a.posted_date || a.first_seen || '0000-00-00';
      const db = b.posted_date || b.first_seen || '0000-00-00';
      if (db !== da) return db.localeCompare(da);
      return a.company.localeCompare(b.company);
    }} else if (sortMode === 'seen_desc') {{
      if (b.first_seen !== a.first_seen) return b.first_seen.localeCompare(a.first_seen);
      return a.company.localeCompare(b.company);
    }} else {{
      return a.company.localeCompare(b.company);
    }}
  }});

  document.getElementById('count').textContent = filtered.length;
  const container = document.getElementById('results');

  if (filtered.length === 0) {{
    container.innerHTML = '<div class="card">No matching roles found for this filter combination.</div>';
    return;
  }}

  container.innerHTML = filtered.map(j => {{
    const isApplied = appliedSet.has(j.url);
    const cardClass = `card ${{j.is_new ? 'is-new' : ''}} ${{isApplied ? 'is-applied' : ''}}`;
    const encodedUrl = encodeURIComponent(j.url);
    const dateLabel = j.posted_date ? `Posted: ${{j.posted_date}}` : `First seen: ${{j.first_seen}}`;
    return `
      <div class="${{cardClass}}">
        <div class="card-top">
          <div class="title-wrap">
            ${{j.is_new ? '<span class="new-badge">New</span>' : ''}}
            <a class="job-title" href="${{escapeAttr(j.url)}}" target="_blank" rel="noopener">${{j.title}}</a>
          </div>
          <div class="right-controls">
            <label class="applied-label ${{isApplied ? 'checked' : ''}}">
              <input type="checkbox" ${{isApplied ? 'checked' : ''}} onchange="toggleApplied(decodeURIComponent('${{encodedUrl}}'))">
              Applied
            </label>
            <span class="badge">${{j.source}}</span>
          </div>
        </div>
        <div class="sub"><strong>${{j.company}}</strong> • ${{j.location}} • ${{dateLabel}}</div>
        <div class="desc">${{j.description.slice(0, 260)}}${{j.description.length > 260 ? '...' : ''}}</div>
      </div>
    `;
  }}).join('');
}}

document.getElementById('titleFilter').addEventListener('input', render);
document.getElementById('descFilter').addEventListener('input', render);
document.getElementById('statusFilter').addEventListener('change', render);
document.getElementById('sourceFilter').addEventListener('change', render);
document.getElementById('locFilter').addEventListener('change', render);
document.getElementById('sortFilter').addEventListener('change', render);
render();
</script>
</body>
</html>"""
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(page_html)

if __name__ == "__main__":
    seen_history = load_seen_jobs()
    now_utc = datetime.utcnow()
    cutoff_dt = now_utc - timedelta(hours=48)

    all_jobs = []
    all_jobs.extend(scrape_getro_boards())
    all_jobs.extend(scrape_html_board("a16z Jobs", "https://jobs.a16z.com/", "https://jobs.a16z.com"))
    all_jobs.extend(scrape_html_board("Chief of Staff Network", "https://www.chiefofstaff.network/jobs", "https://www.chiefofstaff.network"))
    all_jobs.extend(scrape_html_board("Chief of Staff Job", "https://www.chiefofstaffjob.com/", "https://www.chiefofstaffjob.com"))

    seen_urls = set()
    unique_jobs = []
    for job in all_jobs:
        url = job["url"]
        if url in seen_urls:
            continue
        seen_urls.add(url)

        if url not in seen_history:
            seen_history[url] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

        first_seen_iso = seen_history[url]
        try:
            first_dt = datetime.strptime(first_seen_iso, "%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            first_dt = now_utc

        job["first_seen"] = first_dt.strftime("%Y-%m-%d")
        job["is_new"] = first_dt >= cutoff_dt
        unique_jobs.append(job)

    unique_jobs.sort(key=lambda x: (x.get("posted_date") or x["first_seen"]), reverse=True)

    save_seen_jobs(seen_history)
    build_html(unique_jobs)
    print(f"Built index.html with {len(unique_jobs)} unique jobs.")
