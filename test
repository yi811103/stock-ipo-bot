import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
}

URLS = {
    "TPEx上櫃行情": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes",
    "TPEx上櫃日收盤": "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
    "TPEx興櫃統計": "https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics",
}

for name, url in URLS.items():
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        print(f"=== {name} | HTTP {r.status_code} | len={len(r.text)} ===")
        text = r.text.strip()
        if text.startswith("[") or text.startswith("{"):
            data = r.json()
            if isinstance(data, list) and data:
                print("第一筆 keys:", list(data[0].keys()))
                print("第一筆內容:", data[0])
            else:
                print("回傳非非空 list:", str(data)[:300])
        else:
            print("非 JSON:", text[:200])
    except Exception as e:
        print(f"{name} 錯誤:", e)
