import csv
import os
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from dotenv import load_dotenv

import requests

BASE_URL = "https://apis.data.go.kr/1360000/AsosHourlyInfoService/getWthrDataList"

STATION_ID = 143  # ASOS 대구
START_DATE = date(2026, 1, 1)
END_DATE = date(2026, 7, 31)  # the API only has data up to yesterday
FIRST_HOUR, LAST_HOUR = 5, 23  # metro service hours, same as the other files in data/raw/asos

ROOT = Path(__file__).resolve().parents[2]  # src/data/ -> project root
OUTPUT_PATH = ROOT / "data" / "raw" / "asos" / f"daegu_weather_{START_DATE:%Y-%m}_{END_DATE:%Y-%m}.csv"

# API field -> our column name, same layout as the existing daegu_weather_*.csv files
FIELDS = {
    "rn": "rain_mm",
    "ta": "temp_c",
    "hm": "humidity_pct",
    "ps": "sea_level_pressure_hpa",
    "lcsCh": "min_cloud_base_m",
    "ws": "wind_speed_ms",
}

ROWS_PER_PAGE = 999
REQUEST_DELAY_SEC = 0.2
MAX_ATTEMPTS = 3
RETRY_DELAY_SEC = 5

def month_chunks(start, end):
    # One request per month, a month is at most 744 hourly rows
    while start <= end:
        next_month = (start.replace(day=1) + timedelta(days=32)).replace(day=1)
        chunk_end = min(next_month - timedelta(days=1), end)
        yield start, chunk_end
        start = next_month

def fetch_range(service_key, start, end):
    rows = []
    page = 1
    while True:
        params = {
            "serviceKey": service_key,
            "dataCd": "ASOS",
            "dateCd": "HR",
            "startDt": f"{start:%Y%m%d}",
            "startHh": "00",
            "endDt": f"{end:%Y%m%d}",
            "endHh": "23",
            "stnIds": str(STATION_ID),
            "pageNo": str(page),
            "numOfRows": str(ROWS_PER_PAGE),
            "dataType": "JSON",
        }
        resp = requests.get(BASE_URL, params=params, timeout=30)
        resp.raise_for_status()

        try:
            data = resp.json()
        except ValueError:
            # The API sometimes returns XML error bodies (e.g. bad key)
            raise RuntimeError(f"Non-JSON response for {start}..{end}. Raw body:\n{resp.text[:500]}")

        header = data.get("response", {}).get("header", {})
        if header.get("resultCode") not in ("00", 0, "0"):
            raise RuntimeError(f"API error for {start}..{end}: {header.get('resultCode')} {header.get('resultMsg')}")

        body = data["response"]["body"]
        items = body.get("items", {}).get("item", [])
        if isinstance(items, dict):
            # A single item comes back as a dict rather than a list of one
            items = [items]

        for item in items:
            day, hour = item["tm"].split(" ")  # e.g. "2026-01-01 05:00"
            hour = int(hour[:2])
            if FIRST_HOUR <= hour <= LAST_HOUR:
                # Empty strings stay empty: no rain / no cloud base, like in the existing files
                rows.append({"date": day, "hour": f"{hour:02d}", **{col: item.get(f, "") for f, col in FIELDS.items()}})

        if page * ROWS_PER_PAGE >= int(body.get("totalCount", 0)):
            return rows
        page += 1
        time.sleep(REQUEST_DELAY_SEC)


def main():
    load_dotenv(ROOT / ".env")
    service_key = os.environ.get("DATA_GO_KR_SERVICE_KEY")
    if not service_key:
        sys.exit("Key missing")

    all_rows = []
    for start, end in month_chunks(START_DATE, END_DATE):
        print(f"Fetching {start}..{end} ...", end=" ")
        # data.go.kr times out now and then, so retry before giving up on the month
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                rows = fetch_range(service_key, start, end)
                break
            except Exception as e:
                print(f"attempt {attempt} failed ({e}) ...", end=" ")
                time.sleep(RETRY_DELAY_SEC)
        else:
            # A missing month would silently become a gap in the CSV, so stop instead
            sys.exit(f"\nGave up on {start}..{end}, nothing written. Run the script again.")
        print(f"{len(rows)} hour(s)")
        all_rows.extend(rows)
        time.sleep(REQUEST_DELAY_SEC)

    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "hour"] + list(FIELDS.values()))
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"\nWrote {len(all_rows)} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
