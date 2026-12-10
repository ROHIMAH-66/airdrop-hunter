
import os
import re
import json
import html
import requests
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

SOURCES = {
    "CoinGabbar": "https://www.coingabbar.com/airdrop-rssfeed",
    "AirdropAlert": "https://airdropalert.com/feed/rssfeed"
}

SEEN_FILE = "seen.json"

FREE_WORDS = [
    "free", "no deposit", "free testnet",
    "testnet", "retroactive", "quest",
    "points", "waitlist", "community rewards"
]

PAID_WORDS = [
    "deposit required", "minimum deposit",
    "must deposit", "buy token to qualify",
    "purchase required", "mandatory staking",
    "pay to participate", "trading volume required",
    "paid subscription required"
]

DANGER_WORDS = [
    "seed phrase", "private key",
    "send crypto to claim", "send funds to claim",
    "claim fee", "guaranteed profit",
    "share your recovery phrase"
]

CHAIN_WORDS = {
    "Solana": ["solana"],
    "TON": ["ton blockchain", "ton network"],
    "Ethereum": ["ethereum"],
    "Base": ["base network", "base chain"],
    "Arbitrum": ["arbitrum"],
    "Optimism": ["optimism"],
    "Sui": ["sui network"],
    "BNB Chain": ["bnb chain", "binance smart chain"],
    "Polygon": ["polygon network"],
    "Avalanche": ["avalanche"]
}


def clean(value):
    value = html.unescape(value or "")
    return re.sub(r"<[^>]*>", " ", value).strip()


def get_field(item, field):
    for child in item:
        if child.tag.split("}")[-1] == field:
            return clean("".join(child.itertext()))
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


def classify(text):
    t = text.lower()

    if any(word in t for word in DANGER_WORDS):
        return "HINDARI", 0, "Indikasi permintaan berbahaya"

    if any(word in t for word in PAID_WORDS):
        return "HINDARI", 0, "Ada indikasi biaya wajib"

    if any(word in t for word in FREE_WORDS):
        return "PRIORITAS", 80, "Ada indikasi tugas gratis"

    return "PERIKSA", 40, "Persyaratan belum jelas"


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
    if "claim" in t:
        return "TOKEN CLAIM"
    return "AIRDROP / PROJECT"


def get_chain(text):
    t = text.lower()

    for chain, words in CHAIN_WORDS.items():
        if any(word in t for word in words):
            return chain

    return "Belum diketahui"


def get_deadline(text):
    patterns = [
        r"deadline\s*[:\-]?\s*.{0,35}",
        r"ends?\s*[:\-]?\s*.{0,35}",
        r"until\s*.{0,30}",
        r"closing\s*[:\-]?\s*.{0,30}",
        r"\b\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+20\d{2}\b",
        r"\b20\d{2}[-/]\d{1,2}[-/]\d{1,2}\b"
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            return match.group(0)[:100]

    return "Tidak ditemukan"


def send_message(message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    response = requests.post(
        url,
        data={
            "chat_id": CHAT_ID,
            "text": message,
            "disable_web_page_preview": True
        },
        timeout=25
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            result.get("description", "Telegram menolak pesan")
        )

    return True


def scan():
    seen = load_seen()
    updated = set(seen)

    total = 0
    sent = 0
    failed = 0
    duplicate = 0
    new_articles = 0
    invalid = 0

    for source, feed in SOURCES.items():
        try:
            response = requests.get(
                feed,
                headers={"User-Agent": "AirdropHunterV5/1.0"},
                timeout=30
            )
            response.raise_for_status()

            root = ET.fromstring(response.content)

            items = [
                item for item in root.iter()
                if item.tag.split("}")[-1] in ("item", "entry")
            ]

            print(source, "artikel:", len(items))

            for item in items:
                total += 1

                title = get_field(item, "title")
                link = get_link(item)

                if not title or not link:
                    invalid += 1
                    continue

                parsed = urlparse(link)

                if parsed.scheme != "https" or not parsed.netloc:
                    invalid += 1
                    continue

                guid = get_field(item, "guid")
                if not guid:
                    guid = get_field(item, "id")
                if not guid:
                    guid = link

                uid = source + ":" + guid

                if uid in seen:
                    duplicate += 1
                    continue

                new_articles += 1

                description = (
                    get_field(item, "description") or
                    get_field(item, "summary")
                )

                content = title + " " + description

                status, score, reason = classify(content)
                category = get_category(content)
                chain = get_chain(content)
                deadline = get_deadline(content)

                if status == "PRIORITAS":
                    label = "🟢 PRIORITAS"
                elif status == "HINDARI":
                    label = "🔴 HINDARI"
                else:
                    label = "🟡 PERIKSA"

                message = (
                    "🪂 AIRDROP HUNTER V5\n"
                    "━━━━━━━━━━━━━━━━\n\n"
                    f"📌 {title}\n\n"
                    f"📂 Kategori: {category}\n"
                    f"🌐 Blockchain: {chain}\n"
                    f"📊 Skor filter: {score}/100\n"
                    f"🚦 Status: {label}\n"
                    f"📝 Alasan: {reason}\n"
                    f"⏳ Deadline: {deadline}\n\n"
                    "💰 Reward: Belum diverifikasi\n"
                    "💸 Biaya gas: Belum diperiksa\n"
                    "🛡 Keamanan: Belum diverifikasi\n\n"
                    f"🔗 Sumber: {source}\n{link}\n\n"
                    "⚠️ Skor bukan jaminan profit.\n"
                    "Periksa website dan syarat resmi.\n"
                    "Jangan pernah memberikan seed phrase,\n"
                    "private key, atau mengirim dana untuk klaim."
                )

                try:
                    send_message(message)
                    updated.add(uid)
                    sent += 1
                    print("TERKIRIM:", title)

                except Exception as error:
                    failed += 1
                    print("TELEGRAM ERROR:", repr(error))

        except Exception as error:
            print("SOURCE ERROR:", source, repr(error))

    with open(SEEN_FILE, "w") as f:
        json.dump(sorted(updated), f, indent=2)

    print("===== AIRDROP HUNTER V5 =====")
    print("Artikel:", total)
    print("Artikel baru:", new_articles)
    print("Duplikat:", duplicate)
    print("Artikel tidak valid:", invalid)
    print("Notifikasi:", sent)
    print("Gagal kirim:", failed)
    print("Riwayat:", len(updated))


if __name__ == "__main__":
    scan()
                
