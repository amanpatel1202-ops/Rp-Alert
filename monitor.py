import os
import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin

FORUM_URL = "https://gta5grand.com/forum/forums/178/"
WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "")
HISTORY_FILE = "seen.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; EN2ComplaintMonitor/1.0)"
}

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r") as f:
            return json.load(f)
    return None

def save_history(ids):
    with open(HISTORY_FILE, "w") as f:
        json.dump(ids, f, indent=2)

def get_complaints():
    response = requests.get(
        FORUM_URL,
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    complaints = []

    for item in soup.select(".structItem--thread"):
        link = item.select_one(
            ".structItem-title a[href*='/threads/']"
        )

        if not link:
            continue

        url = urljoin(FORUM_URL, link.get("href", ""))
        title = link.get_text(" ", strip=True)

        if not title or "/threads/" not in url:
            continue

        thread_id = url.split("/threads/")[-1].split("/")[0].split(".")[0]

        author_element = item.select_one(
            ".structItem-minor a.username"
        )
        author = (
            author_element.get_text(strip=True)
            if author_element else "Unknown"
        )

        complaints.append({
            "id": thread_id,
            "title": title,
            "author": author,
            "url": url
        })

    if not complaints:
        raise RuntimeError(
            "No complaint threads found. Forum layout may have changed."
        )

    return complaints

def send_discord(complaint):
    if not WEBHOOK_URL:
        raise RuntimeError("Discord webhook secret is missing!")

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

    response = requests.post(
        WEBHOOK_URL,
        json=payload,
        timeout=20
    )
    response.raise_for_status()

def main():
    complaints = get_complaints()
    current_ids = [c["id"] for c in complaints]

    previous_ids = load_history()

    # First run: save existing complaints without alerts.
    if previous_ids is None:
        save_history(current_ids)
        print(f"Initial setup complete. Saved {len(current_ids)} existing complaints.")
        return

    previous_set = set(previous_ids)
    new_complaints = [
        c for c in complaints
        if c["id"] not in previous_set
    ]

    # Send alerts for newly detected threads.
    for complaint in reversed(new_complaints):
        send_discord(complaint)
        print(f"Alert sent: {complaint['title']}")

    save_history(current_ids)
    print(f"Check complete. New complaints: {len(new_complaints)}")

if __name__ == "__main__":
    main()
