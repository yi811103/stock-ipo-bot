import datetime
import json
import os
import re
import requests

print("[BOOT] bot.py started", flush=True)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
STATE_FILE = "notified.json"
MAX_NOTIFY_PER_RUN = 10

CUSTOM_SOURCES = [
    (
        "TWSE上市申購",
        "https://wwwc.twse.com.tw/rwd/zh/announcement/publicForm?response=json",
    ),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/html, */*",
    "Referer": "https://www.twse.com.tw/zh/announcement/public.html",
}


def send_msg(text: str) -> None:
    if not BOT_TOKEN or not CHAT_ID:
        print("[TG] 缺少 TELEGRAM_BOT_TOKEN 或 TELEGRAM_CHAT_ID", flush=True)
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    res = requests.post(
        url,
        json={"chat_id": CHAT_ID, "text": text[:4000]},
        timeout=15,
    )
    print(f"[TG] HTTP {res.status_code} | {res.text[:120]}", flush=True)
    res.raise_for_status()


def load_notified() -> set[str]:
    if not os.path.exists(STATE_FILE):
        return set()
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_notified(data: set[str]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(data), f, ensure_ascii=False, indent=2)


def roc_to_date(roc_str: str) -> datetime.date | None:
    m = re.match(r"^(\d{2,3})[./-](\d{1,2})[./-](\d{1,2})$", roc_str.strip())
    if not m:
        return None
    try:
        return datetime.date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def fetch_latest_close_price(code: str) -> float | None:
    stock_code = re.sub(r"[A-Za-z]+$", "", code).strip()
    if not stock_code:
        return None

    try:
        resp = requests.get(
            "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY",
            params={"response": "json", "stockNo": stock_code},
            headers=HEADERS,
            timeout=15,
        )
        if resp.status_code == 200:
            rows = resp.json().get("data", [])
            if rows:
                last_row = rows[-1]
                for idx in (6, 7, 5):
                    if idx < len(last_row):
                        val_str = str(last_row[idx]).replace(",", "").strip()
                        if re.fullmatch(r"\d+(?:\.\d+)?", val_str):
                            price = float(val_str)
                            if 0.1 < price < 10000:
                                return price
    except Exception as exc:
        print(f"[CLOSE-TWSE {stock_code}] {exc}", flush=True)

    try:
        resp = requests.get(
            "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes",
            headers=HEADERS,
            timeout=15,
        )
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list):
                for r in rows:
                    if str(r.get("SecuritiesCompanyCode", "")).strip() == stock_code:
                        for key in ("Close", "ClosingPrice", "收盤"):
                            if key in r and r[key]:
                                val_str = str(r[key]).replace(",", "").strip()
                                if re.fullmatch(r"\d+(?:\.\d+)?", val_str):
                                    return float(val_str)
    except Exception as exc:
        print(f"[CLOSE-TPEX {stock_code}] {exc}", flush=True)

    return None
