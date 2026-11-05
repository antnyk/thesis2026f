"""'Usual' ridership and the less than usual / usual / busier than usual label.

Shared by build_backend_data.py (usual.csv for the API), metrics.py (testing the label) and the backend,
so the label means the same everywhere.
"""
import numpy as np
import pandas as pd

# "Usual" = an ordinary day over the 12 months before the end date
USUAL_MONTHS = 12
# One-off events left out of "usual". Baseball stays in: home games are a normal part of 대공원's season
# and the model's predictions include them too, so leaving them out would make 대공원 look busier all season
EVENT_DAYS = {
    "2023-08-10": "Typhoon Khanun, whole network at 59 % of a normal day",
    "2025-02-08": "Rally at 동대구역, about 52,000 people",
    "2025-02-23": "Daegu Marathon, 대공원 / 대구스타디움",
    "2026-02-22": "Daegu Marathon, 대공원 / 대구스타디움",
}

# prediction / usual below LIMITS[0] = less than usual, above LIMITS[1] = busier than usual
LIMITS = (0.80, 1.20)
# Below this many riders an hour the ratio jumps around (5 riders vs a usual 3 = +66 %), so always "usual"
MIN_USUAL = 30
LABELS = ["less", "usual", "busier"]

def build_usual(df, end=None):
    """Mean ridership per station x weekday x hour on ordinary days (no holidays, no EVENT_DAYS).

    end: first day NOT included, default the day after the data ends. Evaluation passes the test start,
    so "usual" never contains the days it is tested against.
    """
    end = pd.Timestamp(end) if end is not None else df["datetime"].max().normalize() + pd.Timedelta(days=1)
    start = end - pd.DateOffset(months=USUAL_MONTHS)
    day = df["datetime"].dt.normalize()
    ordinary = ((df["datetime"] >= start) & (df["datetime"] < end) & ~df["is_holiday"]
                & ~day.isin(pd.to_datetime(list(EVENT_DAYS))))
    part = df[ordinary]
    # Mean, like the model's predictions, so prediction / usual compares like with like
    usual = (part.groupby([part["station_id"], part["datetime"].dt.dayofweek.rename("dayofweek"),
                           part["datetime"].dt.hour.rename("hour")], observed=True)["total"]
             .agg(usual="mean", days="count")
             .reset_index())
    usual["usual"] = usual["usual"].round(1)
    print(f"usual: ordinary days {start.date()} .. {(end - pd.Timedelta(days=1)).date()}, "
          f"{part['datetime'].dt.normalize().nunique()} days")
    return usual

def busyness_label(riders, usual, limits=LIMITS):
    """'less' / 'usual' / 'busier' for riders (predicted or actual) compared with usual, works on arrays."""
    ratio = np.asarray(riders, dtype=float) / np.asarray(usual, dtype=float)
    label = np.select([ratio < limits[0], ratio > limits[1]], ["less", "busier"], "usual")
    return np.where(np.asarray(usual, dtype=float) < MIN_USUAL, "usual", label)
