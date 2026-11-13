"""Loads the model and the data tables once and makes the predictions for the API.

The features and the busyness label come from the same files as in training and evaluation
(src/processing/features.py, busyness.py, holiday_data.py, baseball_data.py), so they are built exactly
the same way.
"""
import json
import os
import re
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR.parents[1]  # backend/app/ -> project root
DATA_DIR = APP_DIR / "data"

# Locally the shared code is in src/processing, the Docker image copies it to PROCESSING_DIR
sys.path.append(os.environ.get("PROCESSING_DIR", str(REPO_ROOT / "src" / "processing")))
from features import createFeatures
from busyness import busyness_label
from holiday_data import load_holidays, add_holiday_features
from baseball_data import GAMES_FILE, load_games, add_game_features
from .upcoming import UpcomingGames, merge_games

# The metro runs 05:00-24:00, the data has hours 5..23
HOURS = list(range(5, 24))

def latest_model(model_dir=REPO_ROOT / "models"):
    # Only xgb_metro_YYYYMMDD_HHMMSS.ubj, the timestamp sorts in time order
    models = sorted(p for p in Path(model_dir).glob("xgb_metro_*.ubj")
                    if re.fullmatch(r"xgb_metro_\d{8}_\d{6}", p.stem))
    if not models:
        raise FileNotFoundError(f"No models in {model_dir}, set MODEL_PATH")
    return models[-1]

class Predictor:
    def __init__(self, model_path=None, data_dir=DATA_DIR):
        # MODEL_PATH in the Docker image, locally the newest model in models/
        self.model_path = Path(model_path or os.environ.get("MODEL_PATH") or latest_model())
        # Booster, not XGBRegressor: the same model and predictions without needing scikit-learn
        self.model = xgb.Booster()
        self.model.load_model(self.model_path)
        with open(self.model_path.with_name(f"{self.model_path.stem}_meta.json"), encoding="utf-8") as f:
            self.meta = json.load(f)

        self.stations = pd.read_csv(data_dir / "stations.csv")
        self.station_ids = set(self.stations["station_id"])
        # The line routes for the map, GeoJSON as is (made by build_backend_data.py from OpenStreetMap)
        with open(data_dir / "metro_lines.geojson", encoding="utf-8") as f:
            self.lines = json.load(f)
        self.usual = pd.read_csv(data_dir / "usual.csv").set_index(["station_id", "dayofweek", "hour"])["usual"]
        # One row per day over the months the holiday file covers
        self.holidays = load_holidays(data_dir)
        self.first_day = self.holidays["date"].min().date()
        self.last_day = self.holidays["date"].max().date()
        # Samsung home games in Daegu, the coming ones too (they have no score yet); cancelled ones are left out
        self.schedule, self.games_until = load_games(data_dir, include_scheduled=True)
        # Every day the hand-copied schedule has, Pohang and cancelled games too: on these days it wins
        self.schedule_days = set(pd.read_csv(Path(data_dir) / GAMES_FILE, parse_dates=["date"])["date"])
        # Coming games from The Odds API for the days after the schedule (ODDS_API_KEY, optional)
        self.upcoming = UpcomingGames()

    @property
    def games(self):
        # The schedule plus The Odds API's coming games, refreshed every few hours
        return merge_games(self.schedule, self.schedule_days, self.upcoming.games())

    @property
    def model_name(self):
        return self.model_path.stem

    def covers(self, day):
        # Outside the holiday file the model wouldn't know if the day is a holiday
        return self.first_day <= day <= self.last_day

    def holiday_name(self, day):
        # '' is an ordinary day, that becomes None in the JSON
        name = self.holidays.loc[self.holidays["date"] == pd.Timestamp(day), "holiday_name"]
        if name.empty or name.iloc[0] == "":
            return None
        return name.iloc[0]

    def game(self, day):
        # The day's Samsung home game in Daegu as {"type", "start"}, None without one. A doubleheader shows the first
        games = self.games
        games = games[games["date"] == pd.Timestamp(day)].sort_values("start")
        if games.empty:
            return None
        return {"type": games["game_type"].iloc[0], "start": games["start_kst"].iloc[0]}

    def predict(self, station_ids, day, hours=HOURS):
        """Prediction, usual and label for every station x hour of one day.

        Callers check the station ids and covers(day) first.
        """
        start = pd.Timestamp(day)
        df = pd.DataFrame([(s, start + pd.Timedelta(hours=h)) for s in station_ids for h in hours],
                          columns=["station_id", "datetime"])
        df = add_holiday_features(df, self.holidays)
        with warnings.catch_warnings():
            # After the schedule ends every day is "no game", right in the off-season until the next season's
            # games are added. Expected here, not worth a warning on every request
            warnings.filterwarnings("ignore", message="No baseball schedule")
            df = add_game_features(df, self.games, self.games_until)
        # Categories from the meta file, the same as in training
        X = createFeatures(df.copy(), self.meta["categories"])
        df["predicted"] = self.model.predict(xgb.DMatrix(X[self.meta["features"]], enable_categorical=True))

        df["hour"] = df["datetime"].dt.hour
        df["dayofweek"] = df["datetime"].dt.dayofweek
        df = df.join(self.usual, on=["station_id", "dayofweek", "hour"])
        df["label"] = busyness_label(df["predicted"], df["usual"])
        return df[["station_id", "hour", "predicted", "usual", "label"]]

    def records(self, df):
        # JSON friendly: whole riders, usual with one decimal, missing usual as None
        return [{"station_id": int(r.station_id), "hour": int(r.hour), "predicted": int(round(r.predicted)),
                 "usual": None if np.isnan(r.usual) else round(float(r.usual), 1), "label": r.label}
                for r in df.itertuples()]
