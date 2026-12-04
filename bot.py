import json
import os
import re
import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
STATE_FILE = "notified.json"
DEBUG_ALWAYS_REPORT = False  # 設為 True 可在無新資料時也發一則狀態訊息

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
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


def fetch_from_endpoints() -> tuple[list[dict], list[str]]:
    endpoints = [
        ("TWSE-OpenAPI", "https://openapi.twse.com.tw/v1/announcement/publicInfo"),
        ("TWSE-RWD", "https://www.twse.com.tw/rwd/zh/announcement/public?response=json"),
        ("TPEx-OpenAPI", "https://www.tpex.org.tw/openapi/v1/tpex_ipo_subscription"),
    ]

    items: list[dict] = []
    logs: list[str] = []

    for source_name, url in endpoints:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            raw_text = resp.content.decode("utf-8", errors="replace")
            logs.append(f"[{source_name}] HTTP {resp.status_code} | len={len(raw_text)}")

            if resp.status_code != 200:
                continue

            data = json.loads(raw_text)
            rows = data if isinstance(data, list) else data.get("data", [])
            logs.append(f"[{source_name}] rows={len(rows)}")

            for row in rows:
                if isinstance(row, dict):
                    row_str = " | ".join(f"{k}:{v}" for k, v in row.items() if v)
                elif isinstance(row, list):
                    row_str = " | ".join(str(c).strip() for c in row if str(c).strip())
                else:
                    row_str = str(row).strip()

                if not row_str:
                    continue

                code_match = re.search(r"\b(\d{4}[A-Z0-9]*)\b", row_str)
                code = code_match.group(1) if code_match else "申購"
                items.append(
                    {
                        "id": f"{source_name}-{row_str}",
                        "market": source_name,
                        "code": code,
                        "summary": row_str,
                    }
                )
        except Exception as exc:
            logs.append(f"[{source_name}] 錯誤: {type(exc).__name__}: {exc}")

    return items, logs


def main() -> None:
    notified = load_notified()
    ipos, logs = fetch_from_endpoints()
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
