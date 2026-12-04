import datetime
import json
import os
import re
import requests

print("[BOOT] bot.py started", flush=True)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
FORCE_NOTIFY = os.environ.get("FORCE_NOTIFY", "").strip().lower() in ("1", "true", "yes")
STATE_FILE = "notified.json"
MAX_CHECK_ROWS = 20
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
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if not content:
                return set()
            data = json.loads(content)
            return set(data) if isinstance(data, list) else set()
    except Exception as exc:
        print(f"[WARN] 讀取 {STATE_FILE} 失敗，改以空紀錄啟動: {exc}", flush=True)
        return set()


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


def extract_short_tag(cols: list[str]) -> str:
    """從欄位中萃取簡短申購標籤（如 初上市、初上櫃、增資）"""
    joined = " ".join(str(c) for c in cols)
    for tag in ("初上市", "初上櫃", "上市增資", "上櫃增資", "現金增資", "增資", "申購"):
        if tag in joined:
            return tag
    return ""


def _parse_float_price(raw_val: object) -> float | None:
    if raw_val is None:
        return None
    s = str(raw_val).replace(",", "").strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", s):
        val = float(s)
        if 0.1 <= val <= 10000:
            return val
    return None


def _query_twse_stock_day(stock_code: str) -> tuple[float | None, str, str]:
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
                trade_date = str(last_row[0]).strip() if len(last_row) > 0 else ""
                for idx in (6, 7, 5):
                    if idx < len(last_row):
                        price = _parse_float_price(last_row[idx])
                        if price is not None:
                            return price, trade_date, "上市收盤"
    except Exception as exc:
        print(f"[CLOSE-TWSE {stock_code}] {exc}", flush=True)
    return None, "", ""


def _query_twse_all(stock_code: str) -> tuple[float | None, str, str]:
    try:
        resp = requests.get(
            "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
            headers=HEADERS,
            timeout=15,
        )
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list):
                for r in rows:
                    if str(r.get("Code", "")).strip() == stock_code:
                        price = _parse_float_price(r.get("ClosingPrice"))
                        trade_date = str(r.get("Date", "")).strip()
                        if price is not None:
                            return price, trade_date, "上市收盤"
    except Exception as exc:
        print(f"[CLOSE-TWSE-ALL {stock_code}] {exc}", flush=True)
    return None, "", ""


def _query_tpex_mainboard(stock_code: str) -> tuple[float | None, str, str]:
    try:
        resp = requests.get(
            "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
            headers=HEADERS,
            timeout=15,
        )
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list):
                for r in rows:
                    if str(r.get("SecuritiesCompanyCode", "")).strip() == stock_code:
                        price = _parse_float_price(r.get("Close"))
                        trade_date = str(r.get("Date", "")).strip()
                        if price is not None:
                            return price, trade_date, "上櫃收盤"
    except Exception as exc:
        print(f"[CLOSE-TPEX {stock_code}] {exc}", flush=True)
    return None, "", ""


def _query_tpex_emerging(stock_code: str) -> tuple[float | None, str, str]:
    """興櫃規則：跌看 BuyingPrice（買價），漲看 SellingPrice（賣價），缺值退回 LatestPrice / Average"""
    try:
        resp = requests.get(
            "https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics",
            headers=HEADERS,
            timeout=15,
        )
        if resp.status_code == 200:
            rows = resp.json()
            if isinstance(rows, list):
                for r in rows:
                    if str(r.get("SecuritiesCompanyCode", "")).strip() == stock_code:
                        trade_date = str(r.get("Date", "")).strip()
                        latest = _parse_float_price(r.get("LatestPrice"))
                        avg = _parse_float_price(r.get("Average"))
                        prev_avg = _parse_float_price(r.get("PreviousAveragePrice"))
                        buy_p = _parse_float_price(r.get("BuyingPrice"))
                        sell_p = _parse_float_price(r.get("SellingPrice"))

                        ref_now = latest if latest is not None else avg
                        base_ref = prev_avg if prev_avg is not None else avg

                        if ref_now is not None and base_ref is not None:
                            if ref_now < base_ref:
                                candidates = [("BuyingPrice", buy_p), ("SellingPrice", sell_p), ("LatestPrice", latest), ("Average", avg)]
                            elif ref_now > base_ref:
                                candidates = [("SellingPrice", sell_p), ("BuyingPrice", buy_p), ("LatestPrice", latest), ("Average", avg)]
                            else:
                                candidates = [("LatestPrice", latest), ("Average", avg), ("BuyingPrice", buy_p), ("SellingPrice", sell_p)]
                        else:
                            candidates = [("LatestPrice", latest), ("Average", avg), ("BuyingPrice", buy_p), ("SellingPrice", sell_p)]

                        for field_name, val in candidates:
                            if val is not None:
                                return val, trade_date, f"興櫃-{field_name}"
    except Exception as exc:
        print(f"[CLOSE-EMERGING {stock_code}] {exc}", flush=True)
    return None, "", ""


