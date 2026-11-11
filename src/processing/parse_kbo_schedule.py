"""Turn the KBO schedule tables copied by hand into one clean CSV of Samsung Lions home games.

Source: the 경기일정·결과 page on koreabaseball.com (list view), copied month by month into LibreOffice Calc
and saved as UTF-8 CSV, one file per season and game type: data/raw/baseball/baseball<year><pre|reg|post>.csv.
The site forbids automated collection, so the data was copied by hand and is only processed here.

Output: data/raw/baseball/samsung_home_games.csv, sorted by date:
    date, start_kst, game_type, opponent, stadium, played, note
Only home games, because away games are played in other cities and don't move Daegu metro riders.
stadium is 대구 (Daegu Samsung Lions Park) or 포항 (Pohang, the second home park). Times on the KBO site
are already Korean time. played = the game has a score; cancelled games (우천취소 rain, 폭염취소 heat,
그라운드사정 field condition, ...) are kept with played = False and the reason in note.
"""
import re
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]  # src/processing/ -> project root
BASEBALL_DIR = ROOT / "data" / "raw" / "baseball"
OUTPUT_PATH = BASEBALL_DIR / "samsung_home_games.csv"

FILE_NAME = re.compile(r"baseball(\d{4})(pre|reg|post)\.csv")
GAME_TYPES = {"pre": "preseason", "reg": "regular", "post": "postseason"}
# "NC7vs3LG": away team, away score, home score, home team. Scores are missing for cancelled and future games.
GAME = re.compile(r"^([가-힣A-Za-z]+?)(\d*)vs(\d*)([가-힣A-Za-z]+)$")
COLUMNS = ["date", "start_kst", "game_type", "opponent", "stadium", "played", "note"]

TEAMS = {"KIA", "KT", "LG", "NC", "SSG", "두산", "롯데", "삼성", "키움", "한화"}
SAMSUNG = "삼성"
SAMSUNG_STADIUMS = {"대구", "포항"}
REGULAR_SEASON_GAMES = 144  # per team


def read_season_file(path):
    """One copied file -> one row per game (all teams). The date is only on each day's first row, so it is filled down."""
    year, kind = FILE_NAME.fullmatch(path.name).groups()
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    df["날짜"] = df["날짜"].replace("", pd.NA).ffill()
    df = df[df["경기"] != ""]  # 이동일 (travel day between playoff rounds) rows have no game

    parts = df["경기"].str.extract(GAME)
    unparsed = df.loc[parts[0].isna(), "경기"]
    if len(unparsed):
        raise ValueError(f"{path.name}: can't read these game cells: {unparsed.tolist()}")

    # "04.01(토)" -> 2023-04-01
    dates = pd.to_datetime(year + "-" + df["날짜"].str[:5].str.replace(".", "-"), format="%Y-%m-%d")
    return pd.DataFrame({
        "date": dates.dt.date,
        "start_kst": df["시간"],
        "game_type": GAME_TYPES[kind],
        "away": parts[0],
        "home": parts[3],
        "stadium": df["구장"],
        "played": (parts[1] != "") & (parts[2] != ""),  # only the existence of a score matters, not the score
        "note": df["비고"].replace("-", ""),
    })


def check(games):
    """Catch copy mistakes in the full table (all teams, so the 144-games-per-team check works)."""
    unknown = (set(games["away"]) | set(games["home"])) - TEAMS
    if unknown:
        raise ValueError(f"Unknown team names: {sorted(unknown)}")
    bad_times = games.loc[~games["start_kst"].str.fullmatch(r"\d{2}:\d{2}"), ["date", "start_kst"]]
    if len(bad_times):
        raise ValueError(f"Bad start times:\n{bad_times}")
    dup = games[games.duplicated(["date", "start_kst", "away", "home"], keep=False)]
    if len(dup):
        raise ValueError(f"Duplicate games (a month pasted twice?):\n{dup}")
    odd = games[(games["home"] == SAMSUNG) & ~games["stadium"].isin(SAMSUNG_STADIUMS)]
    if len(odd):
        raise ValueError(f"Samsung home games outside {SAMSUNG_STADIUMS}:\n{odd}")

    # A finished season has 144 played regular-season games per team. A season still being played,
    # or a month not copied, gets a warning instead of an error.
    played = games[(games["game_type"] == "regular") & games["played"]]
    year = pd.to_datetime(played["date"]).dt.year
    per_team = pd.concat([
        pd.DataFrame({"year": year, "team": played["away"]}),
        pd.DataFrame({"year": year, "team": played["home"]}),
    ]).value_counts()
    short = per_team[per_team != REGULAR_SEASON_GAMES]
    if len(short):
        warnings.warn(f"Teams without {REGULAR_SEASON_GAMES} played regular-season games (season not over, "
                      f"or months missing?):\n{short.to_string()}")


def main():
    files = sorted(p for p in BASEBALL_DIR.glob("baseball*.csv") if FILE_NAME.fullmatch(p.name))
    if not files:
        raise FileNotFoundError(f"No baseball<year><pre|reg|post>.csv files in {BASEBALL_DIR}")
    games = pd.concat([read_season_file(p) for p in files], ignore_index=True)
    check(games)

    samsung = games[games["home"] == SAMSUNG].rename(columns={"away": "opponent"})
    samsung = samsung.sort_values(["date", "start_kst"])[COLUMNS]
    samsung.to_csv(OUTPUT_PATH, index=False, encoding="utf-8")

    print(f"Read {len(files)} files, {len(games)} games -> {len(samsung)} Samsung home games "
          f"({samsung['played'].sum()} played) -> {OUTPUT_PATH.relative_to(ROOT)}")
    print("Played, by year, game type and stadium:")
    played = samsung[samsung["played"]]
    print(played.groupby([pd.to_datetime(played["date"]).dt.year.rename("year"), "game_type", "stadium"])
          .size().unstack(fill_value=0).to_string())


if __name__ == "__main__":
    main()
