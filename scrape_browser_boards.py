import json
import re
from playwright.sync_api import sync_playwright

TITLE_KEYWORDS = [
    "marketing operations", "marketing ops", "gtm operations", "gtm ops",
    "revenue operations", "revops", "sales operations", "sales ops",
    "chief of staff", "business operations", "bizops", "enablement",
    "sales enablement", "revenue enablement", "marketing systems",
    "marketing technology", "martech", "go-to-market", "go to market",
    "commercial operations", "growth operations",
    "strategy & operations", "strategy and operations"
]

BROWSER_BOARDS = [
    {"name": "Sequoia Capital", "url": "https://jobs.sequoiacap.com/jobs"},
    {"name": "Bessemer (BVP)", "url": "https://jobs.bvp.com/jobs"},
    {"name": "Lightspeed (LSVP)", "url": "https://jobs.lsvp.com/jobs"},
    {"name": "Vista Equity Portfolio", "url": "https://jobs.vistaequitypartners.com/jobs"},
    {"name": "Greylock Partners", "url": "https://jobs.greylock.com/jobs"},
    # Additional high-signal VC & PE boards to check via browser rendering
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


def matches_role(title):
    t = title.lower()
    return any(kw in t for kw in TITLE_KEYWORDS)


def run():
    collected = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        for board in BROWSER_BOARDS:
            board_count = 0
            try:
                page.goto(board["url"], wait_until="networkidle", timeout=35000)
                page.wait_for_timeout(3000)

                for _ in range(2):
                    page.mouse.wheel(0, 2500)
                    page.wait_for_timeout(1200)

                anchors = page.query_selector_all("a[href]")
                for a in anchors:
                    href = a.get_attribute("href") or ""
                    text = re.sub(r"\s+", " ", (a.inner_text() or "")).strip()
                    if len(text) < 6 or len(text) > 130:
                        continue
                    if not matches_role(text):
                        continue

                    if href.startswith("/"):
                        base = "/".join(board["url"].split("/")[:3])
                        full_url = f"{base}{href}"
                    elif href.startswith("http"):
                        full_url = href
                    else:
                        continue

                    collected.append({
                        "title": text,
                        "company": "Portfolio Company",
                        "location": "Check Listing",
                        "source": board["name"],
                        "url": full_url,
                        "posted_date": None,
                        "description": text
                    })
                    board_count += 1
            except Exception as e:
                print(f"Browser board skip ({board['name']}): {e}")

            print(f"{board['name']}: {board_count} matches")

        browser.close()

    with open("browser_jobs.json", "w", encoding="utf-8") as f:
        json.dump(collected, f, indent=2)


if __name__ == "__main__":
    run()
