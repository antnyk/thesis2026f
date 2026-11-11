"""Unit tests for the processing code: small hand-made inputs, no raw data or model needed.

Run from the project root:  uv run pytest tests -v
"""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from baseball_data import add_game_features, game_weights, load_games
from busyness import LIMITS, MIN_USUAL, build_usual, busyness_label
from features import createFeatures
from holiday_data import _split_lunar, load_holidays
from metro_data import clean_metro

BACKEND_DATA = Path(__file__).resolve().parents[1] / "backend" / "app" / "data"

# --- busyness_label --------------------------------------------------------------------------

@pytest.mark.parametrize("riders, expected", [
    (79, "less"),     # ratio 0.79
    (80, "usual"),    # exactly the lower limit is still usual
    (100, "usual"),
    (120, "usual"),   # exactly the upper limit is still usual
    (121, "busier"),  # ratio 1.21
])
def test_label_limits(riders, expected):
    assert LIMITS == (0.80, 1.20), "the limits changed, update these test cases"
    assert busyness_label([riders], [100])[0] == expected

def test_quiet_hours_are_always_usual():
    # Under MIN_USUAL riders the ratio jumps around, so no label even at 3x usual
    assert busyness_label([3 * (MIN_USUAL - 1)], [MIN_USUAL - 1])[0] == "usual"
    assert busyness_label([3 * MIN_USUAL], [MIN_USUAL])[0] == "busier"

def test_missing_usual_is_usual():
    assert busyness_label([500], [np.nan])[0] == "usual"

# --- clean_metro -----------------------------------------------------------------------------

def rows(*pairs):
    return pd.DataFrame([(pd.Timestamp(t), s) for t, s in pairs], columns=["datetime", "station_id"])

def kept(df):
    return set(zip(clean_metro(df)["datetime"].dt.strftime("%Y-%m-%d"), clean_metro(df)["station_id"]))

def test_rotated_days_dropped():
    df = rows(("2025-11-02 08:00", 1460), ("2025-11-20 08:00", 1490), ("2026-09-02 08:00", 1470),
              ("2026-09-20 08:00", 1480))
    assert kept(df) == set()

def test_rotation_rule_keeps_everything_else():
    df = rows(("2025-10-02 08:00", 1460),  # before the rotation started
              ("2025-10-20 08:00", 1490),
              ("2026-01-21 08:00", 1460),  # not the 2nd or 20th
              ("2026-01-20 08:00", 1350),  # 동대구역, not one of the four
              ("2026-01-20 08:00", 1450))  # 각산, next to 안심 but not rotated
    assert kept(df) == {("2025-10-02", 1460), ("2025-10-20", 1490), ("2026-01-21", 1460),
                        ("2026-01-20", 1350), ("2026-01-20", 1450)}

def test_line_1_extension_start():
    # The three new stations before they opened, and 안심 before the extension changed it
    df = rows(("2024-12-30 08:00", 1470), ("2025-01-01 08:00", 1470),
              ("2024-12-20 08:00", 1460), ("2024-12-21 08:00", 1460))
    assert kept(df) == {("2025-01-01", 1470), ("2024-12-21", 1460)}

# --- holidays --------------------------------------------------------------------------------

def test_split_lunar_middle_day_keeps_the_name():
    names = pd.Series(["설날", "설날", "설날", "", "추석", "추석", "추석", "어린이날"],
                      index=pd.to_datetime(["2026-02-16", "2026-02-17", "2026-02-18", "2026-03-10",
                                            "2026-09-24", "2026-09-25", "2026-09-26", "2026-05-05"]))
    out = _split_lunar(names)
    assert out.tolist() == ["설날 연휴", "설날", "설날 연휴", "", "추석 연휴", "추석", "추석 연휴", "어린이날"]

def test_holiday_file_2026():
    # The holiday file the API uses: 설날 2026-02-17 and 추석 2026-09-25 are the main days
    h = load_holidays(BACKEND_DATA).set_index("date")["holiday_name"]
    assert h["2026-02-17"] == "설날"
    assert h["2026-02-16"] == h["2026-02-18"] == "설날 연휴"
    assert h["2026-09-25"] == "추석"
    assert h["2026-11-10"] == ""

# --- createFeatures --------------------------------------------------------------------------

def test_calendar_features():
    df = pd.DataFrame({"datetime": [pd.Timestamp("2026-11-10 08:00")], "station_id": [1350],
                       "is_holiday": [False], "holiday_name": [""], "game_offset": [np.nan], "game_type": [""]})
    out = createFeatures(df)
    assert (out["hour"][0], out["dayofweek"][0], out["month"][0]) == (8, 1, 11)  # Tuesday = 1

def test_unknown_category_becomes_missing():
    df = pd.DataFrame({"datetime": [pd.Timestamp("2026-11-10 08:00")] * 2, "station_id": [1350, 9999],
                       "is_holiday": [False, False], "holiday_name": ["", ""]})
    with pytest.warns(UserWarning, match="never saw"):
        out = createFeatures(df, {"station_id": [1350], "holiday_name": [""]})
    assert out["station_id"].isna().tolist() == [False, True]

