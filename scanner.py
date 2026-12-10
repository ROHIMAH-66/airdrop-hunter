
import os
import json
import re
import html
import requests
import xml.etree.ElementTree as ET

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

FEED_URL = "https://www.coingabbar.com/airdrop-rssfeed"
SEEN_FILE = "seen.json"

FREE_WORDS = [
    "free", "no deposit", "testnet", "quest",
    "waitlist", "social tasks", "points"
]

PAID_WORDS = [
    "deposit", "buy token", "stake", "trading",
    "trade volume", "purchase", "pay fee",
    "minimum investment"
]

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": True
        },
        timeout=20
    )
    response.raise_for_status()

def load_seen():
    try:
        with open(SEEN_FILE, "r") as file:
            return set(json.load(file))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def clean_text(value):
    value = html.unescape(value or "")
    return re.sub(r"<[^>]+>", " ", value).strip()

def scan():
    seen = load_seen()

    response = requests.get(
        FEED_URL,
        headers={"User-Agent": "AirdropHunter/1.0"},
        timeout=30
    )
    response.raise_for_status()

    root = ET.fromstring(response.content)
    items = root.findall(".//item")

    new_seen = set(seen)
    alerts = 0

    for item in items:
        title = clean_text(item.findtext("title"))
        description = clean_text(item.findtext("description"))
        link = item.findtext("link", "").strip()

        if not title or not link:
            continue

        uid = item.findtext("guid") or link

        if uid in seen:
            continue

        new_seen.add(uid)

        content = (title + " " + description).lower()

        free_score = sum(word in content for word in FREE_WORDS)
        paid_found = any(word in content for word in PAID_WORDS)

        if free_score < 1 or paid_found:
            continue

        message = (
            "🪂 AIRDROP HUNTER\n\n"
            "🟢 FREE TASK CANDIDATE\n"
            f"📌 {title}\n\n"
            "💰 Modal: Belum perlu deposit menurut filter teks\n"
            "⚠️ Status: BELUM TERVERIFIKASI\n"
            "🔎 Periksa syarat dan website resmi sebelum ikut.\n\n"
            f"🔗 Sumber informasi:\n{link}\n\n"
            "Jangan pernah berikan seed phrase atau private key."
        )

        send_telegram(message)
        alerts += 1

    with open(SEEN_FILE, "w") as file:
        json.dump(sorted(new_seen), file, indent=2)

    print(f"Artikel diperiksa: {len(items)}")
    print(f"Notifikasi dikirim: {alerts}")
    print(f"Total riwayat: {len(new_seen)}")

if __name__ == "__main__":
    scan()
  
