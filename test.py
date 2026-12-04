import requests

URL = "https://www.tpex.org.tw/openapi/v1/tpex_esb_latest_statistics"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json, text/plain, */*",
}
TARGETS = {"7843", "7801", "4565"}

resp = requests.get(URL, headers=HEADERS, timeout=15)
resp.raise_for_status()
rows = resp.json()

found = {}
for row in rows if isinstance(rows, list) else []:
    if not isinstance(row, dict):
        continue
    code = str(row.get("SecuritiesCompanyCode", "")).strip()
    if code in TARGETS:
        found[code] = row

for code in ("7843", "7801", "4565"):
    r = found.get(code)
    if not r:
        print(f"{code}: 未在 tpex_esb_latest_statistics 找到")
        continue
    print(
        f"{code} ({r.get('CompanyName', '')}) | "
        f"Date={r.get('Date')} Time={r.get('Time')} | "
        f"LatestPrice={r.get('LatestPrice')} | "
        f"Average={r.get('Average')} | "
        f"PreviousAveragePrice={r.get('PreviousAveragePrice')}"
    )
