import csv
import os
import sys
import time
from datetime import date
from pathlib import Path
from dotenv import load_dotenv

import requests

BASE_URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo"

# Inclusive month range: 2023-01 through 2026-07
START_YEAR, START_MONTH = 2023, 1
END_YEAR, END_MONTH = 2026, 7

# Relative to this file, so the script works from any working directory
ROOT = Path(__file__).resolve().parents[2]  # src/data/ -> project root
OUTPUT_PATH = ROOT / "data" / "raw" / "holidays" / f"korea_public_holidays_{START_YEAR}-{START_MONTH:02d}_{END_YEAR}-{END_MONTH:02d}.csv"

REQUEST_DELAY_SEC = 0.2

def month_range(start_year, start_month, end_year, end_month):
    y, m = start_year, start_month
    while (y, m) <= (end_year, end_month):
        yield y, m
        m += 1
        if m > 12:
            m = 1
            y += 1

def fetch_month(service_key, year, month):
    params = {
        "serviceKey": service_key,
        "solYear": str(year),
        "solMonth": f"{month:02d}",
        "numOfRows": "30",
        "_type": "json",
    }
    resp = requests.get(BASE_URL, params=params, timeout=15)
    resp.raise_for_status()

    try:
        data = resp.json()
    except ValueError:
        # The API sometimes returns XML error bodies (e.g. bad key) even
        # when _type=json was requested. Surface the raw text so it's
        # obvious what went wrong instead of a cryptic JSON parse error.
        raise RuntimeError(
            f"Non-JSON response for {year}-{month:02d}. Raw body:\n{resp.text[:500]}"
        )

    header = data.get("response", {}).get("header", {})
    result_code = header.get("resultCode")
    if result_code not in ("00", 0, "0"):
        raise RuntimeError(
            f"API error for {year}-{month:02d}: "
            f"{header.get('resultCode')} {header.get('resultMsg')}"
        )

    body = data.get("response", {}).get("body", {})
    total_count = int(body.get("totalCount", 0))
    if total_count == 0:
        return []  # no rest days that month

    items = body.get("items", {}).get("item", [])
    if isinstance(items, dict):
        # A single item comes back as a dict rather than a list of one
        items = [items]

    rows = []
    for item in items:
        locdate = str(item.get("locdate"))  # e.g. "20230101"
        d = date(int(locdate[0:4]), int(locdate[4:6]), int(locdate[6:8]))
        rows.append(
            {
                "date": d.isoformat(),
                "day_of_week": d.strftime("%A"),
                "holiday_name": item.get("dateName", ""),
                "is_holiday": item.get("isHoliday", ""),
            }
        )
    return rows


def main():
    load_dotenv()
    service_key = os.environ.get("DATA_GO_KR_SERVICE_KEY")
    if not service_key:
        sys.exit(
            "Key missing"
        )

    all_rows = []
    for year, month in month_range(START_YEAR, START_MONTH, END_YEAR, END_MONTH):
        print(f"Fetching {year}-{month:02d} ...", end=" ")
        try:
            rows = fetch_month(service_key, year, month)
        except Exception as e:
            print(f"FAILED: {e}")
            continue
        print(f"{len(rows)} rest day(s)")
        all_rows.extend(rows)
        time.sleep(REQUEST_DELAY_SEC)

    all_rows.sort(key=lambda r: r["date"])

    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f, fieldnames=["date", "day_of_week", "holiday_name", "is_holiday"]
        )
        writer.writeheader()
        writer.writerows(all_rows)

    print(f"\nWrote {len(all_rows)} rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
