import glob
import os
import re
import warnings

import pandas as pd

HOLIDAY_COLUMNS = ["is_holiday", "holiday_name"]

def _coverage_from_filename(path):
    m = re.search(r"(\d{4})-(\d{2})_(\d{4})-(\d{2})", os.path.basename(path))
    if m is None:
        raise ValueError(f"No YYYY-MM_YYYY-MM range in file name: {path}")
    start = pd.Timestamp(year=int(m.group(1)), month=int(m.group(2)), day=1)
    end = pd.Timestamp(year=int(m.group(3)), month=int(m.group(4)), day=1) + pd.offsets.MonthEnd(0)
    return start, end

def load_holidays(data_dir, pattern="korea_public_holidays*.csv"):
    """Return one row per day over the months the files cover, holiday or not.

    Days outside the covered months are left out on purpose, so add_holiday_features
    can tell "not a holiday" apart from "no holiday data".
    """
    files = sorted(glob.glob(os.path.join(data_dir, pattern)))
    if not files:
        raise FileNotFoundError(f"No files matching {pattern} in {data_dir}")

    raw = pd.concat([pd.read_csv(f, parse_dates=["date"]) for f in files], ignore_index=True)
    raw["holiday_name"] = raw["holiday_name"].str.strip()
    # For files that overlap
    raw = raw[raw["is_holiday"] == "Y"].drop_duplicates(subset=["date", "holiday_name"])
    names = raw.groupby("date")["holiday_name"].agg(", ".join)

    ranges = [_coverage_from_filename(f) for f in files]
    days = pd.date_range(min(s for s, _ in ranges), max(e for _, e in ranges), freq="D")

    cal = pd.DataFrame({"date": days})
    cal["holiday_name"] = cal["date"].map(names).fillna("")
    cal["is_holiday"] = cal["holiday_name"] != ""
    return cal[["date"] + HOLIDAY_COLUMNS]

def add_holiday_features(df, holidays, datetime_col="datetime"):
    # Add the holiday calendar columns to an hourly (or daily) table, ex. load_metro's output.
    day = df[datetime_col].dt.normalize()
    cal = holidays.set_index("date")[HOLIDAY_COLUMNS]
    out = df.join(cal.reindex(day).set_axis(df.index))

    missing = out["is_holiday"].isna().to_numpy()
    if missing.any():
        gap = day[missing]
        warnings.warn(
            f"No holiday data for {gap.dt.date.nunique()} days ({gap.min().date()} .. {gap.max().date()}); "
            "they are marked as non-holidays. Extend the range in fetch_korea_holidays.py to fix."
        )
    out["holiday_name"] = out["holiday_name"].fillna("")
    out["is_holiday"] = out["is_holiday"].fillna(False).astype(bool)
    return out
