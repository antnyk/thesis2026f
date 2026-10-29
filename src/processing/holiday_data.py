import glob
import os
import re
import warnings

import pandas as pd

HOLIDAY_COLUMNS = ["is_holiday", "holiday_name"]
# Several holidays on the same day (2025-05-05 어린이날 + 부처님오신날): the first one found here wins
NAME_PRIORITY = ["설날", "추석", "어린이날"]
LUNAR_HOLIDAYS = ["설날", "추석"]

def _coverage_from_filename(path):
    m = re.search(r"(\d{4})-(\d{2})_(\d{4})-(\d{2})", os.path.basename(path))
    if m is None:
        raise ValueError(f"No YYYY-MM_YYYY-MM range in file name: {path}")
    start = pd.Timestamp(year=int(m.group(1)), month=int(m.group(2)), day=1)
    end = pd.Timestamp(year=int(m.group(3)), month=int(m.group(4)), day=1) + pd.offsets.MonthEnd(0)
    return start, end

def _clean_names(raw):
    """Give the same kind of holiday one name, so the model gets several examples of each.

    The source names holidays inconsistently (대체공휴일 / 대체공휴일(설날) / 대체공휴일(삼일절) ..., three
    different names for election days), and many of the variants appear only once, some only in the test year.
    """
    name = raw["holiday_name"]
    name = name.mask(name.str.contains("선거"), "선거일")
    # Extra days off: substitutes for holidays on a weekend and one-off temporary holidays.
    # Also the ones right next to 설날/추석: their ridership (median 0.66 of a normal day, 2023-2026)
    # is like other extra days off (0.65), not like 설날/추석 days themselves (0.52)
    name = name.mask(name.str.match(r"(대체|임시)공휴일"), "대체·임시공휴일")
    return raw.assign(holiday_name=name)

def _pick_name(names):
    for name in NAME_PRIORITY:
        if name in names.values:
            return name
    return names.iloc[0]

def _split_lunar(names):
    """설날/추석 are a 3-day break (day before, the day itself, day after) that the source names all the same.

    The day itself is the quietest: 0.32-0.40 of a normal day in 6 of the 7 breaks 2023-2026, the days
    around it about 0.5-0.6. With one name the model learns the average and misses both, so the days
    around it get their own name "<holiday> 연휴".
    """
    names = names.copy()
    for holiday in LUNAR_HOLIDAYS:
        days = names.index[names == holiday].to_series()
        # A new break starts where the previous day isn't part of it
        breaks = (days.diff() != pd.Timedelta(days=1)).cumsum()
        for _, block in days.groupby(breaks):
            mainDay = block.iloc[len(block) // 2]
            names[block[block != mainDay].index] = f"{holiday} 연휴"
    return names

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
    raw = _clean_names(raw[raw["is_holiday"] == "Y"])
    # For files that overlap
    raw = raw.drop_duplicates(subset=["date", "holiday_name"])
    # One name per day, so a day with two holidays doesn't become a name of its own
    names = _split_lunar(raw.groupby("date")["holiday_name"].agg(_pick_name))

    ranges = [_coverage_from_filename(f) for f in files]
    days = pd.date_range(min(s for s, _ in ranges), max(e for _, e in ranges), freq="D")

    cal = pd.DataFrame({"date": days})
    cal["holiday_name"] = cal["date"].map(names).fillna("")
    # 노동절 (May 1, earlier 근로자의 날) is only in the 2026 calendar, but metro ridership drops to
    # 0.80-0.86 of a normal day on every May 1 since 2023, so every year gets the same name
    mayDay = (cal["date"].dt.month == 5) & (cal["date"].dt.day == 1) & (cal["holiday_name"] == "")
    cal.loc[mayDay, "holiday_name"] = "노동절"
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