def test_old_model_without_game_columns():
    # A model trained before the game features: its meta has no game_type, and the table has no game columns
    df = pd.DataFrame({"datetime": [pd.Timestamp("2026-11-10 08:00")], "station_id": [1350],
                       "is_holiday": [False], "holiday_name": [""]})
    out = createFeatures(df, {"station_id": [1350], "holiday_name": [""]})
    assert out["station_id"].tolist() == [1350]

# --- baseball games --------------------------------------------------------------------------

GAMES = pd.DataFrame({"date": pd.to_datetime(["2025-04-08", "2025-05-10", "2025-05-10"]),
                      "start": [18.5, 14.0, 18.5], "game_type": ["regular", "regular", "regular"]})
COVERED_UNTIL = pd.Timestamp("2025-12-31")

def hours(day, hs):
    return pd.DataFrame({"datetime": [pd.Timestamp(day) + pd.Timedelta(hours=h) for h in hs]})

def test_game_offset_is_from_the_middle_of_the_hour():
    # 18:30 game: 17:00-18:00 is an hour before, 21:00-22:00 three hours after
    out = add_game_features(hours("2025-04-08", [17, 21]), GAMES, COVERED_UNTIL)
    assert out["game_offset"].tolist() == [-1.0, 3.0]
    assert out["game_type"].tolist() == ["regular", "regular"]

def test_no_game_day():
    out = add_game_features(hours("2025-04-09", [18]), GAMES, COVERED_UNTIL)
    assert out["game_offset"].isna().all() and out["game_type"].tolist() == [""]

def test_doubleheader_takes_the_nearer_game():
    # 14:00 and 18:30 games: 15:00-16:00 belongs to the first, 19:00-20:00 to the second, no duplicate rows
    out = add_game_features(hours("2025-05-10", [15, 19]), GAMES, COVERED_UNTIL)
    assert out["game_offset"].tolist() == [1.5, 1.0]
    assert len(out) == 2

def test_days_after_the_schedule_warn():
    with pytest.warns(UserWarning, match="No baseball schedule"):
        out = add_game_features(hours("2026-04-08", [18]), GAMES, COVERED_UNTIL)
    assert out["game_offset"].isna().all()

def test_game_weights_only_older_game_hours_count_less():
    # 21:00 of an 18:30 game is +3.0 (in the window), 08:00 of the same day -10.0 (not), the last row has no game
    df = pd.DataFrame({"datetime": pd.to_datetime(["2025-04-08 21:00", "2024-04-12 21:00", "2023-04-11 21:00",
                                                   "2023-04-11 08:00", "2023-04-12 21:00"]),
                       "game_offset": [3.0, 3.0, 3.0, -10.0, np.nan]})
    w = game_weights(df, decay=0.5, newest_year=2025)
    assert w.tolist() == [1.0, 0.5, 0.25, 1.0, 1.0]

def test_game_weights_decay_one_is_no_weighting():
    df = pd.DataFrame({"datetime": pd.to_datetime(["2023-04-11 21:00", "2025-04-08 21:00"]),
                       "game_offset": [3.0, np.nan]})
    assert game_weights(df, decay=1.0, newest_year=2025).tolist() == [1.0, 1.0]

def test_load_games_scheduled_and_cancelled(tmp_path):
    # Played, still to be played (no score, no note), cancelled (no score, a note) and a Pohang game
    (tmp_path / "games.csv").write_text(
        "date,start_kst,game_type,opponent,stadium,played,note\n"
        "2026-04-10,18:30,regular,NC,대구,True,\n"
        "2026-04-11,17:00,regular,NC,대구,False,\n"
        "2026-04-12,14:00,regular,NC,대구,False,우천취소\n"
        "2026-05-20,18:30,regular,KT,포항,True,\n", encoding="utf-8")
    played, until = load_games(tmp_path, "games.csv")
    assert played["date"].dt.strftime("%m-%d").tolist() == ["04-10"]
    withComing, _ = load_games(tmp_path, "games.csv", include_scheduled=True)
    assert withComing["date"].dt.strftime("%m-%d").tolist() == ["04-10", "04-11"]
    assert withComing["start"].tolist() == [18.5, 17.0] and until == pd.Timestamp("2026-12-31")

def test_usual_leaves_out_game_days():
    # Two Tuesdays at 21:00: 1000 riders after a game, 100 without one. Usual is the day without the game
    df = pd.DataFrame({"datetime": pd.to_datetime(["2026-04-07 21:00", "2026-04-14 21:00"]), "station_id": [2380, 2380],
                       "total": [1000, 100], "is_holiday": [False, False], "game_type": ["regular", ""]})
    usual = build_usual(df)
    assert usual["usual"].tolist() == [100.0] and usual["days"].tolist() == [1]

def test_usual_needs_the_game_columns():
    df = pd.DataFrame({"datetime": pd.to_datetime(["2026-04-14 21:00"]), "station_id": [2380], "total": [100],
                       "is_holiday": [False]})
    with pytest.raises(ValueError, match="add_game_features"):
        build_usual(df)
