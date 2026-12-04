import requests

WEBAPP_URL = "https://script.google.com/macros/s/AKfycbygH_NsDuyxzbFmGHI_ecL1sQmRjr1ThL94fgWuT2lyCifcd5SOQrRKKQ7ZmoP69QXpPg/exec"

payload = {
    "items": [
        {
            "code": "TEST01",
            "name": "連線測試",
            "sub_period": "測試期間",
            "price_str": "10",
        }
    ]
}

resp = requests.post(WEBAPP_URL, json=payload, timeout=20)
print("HTTP 狀態碼:", resp.status_code)
print("Content-Type:", resp.headers.get("Content-Type", ""))
print("回傳內容:", resp.text[:500])
print("實際送出網址:", WEBAPP_URL)
print("最終回應網址:", resp.url)
print("是否導向登入頁:", "accounts.google.com" in resp.text or "ServiceLogin" in resp.text)
