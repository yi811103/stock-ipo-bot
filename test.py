import requests

WEBAPP_URL = "https://script.google.com/macros/s/AKfycbz7gGA5XoV1BXPIQ_jAsYul4vZa1mu336PieBqt9jsqyYB9fbt1xj9E9mKTmPSyX4Bu/exec"

payload = {
    "items": [
        {
            "id": "2330-115/12/08~115/12/10-72",
            "code": "2330",
            "name": "範例測試股",
            "tag": "初上市",
            "sub_period": "115/12/08 ~ 115/12/10",
            "price_str": "72",
        },
        {
            "id": "6239-115/12/09~115/12/11-45.5",
            "code": "6239",
            "name": "範例測試股二",
            "tag": "初上櫃",
            "sub_period": "115/12/09 ~ 115/12/11",
            "price_str": "45.5",
        },
    ]
}

resp = requests.post(WEBAPP_URL, json=payload, timeout=30)
resp.raise_for_status()
print("HTTP 狀態碼:", resp.status_code)
print("Apps Script 回應:", resp.json())
