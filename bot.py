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
                # 常見收盤價在 index 6，若位置不同則找合理價格欄位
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
    cleaned = [re.sub(r"\s+", " ", str(c)).strip() for c in cols if str(c).strip()]
    if not cleaned:
        return None

    # 找股票代號
    code = ""
    code_idx = -1
    for idx, val in enumerate(cleaned):
        if re.fullmatch(r"\d{4}[A-Z]?", val):
            code = val
            code_idx = idx
            break
    if not code:
        return None

    # 股票名稱
    name = ""
    if code_idx - 1 >= 0 and not re.fullmatch(r"[\d,./-]+", cleaned[code_idx - 1]):
        name = cleaned[code_idx - 1]
    elif code_idx + 1 < len(cleaned) and not re.fullmatch(r"[\d,./-]+", cleaned[code_idx + 1]):
        name = cleaned[code_idx + 1]

    # 擷取所有民國日期
    date_strs = [c for c in cleaned if re.fullmatch(r"\d{2,3}[./-]\d{1,2}[./-]\d{1,2}", c)]
    date_objs = [(s, roc_to_date(s)) for s in date_strs]
    valid_dates = [(s, d) for s, d in date_objs if d is not None]

    # 申購區間：通常在抽籤日之前（若至少有 2 組日期，取倒數第 3 與第 2 組作為申購起訖日）
    sub_start_str, sub_start_obj = "未標示", None
    sub_end_str, sub_end_obj = "未標示", None

    if len(valid_dates) >= 3:
        sub_start_str, sub_start_obj = valid_dates[-3]
        sub_end_str, sub_end_obj = valid_dates[-2]
    elif len(valid_dates) == 2:
        sub_start_str, sub_start_obj = valid_dates[0]
        sub_end_str, sub_end_obj = valid_dates[1]
    elif len(valid_dates) == 1:
        sub_start_str, sub_start_obj = valid_dates[0]
        sub_end_str, sub_end_obj = valid_dates[0]

    # 若申購截止日已經過了，就不提醒
    if sub_end_obj is not None and sub_end_obj < today_taipei:
        return None

    sub_period = f"{sub_start_str} ~ {sub_end_str}" if sub_start_str != sub
