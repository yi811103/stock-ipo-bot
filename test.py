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

for row in rows if isinstance(rows, list) else []:
    if not isinstance(row, dict):
        continue
    code = str(row.get("SecuritiesCompanyCode", "")).strip()
    if code in TARGETS:
        print(f"=== {code} {row.get('CompanyName', '')} ({row.get('Date')} {row.get('Time')}) ===")
        for k in (
            "LatestPrice",
            "Average",
            "PreviousAveragePrice",
            "BuyingPrice",
            "SellingPrice",
            "Highest",
            "Lowest",
        ):
            print(f"  {k}: {row.get(k)}")
