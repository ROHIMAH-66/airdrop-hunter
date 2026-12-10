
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
    "AirdropAlert": "https://airdropalert.com/feed/rssfeed",
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/"
}

SEEN_FILE = "seen.json"

FREE_WORDS = [
    "airdrop", "free airdrop", "no deposit",
    "testnet", "incentivized testnet",
    "retroactive", "quest", "points",
    "waitlist", "faucet", "early access",
    "community rewards", "rewards campaign",
    "galxe", "layer3", "zealy", "taskon",
    "potential airdrop", "points campaign"
]

PAID_WORDS = [
    "deposit required", "minimum deposit",
    "must deposit", "deposit to qualify",
    "purchase required", "mandatory staking",
    "pay to participate", "paid subscription",
    "trading volume required", "trade to qualify",
    "stake to qualify"
]

DANGER_WORDS = [
    "seed phrase", "private key",
    "send crypto to claim", "send funds to claim",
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
            return (
                child.attrib.get("href")
                or child.text
                or ""
            ).strip()
    return ""


def load_seen():
    try:
        with open(SEEN_FILE) as f:
            data = json.load(f)
            return set(data) if isinstance(data, list) else set()
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def classify(text):
    t = text.lower()

    if any(word in t for word in DANGER_WORDS):
        return "DIBLOKIR", "Indikasi berbahaya"

    if any(word in t for word in PAID_WORDS):
        return "BERBAYAR", "Ada indikasi syarat pembayaran"

    if any(word in t for word in FREE_WORDS):
        return "KANDIDAT GRATIS", "Cocok dengan filter peluang awal"

    return "LAINNYA", "Tidak cocok dengan filter"


def get_chain(text):
    t = text.lower()

    for chain, words in CHAIN_WORDS.items():
        if any(word in t for word in words):
            return chain

    return "Belum diketahui"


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
    if "airdrop" in t:
        return "AIRDROP"

    return "PROJECT AWAL"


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
        raise RuntimeError(result.get("description"))

    return True


def scan():
    seen = load_seen()
    updated = set(seen)

    total = 0
    new_count = 0
    duplicate = 0
    free_count = 0
    paid_count = 0
    blocked_count = 0
    other_count = 0
    sent = 0
    failed = 0

    for source, feed in SOURCES.items():
        try:
            response = requests.get(
                feed,
                headers={"User-Agent": "AirdropHunterV7/1.0"},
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
                    continue

                parsed = urlparse(link)

                if parsed.scheme != "https" or not parsed.netloc:
                    continue

                guid = (
                    get_field(item, "guid")
                    or get_field(item, "id")
                    or link
                )

                uid = source + ":" + guid

                if uid in seen:
                    duplicate += 1
                    continue

                new_count += 1

                description = (
                    get_field(item, "description")
                    or get_field(item, "summary")
                )

                content = title + " " + description

                status, reason = classify(content)

                print(f"[{status}] {title}")

                if status == "BERBAYAR":
                    paid_count += 1
                    updated.add(uid)
                    continue

                if status == "DIBLOKIR":
                    blocked_count += 1
                    updated.add(uid)
                    continue

                if status == "LAINNYA":
                    other_count += 1
                    updated.add(uid)
                    continue

                free_count += 1

                message = (
                    "🪂 AIRDROP HUNTER V7\n"
                    "━━━━━━━━━━━━━━━━\n\n"
                    f"📌 {title}\n\n"
                    f"📂 Kategori: {get_category(content)}\n"
                    f"🌐 Blockchain: {get_chain(content)}\n"
                    "🟢 Status: KANDIDAT GRATIS\n"
                    f"📝 Alasan: {reason}\n\n"
                    "💰 Reward: Belum diverifikasi\n"
                    "💸 Deposit: Belum diverifikasi\n"
                    "⛽ Gas fee: Belum diperiksa\n"
                    "🛡 Keamanan: Belum diverifikasi\n\n"
                    f"🔗 Sumber: {source}\n"
                    f"{link}\n\n"
                    "⚠️ Periksa persyaratan resmi.\n"
                    "Jangan berikan seed phrase/private key.\n"
                    "Jangan kirim dana untuk klaim."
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

    print("===== AIRDROP HUNTER V7 =====")
    print("Artikel:", total)
    print("Artikel baru:", new_count)
    print("Duplikat:", duplicate)
    print("Kandidat gratis:", free_count)
    print("Peluang berbayar:", paid_count)
    print("Diblokir:", blocked_count)
    print("Lainnya:", other_count)
    print("Notifikasi:", sent)
    print("Gagal kirim:", failed)
    print("Riwayat:", len(updated))


if __name__ == "__main__":
    scan()
    
