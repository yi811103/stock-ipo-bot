import json
import os
import requests

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
STATE_FILE = "notified.json"


def load_notified() -> set[str]:
    if not os.path.exists(STATE_FILE):
        return set()
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return set(json.load(f))


def save_notified(data: set[str]) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(data), f, ensure_ascii=False, indent=2)


def get_test_ipos() -> list[dict]:
    # 測試用假資料，確認推播成功後，下一步會換成真實的抽籤資料
    return [
        {
            "id": "test-2330-001",
            "title": "2330 測試股票抽籤",
            "price": "100 元",
            "period": "2026/12/05 ~ 2026/12/09",
        }
    ]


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
    items = get_test_ipos()
    new_items = [x for x in items if x["id"] not in notified]

    if not new_items:
        print("沒有新的抽籤股票")
        return

    for item in new_items:
        msg = (
            f"📢 抽籤提醒：{item['title']}\n"
            f"承銷價：{item['price']}\n"
            f"申購期間：{item['period']}"
        )
        send_msg(msg)
        notified.add(item["id"])

    save_notified(notified)
    print("推播完成")


if __name__ == "__main__":
    main()
