import datetime
import json
import os
import re
import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
STATE_FILE = "notified.json"
MAX_NOTIFY_PER_RUN = 10

CUSTOM_SOURCES: list[tuple[str, str]] = [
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


def load_notified() -> set[str]:
    if not os.path.exists(STATE_FILE):
        return set()
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_notified(data: set[str]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(data), f, ensure_ascii=False, indent=2)


def send_msg(text: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    res = requests.post(
        url,
        json={"chat_id": CHAT_ID, "text": text[:4000]},
        timeout=15,
    )
    res.raise_for_status()


def roc_to_date(roc_str: str) -> datetime.date | None:
    """將 '115/11/25' 轉成西元 date"""
    m = re.match(r"^(\d{2,3})[./-](\d{1,2})[./-](\d{1,2})$", roc_str.strip())
    if not m:
        return None
    year = int(m.group(1)) + 1911
    month = int(m.group(2))
    day = int(m.group(3))
    try:
        return datetime.date(year, month, day)
    except ValueError:
        return None


def fetch_latest_close_price(code: str) -> float | None:
    """
    查詢股票最新收盤價（依序嘗試 TWSE 上市與 TPEx 上櫃）
    """
    stock_code = re.sub(r"[A-Za-z]+$", "", code).strip()
    if not stock_code:
        return None

    # 1. 證交所（TWSE）當月個股日成交資訊
    try:
        twse_url = "https://www.twse.com.tw/rwd/zh/afterTrading/STOCK_DAY"
        resp = requests.get(
            twse_url,
            params={"response": "json", "stockNo": stock_code},
            headers=HEADERS,
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            rows = data.get("data", [])
            if rows:
                last_row = rows[-1]
                candidates = [6, 7, 5]
                for idx in candidates:
                    if idx < len(last_row):
                        val_str = str(last_row[idx]).replace(",", "").strip()
                        if re.fullmatch(r"\d+(?:\.\d+)?", val_str):
                            price = float(val_str)
                            if 0.1 < price < 10000:
                                return price
    except Exception:
        pass

    # 2. 櫃買中心（TPEx）上櫃股票行情（若為上櫃標的）
    try:
        tpex_url = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes"
        resp = requests.get(tpex_url, headers=HEADERS, timeout=15)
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
    except Exception:
        pass

    return None


def parse_row(source_name: str, cols: list[str], today_taipei: datetime.date) -> dict | None:
    cleaned
