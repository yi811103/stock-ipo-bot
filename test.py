import os
import requests

DEFAULT_WEBAPP_URL = (
    "https://script.google.com/macros/s/"
    "AKfycbyNQXiAoZNTP2FINdQEIzpfgGx_maUSFT79WLGgc_RyeOwfiRVu38hhwbGy-tGYpE7OSA/exec"
)


def push_ipo_items(items: list[dict], webapp_url: str | None = None) -> dict:
    url = (webapp_url or os.environ.get("GSHEET_WEBAPP_URL") or DEFAULT_WEBAPP_URL).strip()
    if not url:
        raise ValueError("未設定 GSHEET_WEBAPP_URL")

    # 清洗欄位並過濾缺代號的無效列
    cleaned = []
    for row in items or []:
        code = str(row.get("code", "")).strip()
        if not code:
            continue
        cleaned.append({
            "code": code,
            "name": str(row.get("name", "")).strip(),
            "sub_period": str(row.get("sub_period", "")).strip(),
            "price_str": str(row.get("price_str", "")).strip(),
        })

    if not cleaned:
        return {"ok": True, "added": 0, "skipped": 0, "totalReceived": 0, "message": "無有效申購資料可推送"}

    resp = requests.post(url, json={"items": cleaned}, timeout=30)
    resp.raise_for_status()

    content_type = resp.headers.get("Content-Type", "")
    if "application/json" not in content_type:
        raise RuntimeError(f"非 JSON 回應（{content_type}）：{resp.text[:300]}")

    data = resp.json()
    if not data.get("ok"):
        raise RuntimeError(f"Apps Script 回傳失敗：{data}")

    return data


if __name__ == "__main__":
    # 替換成你實際爬蟲／解析出來的申購清單
    real_items = [
        {
            "code": "6239",
            "name": "範例股票名稱",
            "sub_period": "2026/12/07 ~ 2026/12/09",
            "price_str": "50.0",
        }
    ]
    result = push_ipo_items(real_items)
    print("推送結果:", result)
