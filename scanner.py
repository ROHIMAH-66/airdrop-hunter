
import os
import json
import re
import html
import requests
import xml.etree.ElementTree as ET

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

SOURCES = {
    "CoinGabbar": "https://www.coingabbar.com/airdrop-rssfeed",
    "AirdropAlert": "https://airdropalert.com/feed/rssfeed"
}

SEEN_FILE = "seen.json"

FREE_WORDS = [
    "free", "no deposit", "testnet", "quest",
    "waitlist", "social tasks", "points",
    "retroactive", "community rewards"
]

PAID_WORDS = [
    "deposit required", "buy token", "stake required",
    "trading required", "trade volume",
    "purchase required", "minimum investment",
    "pay to participate"
]

def send_message(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    r = requests.post(url, data={
        "chat_id": CHAT_ID,
        "text": message,
        "disable_web_page_preview": True
    }, timeout=20)
    r.raise_for_status()

def load_seen():
    try:
        with open(SEEN_FILE) as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def clean(text):
    text = html.unescape(text or "")
    return re.sub(r"<[^>]*>", " ", text).strip()

def classify(content):
    text = content.lower()

    if any(word in text for word in PAID_WORDS):
        return "MODAL / BERBAYAR", 0

    if "testnet" in text:
        return "TESTNET", 90

    if "retroactive" in text:
        return "RETROACTIVE", 85

    if "points" in text:
        return "POINTS", 75

    if "waitlist" in text:
        return "WAITLIST", 70

    if any(word in text for word in FREE_WORDS):
        return "FREE TASK CANDIDATE", 65

    return "PERLU DITINJAU", 0

def scan():
    seen = load_seen()
    updated = set(seen)
    total = 0
    sent = 0

    for source, feed_url in SOURCES.items():
        try:
            response = requests.get(
                feed_url,
                headers={"User-Agent": "AirdropHunter/2.0"},
                timeout=25
            )
            response.raise_for_status()

            root = ET.fromstring(response.content)

            items = root.findall(".//item")

            if not items:
                items = root.findall(
                    ".//{http://www.w3.org/2005/Atom}entry"
                )

            for item in items:
                total += 1

                title = clean(
                    item.findtext("title") or
                    item.findtext("{http://www.w3.org/2005/Atom}title")
                )

                link = (
                    item.findtext("link") or
                    item.findtext("{http://www.w3.org/2005/Atom}link")
                )

                if not title or not link:
                    continue

                if isinstance(link, str):
                    link = link.strip()
                else:
                    link = link.attrib.get("href", "")

                if not link.startswith("https://"):
                    continue

                guid = (
                    item.findtext("guid") or
                    item.findtext(
                        "{http://www.w3.org/2005/Atom}id"
                    ) or link
                )

                uid = source + ":" + guid

                if uid in seen:
                    continue

                description = clean(
                    item.findtext("description") or
                    item.findtext(
                        "{http://www.w3.org/2005/Atom}summary"
                    )
                )

                content = title + " " + description
                category, score = classify(content)

                if score == 0:
                    continue

                message = (
                    "🪂 AIRDROP HUNTER V2\n"
                    "━━━━━━━━━━━━━━━━\n\n"
                    f"📌 {title}\n\n"
                    f"🏷 Kategori: {category}\n"
                    f"⭐ Skor awal: {score}/100\n"
                    f"📰 Sumber: {source}\n\n"
                    "💰 Modal: Belum terverifikasi\n"
                    "🎁 Reward: Belum terverifikasi\n"
                    "🛡 Keamanan: Perlu pemeriksaan manual\n\n"
                    f"🔗 INFO:\n{link}\n\n"
                    "⚠️ Skor bukan jaminan profit.\n"
                    "Jangan berikan seed phrase/private key.\n"
                    "Jangan deposit hanya demi airdrop."
                )

                send_message(message)
                updated.add(uid)
                sent += 1

        except Exception as error:
            print(f"ERROR {source}: {error}")

    with open(SEEN_FILE, "w") as f:
        json.dump(sorted(updated), f, indent=2)

    print("AIRDROP HUNTER V2")
    print("Artikel diperiksa:", total)
    print("Notifikasi baru:", sent)

if __name__ == "__main__":
    scan()
                
