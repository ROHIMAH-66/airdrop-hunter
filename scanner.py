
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
    "airdrop", "crypto airdrop", "token airdrop",
    "testnet", "incentivized testnet", "retroactive",
    "points campaign", "points program",
    "reward campaign", "rewards campaign",
    "community rewards", "token distribution",
    "token claim", "claim rewards", "claim tokens",
    "galxe quest", "layer3 quest", "zealy quest",
    "airdrop eligibility", "snapshot",
    "farming points", "early user rewards"
]

DANGER_PATTERNS = [
    r"share your seed phrase",
    r"enter your seed phrase",
    r"send your seed phrase",
    r"share your private key",
    r"send your private key",
    r"send crypto to claim",
    r"send funds to claim",
    r"transfer funds to claim",
    r"pay a fee to unlock",
    r"send us crypto to claim"
]

PAID_PATTERNS = [
    r"deposit required",
    r"minimum deposit",
    r"must deposit",
    r"deposit to qualify",
    r"buy token to qualify",
    r"purchase required",
    r"mandatory staking",
    r"stake to qualify",
    r"staking required",
    r"pay to participate",
    r"paid subscription",
    r"trading volume required",
    r"trade to qualify",
    r"futures trading required",
    r"open a leveraged position",
    r"minimum trading volume",
    r"hold .* token to qualify"
]

FREE_PATTERNS = [
    r"no deposit required",
    r"without deposit",
    r"free to participate",
    r"completely free",
    r"no purchase required",
    r"no payment required",
    r"free testnet",
    r"free quest"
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

    # Bersihkan frasa negatif agar "no deposit required"
    # tidak salah dibaca sebagai syarat deposit.
    checked = re.sub(
        r"\b(?:no|without|not required|does not require)\s+"
        r"(?:any\s+)?(?:deposit|staking|purchase|payment|trading)\b",
        "",
        t
    )

    if any(re.search(p, t) for p in DANGER_PATTERNS):
        return "BLOCK", "Indikasi permintaan data rahasia atau transfer dana"

    if any(re.search(p, checked) for p in PAID_PATTERNS):
        return "PAID", "Ada indikasi syarat modal, deposit, staking, atau trading"

    if any(re.search(p, t) for p in FREE_PATTERNS):
        return "FREE", "Artikel menyebut gratis, tetapi syarat resmi belum diverifikasi"

    if any(word in t for word in AIRDROP_WORDS):
        return "UNKNOWN", "Biaya dan persyaratan belum diketahui"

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

def scan():
    seen = load_seen()
    updated = set(seen)

    total = 0
    new_count = 0
    duplicate = 0
    free_count = 0
    unknown_count = 0
    paid = 0
    blocked = 0
    skipped = 0
    sent = 0
    failed = 0

    for source, feed in SOURCES.items():
        try:
            response = requests.get(
                feed,
                headers={"User-Agent": "AirdropHunterV10/1.0"},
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

                if status == "FREE":
                    free_count += 1
                    label = "PRIORITAS GRATIS - BELUM TERVERIFIKASI"
                    warning = (
                        "Periksa biaya gas dan syarat tersembunyi."
                    )
                else:
                    unknown_count += 1
                    label = "BELUM TERVERIFIKASI"
                    warning = (
                        "Jangan berasumsi gratis. Periksa syarat resmi."
                    )

                message = (
                    "🪂 AIRDROP HUNTER V10\n"
                    "━━━━━━━━━━━━━━━━\n\n"
                    f"📌 {title}\n\n"
                    f"📂 Kategori: {get_category(content)}\n"
                    f"🌐 Blockchain: {get_chain(content)}\n"
                    f"📍 Status: {label}\n"
                    f"📝 Alasan: {reason}\n\n"
                    "💰 Reward: Belum diverifikasi\n"
                    "💸 Deposit: Belum diverifikasi\n"
                    "⛽ Gas fee: Belum diperiksa\n"
                    "🛡 Keamanan: Belum diaudit\n\n"
                    f"🔗 Sumber: {source}\n"
                    f"{link}\n\n"
                    f"⚠️ {warning}\n"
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

    print("===== AIRDROP HUNTER V10 =====")
    print("Artikel:", total)
    print("Artikel baru:", new_count)
    print("Duplikat:", duplicate)
    print("Prioritas gratis:", free_count)
    print("Belum terverifikasi:", unknown_count)
    print("Peluang berbayar:", paid)
    print("Diblokir:", blocked)
    print("Tidak relevan:", skipped)
    print("Notifikasi:", sent)
    print("Gagal kirim:", failed)
    print("Riwayat:", len(updated))


if __name__ == "__main__":
    scan()
    
    for source, feed in SOURCES.items():
        try:
            response = requests.get(
                feed,
                headers={"User-Agent": "AirdropHunterV10/1.0"},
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

                if status == "FREE":
                    free_count += 1
                    label = "PRIORITAS GRATIS - BELUM TERVERIFIKASI"
                    warning = (
                        "Periksa apakah ada biaya gas, syarat tersembunyi, "
                        "atau kewajiban transaksi."
                    )
                else:
                    unknown_count += 1
                    label = "BELUM TERVERIFIKASI"
                    warning = (
                        "Jangan berasumsi gratis. Periksa seluruh syarat "
                        "resmi sebelum ikut."
                    )

                message = (
                    "🪂 AIRDROP HUNTER V10\n"
                    "━━━━━━━━━━━━━━━━\n\n"
                    f"📌 {title}\n\n"
                    f"📂 Kategori: {get_category(content)}\n"
                    f"🌐 Blockchain: {get_chain(content)}\n"
                    f"📍 Status: {label}\n"
                    f"📝 Alasan: {reason}\n\n"
                    "💰 Reward: Belum diverifikasi\n"
                    "💸 Deposit: Belum diverifikasi\n"
                    "⛽ Gas fee: Belum diperiksa\n"
                    "🛡 Keamanan: Belum diaudit\n\n"
                    f"🔗 Sumber: {source}\n"
                    f"{link}\n\n"
                    f"⚠️ {warning}\n"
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

    with open(SEEN_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(updated), f, indent=2)

    print("===== AIRDROP HUNTER V10 =====")
    print("Artikel:", total)
    print("Artikel baru:", new_count)
    print("Duplikat:", duplicate)
    print("Prioritas gratis:", free_count)
    print("Belum terverifikasi:", unknown_count)
    print("Peluang berbayar:", paid)
    print("Diblokir:", blocked)
    print("Tidak relevan:", skipped)
    print("Notifikasi:", sent)
    print("Gagal kirim:", failed)
    print("Riwayat:", len(updated))


if __name__ == "__main__":
    scan()
        