def fetch_latest_close_info(code: str, tag: str = "") -> tuple[float | None, str, str]:
    """依申購類別調整查價順序：回傳 (價格, 日期, 來源標籤)"""
    stock_code = re.sub(r"[A-Za-z]+$", "", code).strip()
    if not stock_code:
        return None, "", ""

    if tag == "初上櫃":
        order = [_query_tpex_mainboard, _query_tpex_emerging, _query_twse_all, _query_twse_stock_day]
    elif tag == "初上市":
        order = [_query_twse_stock_day, _query_twse_all, _query_tpex_emerging, _query_tpex_mainboard]
    else:
        order = [_query_twse_stock_day, _query_twse_all, _query_tpex_mainboard, _query_tpex_emerging]

    for fn in order:
        price, trade_date, src_label = fn(stock_code)
        if price is not None:
            print(
                f"[CLOSE] {stock_code} -> {price:g} (來源: {src_label}, 日期: {trade_date or '未標示'})",
                flush=True,
            )
            return price, trade_date, src_label

    print(f"[NO-CLOSE] {stock_code}（上市/上櫃/興櫃皆查無資料）", flush=True)
    return None, "", ""


def parse_row(source_name: str, cols: list[str], today_taipei: datetime.date) -> dict | None:
    cleaned = [re.sub(r"\s+", " ", str(c)).strip() for c in cols if str(c).strip()]
    if not cleaned:
        return None

    code = ""
    code_idx = -1
    for idx, val in enumerate(cleaned):
        if re.fullmatch(r"\d{4}[A-Z]?", val):
            code = val
            code_idx = idx
            break
    if not code:
        return None

    name = ""
    if code_idx - 1 >= 0 and not re.fullmatch(r"[\d,./-]+", cleaned[code_idx - 1]):
        name = cleaned[code_idx - 1]
    elif code_idx + 1 < len(cleaned) and not re.fullmatch(r"[\d,./-]+", cleaned[code_idx + 1]):
        name = cleaned[code_idx + 1]

    date_strs = [c for c in cleaned if re.fullmatch(r"\d{2,3}[./-]\d{1,2}[./-]\d{1,2}", c)]
    valid_dates = [(s, d) for s, d in ((s, roc_to_date(s)) for s in date_strs) if d is not None]

    sub_start_str, sub_end_str, sub_end_obj = "未標示", "未標示", None
    if len(valid_dates) >= 3:
        sub_start_str = valid_dates[-3][0]
        sub_end_str, sub_end_obj = valid_dates[-2]
    elif len(valid_dates) == 2:
        sub_start_str = valid_dates[0][0]
        sub_end_str, sub_end_obj = valid_dates[1]
    elif len(valid_dates) == 1:
        sub_start_str = valid_dates[0][0]
        sub_end_str, sub_end_obj = valid_dates[0]

    if sub_end_obj is not None and sub_end_obj < today_taipei:
        print(
            f"[SKIP-EXPIRED] {code} {name} | 申購日:{sub_start_str}~{sub_end_str} < 今天:{today_taipei}",
            flush=True,
        )
        return None

    sub_period = f"{sub_start_str} ~ {sub_end_str}" if sub_start_str != sub_end_str else sub_start_str

    price_val = None
    price_str = "未標示"
    draw_str = valid_dates[-1][0] if valid_dates else ""
    draw_idx = cleaned.index(draw_str) if draw_str in cleaned else len(cleaned)

    for val in cleaned[max(0, draw_idx - 5) : min(len(cleaned), draw_idx + 2)]:
        num_str = val.replace(",", "")
        if re.fullmatch(r"\d+(?:\.\d+)?", num_str):
            num = float(num_str)
            if 5 <= num <= 3000 and ("." in num_str or val != cleaned[0]):
                price_val = num
                price_str = val
                break

    tag = extract_short_tag(cleaned)
    unique_id = f"{source_name}-{code}-{sub_period}-{price_str}"

    return {
        "id": unique_id,
        "market": source_name,
        "code": code,
        "name": name or "未知標的",
        "tag": tag,
        "sub_period": sub_period,
        "price_str": price_str,
        "price_val": price_val,
    }


