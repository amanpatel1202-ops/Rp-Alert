import os
import re
import json
from urllib.parse import urljoin, urlparse
from playwright.sync_api import sync_playwright

FORUM_URL = "https://gta5grand.com/forum/forums/178/"
WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
HISTORY_FILE = "seen.json"

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r") as f:
            return json.load(f)
    return None

def save_history(ids):
    with open(HISTORY_FILE, "w") as f:
        json.dump(ids, f, indent=2)

def get_complaints():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(
            viewport={"width": 1366, "height": 768}
        )

        try:
            response = page.goto(
                FORUM_URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_timeout(4000)

            status = response.status if response else "unknown"

            if response and response.status >= 400:
                raise RuntimeError(
                    f"Forum returned HTTP {status}"
                )

            threads = page.locator(".structItem--thread")
            count = threads.count()

            if count == 0:
                title = page.title()
                body = page.locator("body").inner_text()[:500]
                raise RuntimeError(
                    f"No threads found. Page title: {title}. "
                    f"Page text: {body}"
                )

            complaints = []

            for i in range(count):
                item = threads.nth(i)

                link = item.locator(
                    ".structItem-title a[href*='/threads/']"
                ).first

                if link.count() == 0:
                    continue

                href = link.get_attribute("href")
                if not href:
                    continue

                url = urljoin(FORUM_URL, href)
                title_text = link.inner_text().strip()

                path = urlparse(url).path
                match = re.search(
                    r"/threads/.*?[./](\d+)(?:/|$)",
                    path
                )

                thread_id = (
                    match.group(1)
                    if match else path.rstrip("/")
                )

                author_element = item.locator(
                    ".structItem-minor a.username"
                ).first

                author = (
                    author_element.inner_text().strip()
                    if author_element.count()
                    else "Unknown"
                )

                complaints.append({
                    "id": thread_id,
                    "title": title_text,
                    "author": author,
                    "url": url
                })

            if not complaints:
                raise RuntimeError(
                    "Thread containers found, but no valid links."
                )

            return complaints

        finally:
            browser.close()

def send_discord(complaint):
    if not WEBHOOK_URL:
        raise RuntimeError("Discord webhook secret missing")

    import requests

    payload = {
        "embeds": [{
            "title": "NEW EN2 PLAYER COMPLAINT",
            "description": (
                f"**Complaint:** {complaint['title']}\n"
                f"**Author:** {complaint['author']}\n"
                f"**Server:** EN2\n"
                f"**Section:** Complaints About Players\n\n"
                f"[Open Complaint]({complaint['url']})"
            ),
            "color": 15158332
        }]
    }

    r = requests.post(
        WEBHOOK_URL,
        json=payload,
        timeout=20
    )
    r.raise_for_status()

def main():
    complaints = get_complaints()
    current_ids = [c["id"] for c in complaints]

    previous_ids = load_history()

    if previous_ids is None:
        save_history(current_ids)
        print(f"Initial baseline saved: {len(current_ids)} complaints")
        return

    previous_set = set(previous_ids)

    new_complaints = [
        c for c in complaints
        if c["id"] not in previous_set
    ]

    for complaint in reversed(new_complaints):
        send_discord(complaint)
        print(f"Alert sent: {complaint['title']}")

    save_history(list(dict.fromkeys(previous_ids + current_ids)))

    print(f"Monitoring complete. New complaints: {len(new_complaints)}")

if __name__ == "__main__":
    main()
