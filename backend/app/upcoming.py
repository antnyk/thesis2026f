"""Coming Samsung Lions home games from The Odds API (the-odds-api.com), for the days the hand-copied
KBO schedule (samsung_home_games.csv) doesn't cover yet.

The /events call returns only games bookmakers already list, about one or two weeks ahead, and it doesn't
use the free plan's monthly credits. The hand-copied schedule always wins on a day it has: it knows the
stadium (Pohang games don't bring riders to the Daegu metro), cancelled games and the game type. The Odds
API knows none of these, so its games are taken as regular season games in Daegu.

The key comes from the ODDS_API_KEY environment variable. Without it, or if the API fails, the API simply
uses the schedule file only.
"""
import json
import logging
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import pandas as pd

URL = "https://api.the-odds-api.com/v4/sports/baseball_kbo/events"
HOME_TEAM = "Samsung Lions"
KST = timezone(timedelta(hours=9))
# The list changes when games are added or rained out; a few times a day is plenty
REFRESH_SECONDS = 6 * 3600
COLUMNS = ["date", "start", "start_kst", "game_type"]

log = logging.getLogger(__name__)


def parse_events(events):
    """Samsung home games from the /events answer, in the same columns as baseball_data.load_games.

    commence_time is UTC, the model works in Korean time: "2027-04-06T09:30:00Z" is 18:30 on 2027-04-06.
    """
    rows = []
    for e in events:
        if e.get("home_team") != HOME_TEAM:
            continue
        start = datetime.fromisoformat(e["commence_time"].replace("Z", "+00:00")).astimezone(KST)
        rows.append({"date": pd.Timestamp(start.date()), "start": start.hour + start.minute / 60,
                     "start_kst": f"{start:%H:%M}", "game_type": "regular"})
    return pd.DataFrame(rows, columns=COLUMNS)


def merge_games(schedule, schedule_days, upcoming):
    """The schedule's games plus the coming games on days the schedule doesn't have.

    schedule_days: every day in the schedule file, also Pohang and cancelled games, so the API can't
    put back a game the schedule knows was elsewhere or rained out.
    """
    extra = upcoming[~upcoming["date"].isin(schedule_days)]
    if extra.empty:
        return schedule
    return pd.concat([schedule, extra], ignore_index=True).sort_values(["date", "start"], ignore_index=True)


class UpcomingGames:
    """The coming games, fetched at most every REFRESH_SECONDS and kept in memory between requests."""

    def __init__(self, api_key=None, fetch=None):
        self.api_key = api_key if api_key is not None else os.environ.get("ODDS_API_KEY", "")
        self._fetch = fetch or self._get
        self._games = pd.DataFrame(columns=COLUMNS)
        self._fetched_at = -math.inf

    @property
    def enabled(self):
        return bool(self.api_key)

    def _get(self):
        url = f"{URL}?{urllib.parse.urlencode({'apiKey': self.api_key})}"
        request = urllib.request.Request(url, headers={"User-Agent": "daegu-metro-busyness"})
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.load(response)

    def games(self):
        if not self.enabled:
            return self._games
        if time.monotonic() - self._fetched_at >= REFRESH_SECONDS:
            try:
                self._games = parse_events(self._fetch())
            except Exception as e:  # network, quota, a changed answer: keep the last list, predictions go on
                log.warning("The Odds API failed, using the last list of coming games: %s", e)
            # Also after a failure, so a broken API isn't called again on every request
            self._fetched_at = time.monotonic()
        return self._games
