"""Build the small static tables the backend API needs: stations.csv and usual.csv.

Run src/data/fetch_station_coords.py first, it downloads the station coordinates.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]  # src/processing/ -> project root
sys.path.append(str(ROOT / "src" / "processing"))
from metro_data import load_metro, clean_metro
from holiday_data import load_holidays, add_holiday_features

OSM_PATH = ROOT / "data" / "raw" / "stationReference" / "osm_daegu_stations.json"
OUTPUT_DIR = ROOT / "backend" / "app" / "data"

OPERATOR = "대구교통공사"
# The metro data still has the old names, OpenStreetMap the current ones
RENAMED = {"대공원": "수성알파시티", "어린이회관": "어린이세상"}

# "Usual" = an ordinary day over the latest 12 months of data, so it is the current normal level
USUAL_MONTHS = 12
# One-off events left out of "usual". Baseball stays in: home games are a normal part of 대공원's season
# and the model's predictions include them too, so leaving them out would make 대공원 look busier all season
EVENT_DAYS = {
    "2023-08-10": "Typhoon Khanun, whole network at 59 % of a normal day",
    "2025-02-08": "Rally at 동대구역, about 52,000 people",
    "2025-02-23": "Daegu Marathon, 대공원 / 대구스타디움",
    "2026-02-22": "Daegu Marathon, 대공원 / 대구스타디움",
}

def _base_name(name):
    # 반월당1 / 반월당2 -> 반월당, 동대구역 -> 동대구
    return name.rstrip("0123456789").removesuffix("역")

def load_osm_stations(path):
    with open(path, encoding="utf-8") as f:
        elements = json.load(f)["elements"]
    rows = []
    for e in elements:
        tags = e["tags"]
        if tags.get("operator") != OPERATOR:
            continue
        # Stations drawn as areas only have a center point
        lat, lon = (e["lat"], e["lon"]) if "lat" in e else (e["center"]["lat"], e["center"]["lon"])
        rows.append({
            "name": tags["name"].removesuffix("역"),
            # Current names for showing on the website (the metro data still has some old ones)
            "name_ko": tags.get("name:ko", tags["name"]),
            "name_en": tags.get("name:en", ""),
            # OSM's ref is our station_id / 10 (동대구역 1350 -> 135), 반월당 has both lines "130;230"
            "refs": [int(r) for r in tags.get("ref", "").split(";") if r.strip().isdigit()],
            # Line 3 is a monorail, that separates 명덕3 / 청라언덕3 from the line 1-2 stations of the same name
            "monorail": tags.get("station") == "monorail",
            "lat": lat,
            "lon": lon,
        })
    return rows

def build_stations(df, osm):
    latest = df.sort_values("datetime").groupby("station_id")["station_name"].last()
    rows = []
    for stationId, name in latest.items():
        line = stationId // 1000
        base = _base_name(name)
        # By number first, line 3 and 대구역 have no ref in OSM so those go by name
        match = [s for s in osm if stationId // 10 in s["refs"]]
        if not match:
            match = [s for s in osm if s["name"] == RENAMED.get(base, base) and s["monorail"] == (line == 3)]
        if len(match) != 1:
            raise ValueError(f"{stationId} {name}: {len(match)} matches in OpenStreetMap, add it to RENAMED or check the data")
        m = match[0]
        # station_id is the key everywhere (model, usual.csv, API), the names are only labels
        rows.append({"station_id": stationId, "station_name": name, "name_ko": m["name_ko"], "name_en": m["name_en"],
                     "line": line, "lat": round(m["lat"], 6), "lon": round(m["lon"], 6)})
    return pd.DataFrame(rows)

def build_usual(df):
    end = df["datetime"].max().normalize() + pd.Timedelta(days=1)
    start = end - pd.DateOffset(months=USUAL_MONTHS)
    day = df["datetime"].dt.normalize()
    ordinary = ((df["datetime"] >= start) & ~df["is_holiday"]
                & ~day.isin(pd.to_datetime(list(EVENT_DAYS))))
    part = df[ordinary]
    # Mean, like the model's predictions, so prediction / usual compares like with like
    usual = (part.groupby([part["station_id"], part["datetime"].dt.dayofweek.rename("dayofweek"),
                           part["datetime"].dt.hour.rename("hour")])["total"]
             .agg(usual="mean", days="count")
             .reset_index())
    usual["usual"] = usual["usual"].round(1)
    print(f"usual.csv: ordinary days {start.date()} .. {(end - pd.Timedelta(days=1)).date()}, "
          f"{part['datetime'].dt.normalize().nunique()} days")
    return usual

def main():
    df = clean_metro(load_metro(ROOT / "data" / "raw" / "stationsUsage"))
    df = add_holiday_features(df, load_holidays(ROOT / "data" / "raw" / "holidays"))
    df = df[df["datetime"] >= "2023-01-01"]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stations = build_stations(df, load_osm_stations(OSM_PATH))
    stations.to_csv(OUTPUT_DIR / "stations.csv", index=False)
    print(f"stations.csv: {len(stations)} stations")

    usual = build_usual(df)
    usual.to_csv(OUTPUT_DIR / "usual.csv", index=False)
    print(f"usual.csv: {len(usual)} rows, fewest days behind a value: {usual['days'].min()}")
    print(f"Wrote {OUTPUT_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
