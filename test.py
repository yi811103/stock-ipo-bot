import requests

WEBAPP_URL = "https://script.google.com/macros/s/AKfycbz7gGA5XoV1BXPIQ_jAsYul4vZa1mu336PieBqt9jsqyYB9fbt1xj9E9mKTmPSyX4Bu/exec"

# 用一筆明顯是測試的資料先探路（若不想寫進正式列，可用特殊代號如 TEST01，測完再刪掉那列）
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

try:
    resp = requests.post(WEBAPP_URL, json=payload, timeout=20)
    print("HTTP 狀態碼:", resp.status_code)
    print("Content-Type:", resp.headers.get("Content-Type", ""))
    print("回傳內容:", resp.text[:500])
except Exception as e:
    print("連線失敗:", repr(e))
