"""Build the small static tables the backend API needs: stations.csv, usual.csv, metro_lines.geojson,
the holiday file and the baseball game list.

Run src/fetch/fetch_station_coords.py and src/fetch/fetch_metro_lines.py first, they download the
station coordinates and the line routes from OpenStreetMap, and src/processing/parse_kbo_schedule.py
for the game list. The game list is copied by hand from koreabaseball.com, so its copy in the backend
is kept out of git like the raw data.
"""
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]  # src/processing/ -> project root
sys.path.append(str(ROOT / "src" / "processing"))
from metro_data import load_metro, clean_metro
from holiday_data import load_holidays, add_holiday_features, _coverage_from_filename
from baseball_data import GAMES_FILE, load_games, add_game_features
from busyness import build_usual

OSM_PATH = ROOT / "data" / "raw" / "stationReference" / "osm_daegu_stations.json"
OSM_LINES_PATH = ROOT / "data" / "raw" / "stationReference" / "osm_daegu_lines.json"
HOLIDAY_DIR = ROOT / "data" / "raw" / "holidays"
BASEBALL_DIR = ROOT / "data" / "raw" / "baseball"
OUTPUT_DIR = ROOT / "backend" / "app" / "data"

OPERATOR = "대구교통공사"
# The metro data still has the old names, OpenStreetMap the current ones
RENAMED = {"대공원": "수성알파시티", "어린이회관": "어린이세상"}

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

def build_lines(path):
    """The three metro lines as GeoJSON for the map: one feature per line with its OSM colour.

    OSM has two route relations per line, one for each direction. Their track pieces (way members
    with an empty role, the stops are nodes) are put together, each piece once, as a MultiLineString.
    """
    with open(path, encoding="utf-8") as f:
        routes = [e for e in json.load(f)["elements"] if e["tags"].get("name", "").startswith("대구 도시철도")]
    features = []
    for ref in sorted({r["tags"]["ref"] for r in routes}, key=int):
        directions = [r for r in routes if r["tags"]["ref"] == ref]
        pieces = {}
        for route in directions:
            for m in route["members"]:
                if m["type"] == "way" and m["role"] == "" and "geometry" in m:
                    # GeoJSON order is [lon, lat]
                    pieces[m["ref"]] = [[round(p["lon"], 6), round(p["lat"], 6)] for p in m["geometry"]]
        tags = directions[0]["tags"]
        features.append({
            "type": "Feature",
            "properties": {"line": int(ref), "name": tags["name"], "name_en": tags.get("name:en", ""),
                           "colour": tags.get("colour", "")},
            "geometry": {"type": "MultiLineString", "coordinates": list(pieces.values())},
        })
    if [f["properties"]["line"] for f in features] != [1, 2, 3]:
        raise ValueError(f"Expected lines 1, 2 and 3 in {path}, got {[f['properties']['line'] for f in features]}")
    return {"type": "FeatureCollection", "features": features}

def copy_holidays():
    # The API needs the holiday calendar for future days: the file that reaches furthest,
    # and older copies removed so the API never reads two different versions
    newest = max(HOLIDAY_DIR.glob("korea_public_holidays*.csv"), key=lambda f: _coverage_from_filename(f)[1])
    for old in OUTPUT_DIR.glob("korea_public_holidays*.csv"):
        if old.name != newest.name:
            old.unlink()
    shutil.copy2(newest, OUTPUT_DIR / newest.name)
    return newest.name

def main():
    df = clean_metro(load_metro(ROOT / "data" / "raw" / "stationsUsage"))
    df = add_holiday_features(df, load_holidays(HOLIDAY_DIR))
    df = df[df["datetime"] >= "2023-01-01"]
    # Played games only: usual leaves out the days a game was actually played
    df = add_game_features(df, *load_games(BASEBALL_DIR))

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stations = build_stations(df, load_osm_stations(OSM_PATH))
    stations.to_csv(OUTPUT_DIR / "stations.csv", index=False)
    print(f"stations.csv: {len(stations)} stations")

    # Latest 12 months, so "usual" is the current normal level
    usual = build_usual(df)
    usual.to_csv(OUTPUT_DIR / "usual.csv", index=False)
    print(f"usual.csv: {len(usual)} rows, fewest days behind a value: {usual['days'].min()}")
    lines = build_lines(OSM_LINES_PATH)
    with open(OUTPUT_DIR / "metro_lines.geojson", "w", encoding="utf-8") as f:
        json.dump(lines, f, ensure_ascii=False, separators=(",", ":"))
    print("metro_lines.geojson: " + ", ".join(
        f"line {l['properties']['line']} {l['properties']['colour']} ({len(l['geometry']['coordinates'])} pieces)"
        for l in lines["features"]))

    print(f"holidays: {copy_holidays()}")
    # The whole list, coming games included: the API needs them for future days (not in git, see .gitignore)
    shutil.copy2(BASEBALL_DIR / GAMES_FILE, OUTPUT_DIR / GAMES_FILE)
    print(f"baseball games: {GAMES_FILE}")
    print(f"Wrote {OUTPUT_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
