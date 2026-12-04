import json
import os
import re
import requests
from bs4 import BeautifulSoup

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
STATE_FILE = "notified.json"
DEBUG_ALWAYS_REPORT = False

CUSTOM_SOURCES: list[tuple[str, str]] = [
    (
        "TWSE-PublicForm",
        "https://wwwc.twse.com.tw/rwd/zh/announcement/publicForm?response=json",
    ),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json,*/*;q=0.8",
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


def fetch_ipos() -> tuple[list[dict], list[str]]:
    sources = [
        ("TWSE-OpenAPI", "https://openapi.twse.com.tw/v1/announcement/publicInfo"),
        ("TWSE-RWD", "https://www.twse.com.tw/rwd/zh/announcement/public?response=json"),
        ("TPEx-IPO", "https://www.tpex.org.tw/openapi/v1/tpex_ipo_subscription"),
    ]

    items: list[dict] = []
    logs: list[str] = []

    for name, url in sources:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            raw_text = resp.content.decode("utf-8", errors="replace").strip()
            preview = re.sub(r"\s+", " ", raw_text[:250])
            logs.append(f"[{name}] HTTP {resp.status_code} | len={len(raw_text)} | preview={preview}")

            if resp.status_code != 200 or not raw_text:
                continue

            # 1. 嘗試解析 JSON
            try:
                data = json.loads(raw_text)
                rows = data if isinstance(data, list) else data.get("data", [])
                for row in rows:
                    row_str = (
                        " | ".join(f"{k}:{v}" for k, v in row.items() if v)
                        if isinstance(row, dict)
                        else " | ".join(str(c).strip() for c in row if str(c).strip())
                        if isinstance(row, list)
                        else str(row).strip()
                    )
                    code_match = re.search(r"\b(\d{4}[A-Z0-9]*)\b", row_str)
                    if code_match:
                        items.append(
                            {
                                "id": f"{name}-{row_str}",
                                "market": name,
                                "code": code_match.group(1),
                                "summary": row_str,
                            }
                        )
                continue
            except json.JSONDecodeError:
                pass

            # 2. 若非 JSON，改用 HTML 解析表格列
            soup = BeautifulSoup(raw_text, "html.parser")
            table_rows = 0
            for tr in soup.select("table tr"):
                cols = [td.get_text(" ", strip=True) for td in tr.select("th, td")]
                if len(cols) < 2:
                    continue
                row_str = " | ".join(cols)
                code_match = re.search(r"\b(\d{4}[A-Z0-9]*)\b", row_str)
                if code_match:
                    table_rows += 1
                    items.append(
                        {
                            "id": f"{name}-{row_str}",
                            "market": name,
                            "code": code_match.group(1),
                            "summary": row_str,
                        }
                    )
            logs.append(f"[{name}] HTML 符合代號列數={table_rows}")

        except Exception as exc:
            logs.append(f"[{name}] 錯誤: {type(exc).__name__}: {exc}")

    return items, logs


def main() -> None:
    notified = load_notified()
    ipos, logs = fetch_ipos()
    log_text = "\n".join(logs)
    print(log_text)
    print(f"總計抓到 {len(ipos)} 筆資料")

    new_items = [x for x in ipos if x["id"] not in notified]
    print(f"未通知新資料：{len(new_items)} 筆")

    if not new_items:
        if DEBUG_ALWAYS_REPORT:
            send_msg(f"ℹ️ 目前無新抽籤資料（總計 {len(ipos)} 筆）\n{log_text}")
        return

    for item in new_items[:10]:
        msg = (
            f"📢 公開申購提醒（{item['market']}）\n"
            f"代號：{item['code']}\n"
            f"明細：{item['summary'][:500]}"
        )
        send_msg(msg)
        notified.add(item["id"])

    for item in new_items[10:]:
        notified.add(item["id"])

    save_notified(notified)
    print(f"已推播 {min(len(new_items), 10)} 筆，共紀錄 {len(new_items)} 筆")


if __name__ == "__main__":
    main()
