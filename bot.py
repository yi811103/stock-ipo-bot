import json
import os
import re
import requests
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
STATE_FILE = "notified.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


def load_notified() -> set[str]:
    if not os.path.exists(STATE_FILE):
        return set()
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_notified(data: set[str]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(data), f, ensure_ascii=False, indent=2)


def fetch_twse_ipos() -> list[dict]:
    """
    抓取證交所（TWSE）公開申購公告列表
    """
    url = "https://www.twse.com.tw/rwd/zh/announcement/publicSubscription"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()

    # 證交所 RWD 頁面有時回傳 JSON，有時回傳 HTML，分流處理
    content_type = resp.headers.get("Content-Type", "")
    items: list[dict] = []

    if "application/json" in content_type:
        data = resp.json()
        rows = data.get("data", [])
        for row in rows:
            text_row = " | ".join(str(c).strip() for c in row)
            code_match = re.search(r"\b(\d{4}[A-Z0-9]*)\b", text_row)
            code = code_match.group(1) if code_match else ""
            unique_id = f"TWSE-{text_row}"
            items.append(
                {
                    "id": unique_id,
                    "market": "上市",
                    "code": code,
                    "summary": text_row,
                }
            )
    else:
        soup = BeautifulSoup(resp.text, "html.parser")
        for tr in soup.select("table tr"):
            cols = [td.get_text(" ", strip=True) for td in tr.select("th, td")]
            if len(cols) < 3:
                continue
            row_str = " | ".join(cols)
            code_match = re.search(r"\b(\d{4}[A-Z0-9]*)\b", row_str)
            if not code_match:
                continue
            code = code_match.group(1)
            items.append(
                {
                    "id": f"TWSE-{row_str}",
                    "market": "上市",
                    "code": code,
                    "summary": row_str,
                }
            )

    return items


def send_msg(text: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    res = requests.post(
        url,
        json={"chat_id": CHAT_ID, "text": text},
        timeout=15,
    )
    res.raise_for_status()


def main() -> None:
    notified = load_notified()
    ipos = fetch_twse_ipos()
    print(f"共抓到 {len(ipos)} 筆申購資料")

    new_items = [x for x in ipos if x["id"] not in notified]
    if not new_items:
        print("沒有新的抽籤股票")
        return

    for item in new_items:
        msg = (
            f"📢 新的台股申購／抽籤提醒（{item['market']}）\n"
            f"代號：{item['code'] or '詳見明細'}\n"
            f"資訊：{item['summary']}"
        )
        send_msg(msg)
        notified.add(item["id"])

    save_notified(notified)
    print(f"已推播 {len(new_items)} 筆新資料")


if __name__ == "__main__":
    main()