def fetch_ipos() -> list[dict]:
    items = []
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    today_taipei = datetime.datetime.now(tz_tw).date()
    print(f"[INFO] 台北今日日期: {today_taipei}", flush=True)

    for name, url in CUSTOM_SOURCES:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        raw_text = resp.content.decode("utf-8", errors="replace").strip()
        print(f"[{name}] HTTP {resp.status_code} | len={len(raw_text)}", flush=True)
        if resp.status_code != 200 or not raw_text:
            continue

        data = json.loads(raw_text)
        all_rows = data if isinstance(data, list) else data.get("data", [])
        rows = all_rows[:MAX_CHECK_ROWS]
        print(f"[{name}] 取最新 {len(rows)} 筆判斷", flush=True)

        for row in rows:
            if isinstance(row, dict):
                cols = list(row.values())
            elif isinstance(row, list):
                cols = row
            else:
                cols = [str(row)]

            parsed = parse_row(name, cols, today_taipei)
            if parsed:
                close_price, close_date, src_label = fetch_latest_close_info(
                    parsed["code"],
                    parsed.get("tag", ""),
                )
                parsed["close_price"] = close_price
                parsed["close_date"] = close_date
                parsed["price_source"] = src_label
                items.append(parsed)

    return items


def format_message(item: dict) -> str:
    tag_str = f"（{item['tag']}）" if item.get("tag") else ""
    close_price = item.get("close_price")
    src_label = item.get("price_source", "")
    close_date = item.get("close_date", "").strip()

    if close_price is not None:
        label_prefix = "今日收盤" if src_label == "上市收盤" else f"{src_label}參考"
        close_line = f"{label_prefix}：{close_price:g} 元"
        extra_parts = []
        if item["price_val"] is not None and item["price_val"] > 0:
            diff = close_price - item["price_val"]
            pct = (diff / item["price_val"]) * 100
            sign = "+" if diff >= 0 else ""
            extra_parts.append(f"價差 {sign}{diff:.2f} 元 / {sign}{pct:.1f}%")
        if close_date:
            extra_parts.append(close_date)
        if extra_parts:
            close_line += f"（{' / '.join(extra_parts)}）"
    else:
        close_line = "今日收盤：查無資料"

    return (
        f"📌 {item['code']} {item['name']}{tag_str}\n"
        f"申購日：{item['sub_period']}\n"
        f"承銷價：{item['price_str']} 元\n"
        f"{close_line}"
    )


def main() -> None:
    notified = load_notified()
    ipos = fetch_ipos()
    new_items = ipos if FORCE_NOTIFY else [x for x in ipos if x["id"] not in notified]
    print(
        f"[RESULT] 符合期間: {len(ipos)} 筆 | 待推播: {len(new_items)} 筆 | FORCE_NOTIFY={FORCE_NOTIFY}",
        flush=True,
    )

    for item in new_items[:MAX_NOTIFY_PER_RUN]:
        send_msg(format_message(item))
        notified.add(item["id"])

    for item in new_items[MAX_NOTIFY_PER_RUN:]:
        notified.add(item["id"])

    save_notified(notified)


if __name__ == "__main__":
    main()
