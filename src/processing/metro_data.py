"""Load Daegu Metro hourly boarding/alighting files into a datetime-indexed table.

Raw file layout (one row per station per day per direction, CP949 encoded):
    월, 일, 역번호, 역명, 승하차, 05시-06시, ..., 23시-24시, 일계
The year is only in the file name, e.g. ..._20231231.csv -> 2023.
Files that also have is_transfer_station / train_service_level / is_bus_station
columns keep them in the output.
"""
import glob
import os
import re

import numpy as np
import pandas as pd

HOUR_COL = re.compile(r"^(\d{2})시-\d{2}시$")
STATION_FLAGS = ["is_transfer_station", "train_service_level", "is_bus_station"]

# Korean to English
COLUMN_NAMES = {
    "월": "month",
    "일": "day",
    "역번호": "station_id",
    "역명": "station_name",
    "승하차": "direction",
    "승하": "direction",  # 2019–2021 files use the shorter header
    "일계": "daily_total",
}
DIRECTION_NAMES = {"승차": "boarding", "하차": "alighting"}

# Data has problem for four stations in 2024-12-xx. The stations are: 안심, 대구한의대병원, 부호, 하양
# Line 1 extension 안심 -> 하양, opened 2024-12-21 (used by clean_metro). Three new stations opened: 대구한의대병원, 부호, 하양
NEW_STATIONS = [1470, 1480, 1490] # 대구한의대병원, 부호, 하양
NEW_STATIONS_FROM = "2025-01-01"
ANSIM = 1460 # 안심
ANSIM_FROM = "2024-12-21"

# From 2025-11 the open data files file these four stations under the wrong station on the 2nd and 20th of
# every month: on the 20th each has the next station's numbers (안심 has 한의대's, ..., 하양 has 안심's),
# on the 2nd the previous station's. The sum of the four is right. Still there in the 2026-08 file.
# Dropped rather than rotated back, so this stays right if the provider fixes the files (notebooks/data/dataframe_check.ipynb)
ROTATED_STATIONS = [1460, 1470, 1480, 1490] # 안심, 대구한의대병원, 부호, 하양
ROTATED_FROM = "2025-11-01"
ROTATED_DAYS = [2, 20]

def _year_from_filename(path):
    m = re.search(r"(20\d{2})\d{4}", os.path.basename(path))
    if m is None:
        raise ValueError(f"No YYYYMMDD date in file name: {path}")
    return int(m.group(1))

def _encoding(path):
    # Originals from the open data portal are CP949, edited copies are UTF-8
    with open(path, "rb") as f:
        head = f.read(4096)
    try:
        head.decode("utf-8")
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "cp949" # for korean text

def _read_one(path):
    df = pd.read_csv(path, encoding=_encoding(path))

    # English column names; hour columns "05시-06시" -> 5
    hour_names = {i: int(HOUR_COL.match(i).group(1)) for i in df.columns if HOUR_COL.match(i)}
    df = df.rename(columns={**COLUMN_NAMES, **hour_names})
    df["direction"] = df["direction"].map(DIRECTION_NAMES)

    if "month" in df.columns and "day" in df.columns:
        df["date"] = pd.to_datetime(dict(year=_year_from_filename(path), month=df["month"], day=df["day"]))
        df = df.drop(columns=["month", "day"])
    elif "date" in df.columns:
        # Already-converted files with a YYYY-MM-DD date column instead of month/day
        df["date"] = pd.to_datetime(df["date"])
    else:
        raise ValueError(f"Unknown column layout in {path}: {list(df.columns[:5])}")

    # daily_total is just the sum of the hours and sometimes daily_total is not accurate -> We count totals again in load_metro
    return df.drop(columns=["daily_total"])


def load_metro(data_dir, pattern="*역별일별시간별승하차인원현황*.csv"):
    """Return one row per (datetime, station) with boarding and alighting counts.

    datetime is the start of the hour, so 05시-06시 on 2023-01-01 -> 2023-01-01 05:00.
    """
    files = sorted(glob.glob(os.path.join(data_dir, pattern)))
    if not files:
        raise FileNotFoundError(f"No files matching {pattern} in {data_dir}")
    wide = pd.concat([_read_one(f) for f in files], ignore_index=True)

    # The 2023 file lists December twice, only keeping the last copy
    wide = wide.drop_duplicates(subset=["date", "station_id", "direction"], keep="last")
    latest_name = wide.sort_values("date").groupby("station_id")["station_name"].last()
    wide["station_name"] = wide["station_id"].map(latest_name)

    hours = np.array(sorted(c for c in wide.columns if isinstance(c, int)))
    flags = [c for c in STATION_FLAGS if c in wide.columns]
    keys = ["station_id", "date", "station_name"] + flags

    # Put boarding and alighting of the same station-day side by side
    boarding = wide[wide["direction"] == "boarding"].set_index(keys)[hours]
    alighting = wide[wide["direction"] == "alighting"].set_index(keys)[hours]
    days = boarding.index.union(alighting.index).sort_values()
    boarding = boarding.reindex(days)
    alighting = alighting.reindex(days)

    # Each station-day row becomes len(hours) hourly rows, in hour order
    out = days.to_frame(index=False).loc[lambda d: d.index.repeat(len(hours))].reset_index(drop=True)
    out["datetime"] = out.pop("date") + pd.to_timedelta(np.tile(hours, len(days)), unit="h")
    out["boarding"] = boarding.to_numpy().ravel()
    out["alighting"] = alighting.to_numpy().ravel()

    for col in ["is_transfer_station", "is_bus_station"]:
        if col in out.columns:
            out[col] = out[col].eq("Y")
    out["total"] = out["boarding"] + out["alighting"]

    # Final output after customizing date and adding flags
    columns = ["datetime", "station_id", "station_name"] + flags + ["boarding", "alighting", "total"]
    return out[columns]


def clean_metro(df):
    # Used for model TRAINING, not for plotting.
    # Drop rows that would mislead a model; the files and load_metro's output stay untouched.
    newStation = df["station_id"].isin(NEW_STATIONS) & (df["datetime"] < NEW_STATIONS_FROM)
    oldAnsim = (df["station_id"] == ANSIM) & (df["datetime"] < ANSIM_FROM)
    rotated = (df["station_id"].isin(ROTATED_STATIONS) & (df["datetime"] >= ROTATED_FROM)
               & df["datetime"].dt.day.isin(ROTATED_DAYS))
    return df[~(newStation | oldAnsim | rotated)].reset_index(drop=True)
