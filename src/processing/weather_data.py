import glob
import os
import warnings

import pandas as pd

WEATHER_COLUMNS = [
    "rain_mm",
    "is_raining",
    "temp_c",
    "humidity_pct",
    "sea_level_pressure_hpa",
    "min_cloud_base_m",
    "wind_speed_ms",
]


def load_weather(data_dir, pattern="daegu_weather_*.csv"):
    """Return one row per hour with the weather columns, indexed like load_metro's datetime.

    datetime is the start of the hour, same as in load_metro.
    """
    files = sorted(glob.glob(os.path.join(data_dir, pattern)))
    if not files:
        raise FileNotFoundError(f"No files matching {pattern} in {data_dir}")

    # hour as str so "05" keeps its leading zero until we turn it into a timedelta
    raw = pd.concat([pd.read_csv(f, dtype={"hour": str}) for f in files], ignore_index=True)
    raw["datetime"] = pd.to_datetime(raw["date"]) + pd.to_timedelta(raw["hour"].astype(int), unit="h")
    # For files that overlap
    raw = raw.drop_duplicates(subset="datetime", keep="last").sort_values("datetime").reset_index(drop=True)

    raw["rain_mm"] = raw["rain_mm"].fillna(0.0)
    raw["is_raining"] = raw["rain_mm"] > 0

    # A few single missing humidity readings, fill from the neighbouring hours
    raw["humidity_pct"] = raw["humidity_pct"].interpolate(limit=3)

    return raw[["datetime"] + WEATHER_COLUMNS]


def add_weather_features(df, weather, datetime_col="datetime"):
    # Add the weather columns to an hourly table, ex. load_metro's output.
    cal = weather.set_index("datetime")[WEATHER_COLUMNS]
    out = df.join(cal.reindex(df[datetime_col]).set_axis(df.index))

    # Unlike holidays there is no safe default for weather, so missing hours stay NaN (XGBoost handles NaN)
    missing = out["temp_c"].isna().to_numpy()
    if missing.any():
        gap = df.loc[missing, datetime_col]
        warnings.warn(
            f"No weather data for {gap.dt.date.nunique()} days ({gap.min().date()} .. {gap.max().date()}); "
            "their weather columns are NaN. Download newer ASOS files into data/raw/asos to fix."
        )
    out["is_raining"] = out["is_raining"].astype("boolean")
    return out
