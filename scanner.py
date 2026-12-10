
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
    "CoinGabbar Airdrop": "https://www.coingabbar.com/airdrop-rssfeed",
    "AirdropAlert": "https://airdropalert.com/feed/rssfeed",
    "CoinGabbar English": "https://www.coingabbar.com/coinGabbarEnglishCommonRssFeed"
}


SEEN_FILE = "seen.json"

AIRDROP_WORDS = [
    "airdrop",
    "crypto airdrop",
    "token airdrop",
    "testnet",
    "incentivized testnet",
    "retroactive",
    "retroactive airdrop",
    "points campaign",
    "points program",
    "reward campaign",
    "rewards campaign",
    "community rewards",
    "token distribution",
    "token claim",
    "claim rewards",
    "claim tokens",
    "galxe quest",
    "layer3 quest",
    "zealy quest",
    "airdrop eligibility",
    "snapshot",
    "farming points",
    "early user rewards"
]

PAID_WORDS = [
    "deposit required",
    "minimum deposit",
    "must deposit",
    "deposit to qualify",
    "buy token to qualify",
    "purchase required",
    "mandatory staking",
    "pay to participate",
    "paid subscription",
    "trading volume required",
    "trade to qualify",
    "stake to qualify"
]

DANGER_WORDS = [
    "share your seed phrase",
    "enter your seed phrase",
    "send your seed phrase",
    "share your private key",
    "send your private key",
    "send crypto to claim",
    "send funds to claim",
    "send us crypto to claim"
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
            if child.text:
                return child.text.strip()
    return ""


def load_seen():
    try:
        with open(SEEN_FILE, encoding="utf-8") as f:
            data = json.load(f)
            return set(data) if isinstance(data, list) else set()
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def classify(text):
    t = text.lower()

    if any(word in t for word in DANGER_WORDS):
        return "BLOCK", "Indikasi permintaan informasi rahasia atau transfer dana"

    if any(word in t for word in PAID_WORDS):
        return "PAID", "Ada indikasi persyaratan pembayaran"

    if any(word in t for word in AIRDROP_WORDS):
        return "CANDIDATE", "Berkaitan dengan airdrop atau reward crypto"

    return "SKIP", "Bukan informasi airdrop"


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
    if "quest" in t:
        return "QUEST"
    if "claim" in t:
        return "TOKEN CLAIM"
    if "airdrop" in t:
        return "AIRDROP"

    return "REWARD CAMPAIGN"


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
        raise RuntimeError(result.get("description", "Telegram error"))

    return True


def scan():
    seen = load_seen()
    updated = set(seen)

    total = 0
    new_count = 0
    duplicate = 0
    candidates = 0
    paid = 0
    blocked = 0
    skipped = 0
    sent = 0
    failed = 0

    for source, feed in SOURCES.items():
        try:
            response = requests.get(
                feed,
                headers={"User-Agent": "AirdropHunterV8/1.0"},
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

                if uid in updated:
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

                if status == "BLOCK":
                    blocked += 1
                    updated.add(uid)
                    continue

                if status == "PAID":
                    paid += 1
                    updated.add(uid)
                    continue

                if status == "SKIP":
                    skipped += 1
                    updated.add(uid)
                    continue

                candidates += 1

                message = (
                    "🪂 AIRDROP HUNTER V8\n"
                    "━━━━━━━━━━━━━━━━\n\n"
                    f"📌 {title}\n\n"
                    f"📂 Kategori: {get_category(content)}\n"
                    f"🌐 Blockchain: {get_chain(content)}\n"
                    "🟢 Status: KANDIDAT AIRDROP\n"
                    f"📝 Alasan: {reason}\n\n"
                    "💰 Reward: Belum diverifikasi\n"
                    "💸 Deposit: Perlu cek syarat resmi\n"
                    "⛽ Gas fee: Belum diperiksa\n"
                    "🛡 Keamanan: Belum diverifikasi\n\n"
                    f"🔗 Sumber: {source}\n"
                    f"{link}\n\n"
                    "⚠️ Bukan jaminan reward.\n"
                    "Periksa persyaratan resmi sebelum ikut.\n"
                    "Jangan berikan seed phrase/private key.\n"
                    "Jangan transfer dana untuk klaim."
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

    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(updated), f, indent=2)

    print("===== AIRDROP HUNTER V8 =====")
    print("Artikel:", total)
    print("Artikel baru:", new_count)
    print("Duplikat:", duplicate)
    print("Kandidat:", candidates)
    print("Peluang berbayar:", paid)
    print("Diblokir:", blocked)
    print("Tidak relevan:", skipped)
    print("Notifikasi:", sent)
    print("Gagal kirim:", failed)
    print("Riwayat:", len(updated))


if __name__ == "__main__":
    scan()
    
