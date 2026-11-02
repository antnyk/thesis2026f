import json
from pathlib import Path

import requests

# OpenStreetMap's Overpass API, no key or registration needed.
# The data is ODbL licensed: credit "© OpenStreetMap contributors" wherever the coordinates are shown
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
# Every railway station in a box around Daegu, the Daegu metro ones are picked out in build_backend_data.py
QUERY = """
[out:json][timeout:60];
nwr["railway"="station"](35.75,128.40,36.00,128.85);
out center tags;
"""
# Overpass asks clients to identify themselves, requests without a User-Agent get 406 Not Acceptable
HEADERS = {"User-Agent": "oppari-thesis-station-coordinates/1.0"}

ROOT = Path(__file__).resolve().parents[2]  # src/data/ -> project root
# Saved as is, so stations.csv can be rebuilt the same way even if OSM is edited later
OUTPUT_PATH = ROOT / "data" / "raw" / "stationReference" / "osm_daegu_stations.json"

def main():
    resp = requests.post(OVERPASS_URL, data={"data": QUERY}, headers=HEADERS, timeout=90)
    resp.raise_for_status()
    data = resp.json()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    print(f"Wrote {len(data['elements'])} stations to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
