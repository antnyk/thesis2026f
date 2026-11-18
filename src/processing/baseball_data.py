"""Samsung Lions home games in Daegu as model features.

The game list is samsung_home_games.csv, made by parse_kbo_schedule.py from the KBO schedule copied by hand.
A game moves riders only around its start: arrivals 1-2 hours before, departures about 3 hours after
(수성알파시티 2023-2026). The start time varies (14:00 / 17:00 / 18:00 / 18:30), so a whole-day flag would
blur the two peaks. game_offset gives every hour its distance from the start instead.
"""
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

GAME_COLUMNS = ["game_offset", "game_type"]
GAMES_FILE = "samsung_home_games.csv"
DAEGU = "대구"  # Pohang (포항) games are home games too, but don't bring riders to the Daegu metro
# Hours from the start where a game moves riders: arrivals 1-2 h before, departures about 3 h after
GAME_WINDOW = (-3, 5)


def load_games(data_dir, file_name=GAMES_FILE, include_scheduled=False):
    """Samsung home games in Daegu: date, start (hours as a float, 18:30 -> 18.5), start_kst and game_type.

    Training and evaluation use only played games (the default). The API also needs the coming games,
    which have no score yet: include_scheduled=True keeps them too. Cancelled games (rain, heat, ...,
    the reason is in note) are always left out, nobody came. Also returns the last day the schedule covers:
    the end of the latest season year in the file, after that "no game" only means "not known".
    """
    games = pd.read_csv(Path(data_dir) / file_name, parse_dates=["date"], keep_default_na=False)
    covered_until = pd.Timestamp(year=games["date"].dt.year.max(), month=12, day=31)
    played = games["played"].astype(str) == "True"
    # Not played and no note = still to be played; not played with a note = cancelled
    keep = played | (games["note"] == "") if include_scheduled else played
    games = games[(games["stadium"] == DAEGU) & keep].copy()
    hours, minutes = games["start_kst"].str.split(":", expand=True).astype(int).T.values
    games["start"] = hours + minutes / 60
    return games[["date", "start", "start_kst", "game_type"]].reset_index(drop=True), covered_until


def add_game_features(df, games, covered_until, datetime_col="datetime"):
    """Add game_offset and game_type to an hourly table (one row per station x hour, ex. load_metro's output).

    game_offset = middle of the hour - game start, in hours: for an 18:30 game the hour 17:00-18:00 is -1.0
    and 21:00-22:00 is +3.0. NaN on days without a game. On a doubleheader day each hour gets the offset
    of the nearer game. game_type is preseason / regular / postseason, '' without a game.
    """
    day = df[datetime_col].dt.normalize()
    mid_hour = (df[datetime_col].dt.hour + 0.5).to_numpy()

    offset = np.full(len(df), np.nan)
    game_type = np.full(len(df), "", dtype=object)
    for date, day_games in games.groupby("date"):
        rows = (day == date).to_numpy()
        if not rows.any():
            continue
        # Hours x games, then the nearest game per hour
        diffs = mid_hour[rows, None] - day_games["start"].to_numpy()[None, :]
        nearest = np.abs(diffs).argmin(axis=1)
        offset[rows] = diffs[np.arange(len(diffs)), nearest]
        game_type[rows] = day_games["game_type"].to_numpy()[nearest]

    unknown = day > covered_until
    if unknown.any():
        warnings.warn(f"No baseball schedule after {covered_until.date()} ({day[unknown].dt.date.nunique()} days); "
                      "they are treated as days without a game. Add the new season with parse_kbo_schedule.py.")
    return df.assign(game_offset=offset, game_type=game_type)


def game_weights(df, decay, newest_year, datetime_col="datetime"):
    """Training weights that make recent seasons count more for the hours around a game.

    Baseball crowds grew a lot 2023 -> 2025 (the ballpark is now nearly full), so an equal average of the
    years underpredicts the latest level. Hours in GAME_WINDOW of newest_year get 1, a year older decay,
    two years older decay², ...; every other hour (no game, or the morning of a game day) keeps 1, so
    commuting, holidays and the rest of the network still learn from all years equally.
    decay = 1.0 is the same as no weights.
    """
    in_window = df["game_offset"].between(*GAME_WINDOW).to_numpy()
    age = (newest_year - df[datetime_col].dt.year).to_numpy()
    return np.where(in_window, decay ** age, 1.0)
