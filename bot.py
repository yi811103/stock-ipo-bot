import datetime
import json
import os
import re
import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
STATE_FILE = "notified.json"

# 設為 True 時，只推播「抽籤日尚未過期（含當天）」的項目；若想看全部抓到的可改 False
ONLY_UPCOMING_DRAW = True
# 單次最多推播幾筆，避免一次刷太多則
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
    """將 '115/12/03' 或 '115.12.03' 轉成西元 date"""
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


def parse_row(source_name: str, cols: list[str]) -> dict | None:
    """從拆開的欄位清單中擷取代號、名稱、日期、承銷價、券商"""
    cleaned = [re.sub(r"\s+", " ", str(c)).strip() for c in cols if str(c).strip()]
    if not cleaned:
        return None

    # 找股票代號（4碼數字，可帶英文字母如 2881A）
    code = ""
    code_idx = -1
    for idx, val in enumerate(cleaned):
        if re.fullmatch(r"\d{4}[A-Z]?", val):
            code = val
            code_idx = idx
            break
    if not code:
        return None

    # 股票名稱通常就在代號前或後一欄
    name = ""
    if code_idx - 1 >= 0 and not re.fullmatch(r"[\d,./-]+", cleaned[code_idx - 1]):
        name = cleaned[code_idx - 1]
    elif code_idx + 1 < len(cleaned) and not re.fullmatch(r"[\d,./-]+", cleaned[code_idx + 1]):
        name = cleaned[code_idx + 1]

    # 擷取所有民國日期
    dates = [c for c in cleaned if re.fullmatch(r"\d{2,3}[./-]\d{1,2}[./-]\d{1,2}", c)]
    draw_date_str = dates[-1] if dates else "未標示"
    draw_date_obj = roc_to_date(draw_date_str) if dates else None

    # 申購區間（若有兩組以上日期，取倒數第二、三組或前段日期組合）
    if len(dates) >= 3:
        sub_period = f"{dates[-3]} ~ {dates[-2]}"
    elif len(dates) == 2:
        sub_period = f"{dates[0]} ~ {dates[1]}"
    else:
        sub_period = "詳公告"

    # 承銷價：通常出現在抽籤日前後、數值合理（例如 5 ~ 3000 之間，排除明顯是股數或金額的大數字）
    price = "未標示"
    draw_idx = cleaned.index(draw_date_str) if draw_date_str in cleaned else len(cleaned)
    search_window = cleaned[max(0, draw_idx - 4) : min(len(cleaned), draw_idx + 2)]
    for val in search_window:
        num_str = val.replace(",", "")
        if re.fullmatch(r"\d+(?:\.\d+)?", num_str):
            num_val = float(num_str)
            if 1 <= num_val <= 5000:
                price = val
                break

    # 主辦券商：通常在抽籤日附近的中文字串
    broker = ""
    for val in cleaned[max(0, draw_idx - 2) : min(len(cleaned), draw_idx + 4)]:
        if re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9證券投顧]{2,12}", val) and not re.search(
            r"\d{4}", val
        ):
            broker = val
            break

    # 類別（如 上市增資、初次上市）
    category = next((c for c in cleaned if "上市" in c or "上櫃" in c or "申購" in c), "")

    # 唯一鍵用代號＋抽籤日＋承銷價，避免同一檔不同階段重複推播
    unique_id = f"{source_name}-{code}-{draw_date_str}-{price}"

    return {
        "id": unique_id,
        "market": source_name,
        "code": code,
        "name": name or "未知標的",
        "category": category,
        "sub_period": sub_period,
        "draw_date": draw_date_str,
        "draw_date_obj": draw_date_obj,
        "price": price,
        "broker": broker or "未標示",
    }


def fetch_ipos() -> tuple[list[dict], list[str]]:
    items: list[dict] = []
    logs: list[str] = []
    today_taipei = (datetime.datetime.utcnow() + datetime.timedelta(hours=8)).date()

    for name, url in CUSTOM_SOURCES:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            raw_text = resp.content.decode("utf-8", errors="replace").strip()
            logs.append(f"[{name}] HTTP {resp.status_code} | len={len(raw_text)}")
            if resp.status_code != 200 or not raw_text:
                continue

            data = json.loads(raw_text)
            rows = data if isinstance(data, list) else data.get("data", [])

            for row in rows:
                cols = (
                    list(row.values())
                    if isinstance(row, dict)
                    else row
                    if isinstance(row, list)
                    else [str(row)]
                )
                parsed = parse_row(name, cols)
                if not parsed:
                    continue

                if ONLY_UPCOMING_DRAW and parsed["draw_date_obj"] is not None:
                    if parsed["draw_date_obj"] < today_taipei:
                        continue

                items.append(parsed)

        except Exception as exc:
            logs.append(f"[{name}] 錯誤: {type(exc).__name__}: {exc}")

    return items, logs


def format_message(item: dict) -> str:
    title_extra = f"（{item['category']}）" if item["category"] else ""
    return (
        f"📌 台股公開申購提醒{title_extra}\n"
        f"股票：{item['code']} {item['name']}\n"
        f"承銷價：{item['price']} 元\n"
        f"申購日：{item['sub_period']}\n"
        f"抽籤日：{item['draw_date']}\n"
        f"券商：{item['broker']}"
    )


def main() -> None:
    notified = load_notified()
    ipos, logs = fetch_ipos()
    print("\n".join(logs))
    print(f"符合條件資料：{len(ipos)} 筆")

    new_items = [x for x in ipos if x["id"] not in notified]
    print(f"未通知新資料：{len(new_items)} 筆")

    if not new_items:
        return

    for item in new_items[:MAX_NOTIFY_PER_RUN]:
        send_msg(format_message(item))
        notified.add(item["id"])

    for item in new_items[MAX_NOTIFY_PER_RUN:]:
        notified.add(item["id"])

    save_notified(notified)
    print(f"已推播 {min(len(new_items), MAX_NOTIFY_PER_RUN)} 筆")


if __name__ == "__main__":
    main()
