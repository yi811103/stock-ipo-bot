import requests

WEBAPP_URL = "https://script.google.com/macros/s/AKfycbz7gGA5XoV1BXPIQ_jAsYul4vZa1mu336PieBqt9jsqyYB9fbt1xj9E9mKTmPSyX4Bu/exec"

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
