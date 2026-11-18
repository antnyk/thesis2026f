"""The Odds API part, with made-up answers: no key, no network and no model needed."""
import pandas as pd

from app.upcoming import UpcomingGames, merge_games, parse_events

EVENTS = [
    # 09:30 UTC = 18:30 in Korea
    {"commence_time": "2027-04-06T09:30:00Z", "home_team": "Samsung Lions", "away_team": "NC Dinos"},
    # Samsung away: not a game in Daegu
    {"commence_time": "2027-04-06T09:30:00Z", "home_team": "LG Twins", "away_team": "Samsung Lions"},
    # 15:00 UTC = 00:00 the next day in Korea, the date must follow Korean time
    {"commence_time": "2027-04-07T15:00:00Z", "home_team": "Samsung Lions", "away_team": "KT Wiz"},
]


def test_parse_events_korean_time_and_home_games_only():
    games = parse_events(EVENTS)
    assert games["date"].dt.strftime("%Y-%m-%d").tolist() == ["2027-04-06", "2027-04-08"]
    assert games["start_kst"].tolist() == ["18:30", "00:00"]
    assert games["start"].tolist() == [18.5, 0.0]
    assert set(games["game_type"]) == {"regular"}


def test_schedule_wins_on_its_own_days():
    schedule = pd.DataFrame({"date": [pd.Timestamp("2027-04-06")], "start": [17.0], "start_kst": ["17:00"],
                             "game_type": ["regular"]})
    # 04-06 is in the schedule (17:00), 04-08 isn't; a Pohang or rained-out day would also be in schedule_days
    merged = merge_games(schedule, {pd.Timestamp("2027-04-06")}, parse_events(EVENTS))
    assert merged["start_kst"].tolist() == ["17:00", "00:00"]


def test_without_key_nothing_is_fetched():
    def fail():
        raise AssertionError("must not call the API without a key")
    upcoming = UpcomingGames(api_key="", fetch=fail)
    assert not upcoming.enabled and upcoming.games().empty


def test_failing_api_keeps_predictions_going():
    calls = []
    def broken():
        calls.append(1)
        raise OSError("network down")
    upcoming = UpcomingGames(api_key="test", fetch=broken)
    assert upcoming.games().empty
    # The failure is remembered, the next request doesn't call the API again right away
    upcoming.games()
    assert len(calls) == 1


def test_games_are_kept_between_requests():
    calls = []
    def ok():
        calls.append(1)
        return EVENTS
    upcoming = UpcomingGames(api_key="test", fetch=ok)
    assert len(upcoming.games()) == 2 and len(upcoming.games()) == 2
    assert len(calls) == 1
