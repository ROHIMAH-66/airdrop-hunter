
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

PAID_PATTERNS = [
    r"\bdeposit required\b",
    r"\bmust deposit\b",
    r"\bminimum deposit\b",
    r"\bbuy tokens? to qualify\b",
    r"\bpurchase tokens? required\b",
    r"\bmandatory staking\b",
    r"\bpay to participate\b",
    r"\btrading volume required\b"
]

def clean(value):
    value = html.unescape(value or "")
    return re.sub(r"<[^>]*>", " ", value).strip()

def get_text(item, name):
    for child in item:
        if child.tag.split("}")[-1] == name:
            return clean(child.text)
    return ""

def get_link(item):
    for child in item:
        if child.tag.split("}")[-1] == "link":
            href = child.attrib.get("href")
            if href:
                return href.strip()
            return (child.text or "").strip()
    return ""

def load_seen():
    try:
        with open(SEEN_FILE) as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def get_category(text):
    t = text.lower()

    if "testnet" in t:
        return "TESTNET"
    if "retroactive" in t:
        return "RETROACTIVE"
    if "points" in t:
        return "POINTS"
    if "waitlist" in t:
        return "WAITLIST"
    if any(x in t for x in ["quest", "mission", "task"]):
        return "QUEST / TASK"
    if any(x in t for x in ["claim", "airdrop"]):
        return "AIRDROP / CLAIM"

    return "PROJECT BARU"

def get_chain(text):
    t = text.lower()

    chains = {
        "Solana": ["solana", "sol"],
        "TON": ["ton blockchain", "ton network"],
        "Ethereum": ["ethereum", "eth"],
        "Base": ["base network", "base chain"],
        "Arbitrum": ["arbitrum"],
        "Optimism": ["optimism"],
        "Sui": ["sui network"],
        "BNB Chain": ["bnb chain", "binance smart chain"]
    }

    for chain, words in chains.items():
        if any(word in t for word in words):
            return chain

    return "Belum diketahui"

def has_paid_requirement(text):
    t = text.lower()
    return any(re.search(pattern, t) for pattern in PAID_PATTERNS)

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    r = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": True
        },
        timeout=20
    )
    r.raise_for_status()

def scan():
    seen = load_seen()
    updated = set(seen)

    total = 0
    sent = 0
    blocked = 0

    for source, feed in SOURCES.items():
        try:
            response = requests.get(
                feed,
                headers={"User-Agent": "AirdropHunterV3/1.0"},
                timeout=30
            )
            response.raise_for_status()

            root = ET.fromstring(response.content)

            items = [
                element for element in root.iter()
                if element.tag.split("}")[-1] in ("item", "entry")
            ]

            for item in items:
                total += 1

                title = get_text(item, "title")
                link = get_link(item)

                if not title or not link:
                    continue

                if not link.startswith("https://"):
                    continue

                guid = get_text(item, "guid")
                if not guid:
                    guid = get_text(item, "id")
                if not guid:
                    guid = link

                uid = source + ":" + guid

                if uid in seen:
                    continue

                description = (
                    get_text(item, "description") or
                    get_text(item, "summary")
                )

                content = title + " " + description

                if has_paid_requirement(content):
                    blocked += 1
                    updated.add(uid)
                    continue

                category = get_category(content)
                chain = get_chain(content)

                message = (
                    "🪂 AIRDROP HUNTER V3\n"
                    "━━━━━━━━━━━━━━━━\n\n"
                    f"📌 {title}\n\n"
                    f"🏷 Kategori: {category}\n"
                    f"🌐 Blockchain: {chain}\n"
                    f"📰 Sumber: {source}\n\n"
                    "💰 Deposit wajib: Tidak terdeteksi\n"
                    "🎁 Reward: Belum dikonfirmasi\n"
                    "💸 Biaya gas: Belum diperiksa\n"
                    "🛡 Status: PERLU VERIFIKASI\n\n"
                    f"🔗 INFORMASI:\n{link}\n\n"
                    "⚠️ Ini kandidat, bukan jaminan reward.\n"
                    "Periksa website resmi sebelum ikut.\n"
                    "Jangan berikan seed phrase/private key.\n"
                    "Jangan kirim crypto untuk klaim hadiah."
                )

                send_telegram(message)

                updated.add(uid)
                sent += 1

        except Exception as error:
            print(f"ERROR {source}: {error}")

    with open(SEEN_FILE, "w") as f:
        json.dump(sorted(updated), f, indent=2)

    print("=== AIRDROP HUNTER V3 ===")
    print("Artikel diperiksa:", total)
    print("Notifikasi:", sent)
    print("Kandidat berbayar diblokir:", blocked)
    print("Riwayat tersimpan:", len(updated))

if __name__ == "__main__":
    scan()
    
