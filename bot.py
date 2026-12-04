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


def send_msg(text: str) -> None:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    res = requests.post(
        url,
        json={"chat_id": CHAT_ID, "text": text[:4000]},
        timeout=15,
    )
    res.raise_for_status()


def fetch_twse_public() -> tuple[list[dict], str]:
    url = "https://www.twse.com.tw/zh/announcement/public.html"
    resp = requests.get(url, headers=HEADERS, timeout=20, verify=True)
    status_info = f"HTTP {resp.status_code} | len={len(resp.text)} | URL={resp.url}"

    soup = BeautifulSoup(resp.text, "html.parser")
    items: list[dict] = []

    # 1. 先嘗試抓表格列
    for tr in soup.select("table tr"):
        cols = [td.get_text(" ", strip=True) for td in tr.select("th, td")]
        if len(cols) < 2:
            continue
        row_str = " | ".join(cols)
        # 排除表頭或無效列
        if any(k in row_str for k in ["證券代號", "申購開始日", "抽籤日期"]):
            continue
        code_match = re.search(r"\b(\d{4}[A-Z0-9]*)\b", row_str)
        if code_match:
            code = code_match.group(1)
            items.append(
                {
                    "id": f"TWSE-{row_str}",
                    "market": "上市",
                    "code": code,
                    "summary": row_str,
                }
            )

    # 2. 若表格沒抓到，擷取頁面純文字前段做除錯參考
    plain_lines = [
        line.strip()
        for line in soup.get_text("\n").splitlines()
        if line.strip()
    ]
    sample_text = "\n".join(plain_lines[:25])
    return items, f"{status_info}\n\n[頁面片段]\n{sample_text}"


def main() -> None:
    notified = load_notified()
    ipos, debug_info = fetch_twse_public()
    print(f"共抓到 {len(ipos)} 筆申購資料")
    print(debug_info)

    if not ipos:
        # 抓到 0 筆時發送一次除錯資訊，方便判斷是空資料還是前端渲染
        send_msg(f"⚠️ 本次抓到 0 筆申購資料\n{debug_info}")
        return

    new_items = [x for x in ipos if x["id"] not in notified]
    if not new_items:
        print("沒有新的抽籤股票")
        return

    for item in new_items:
        msg = (
            f"📢 新的台股申購／抽籤提醒（{item['market']}）\n"
            f"代號：{item['code']}\n"
            f"資訊：{item['summary']}"
        )
        send_msg(msg)
        notified.add(item["id"])

    save_notified(notified)
    print(f"已推播 {len(new_items)} 筆新資料")


if __name__ == "__main__":
    main()
