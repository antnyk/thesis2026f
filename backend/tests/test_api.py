"""API tests. Run from the project root or backend/:  uv run pytest backend/tests -v"""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from app.predictor import HOURS

REPO_ROOT = Path(__file__).resolve().parents[2]
LABELS = {"less", "usual", "busier"}
ORDINARY_DAY = "2026-11-10"  # Tuesday, no holiday
CHUSEOK = "2026-09-25"
GAME_DAY = "2026-04-10"  # Friday, Samsung home game in Daegu at 18:30
DONGDAEGU = 1350

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["model"].startswith("xgb_metro_")

def test_stations(client):
    stations = client.get("/stations").json()
    assert len(stations) == 94
    assert len({s["station_id"] for s in stations}) == 94
    # Every station is somewhere in Daegu / 경산
    for s in stations:
        assert 35.7 < s["lat"] < 36.0 and 128.4 < s["lon"] < 128.9, s

def test_lines(client):
    r = client.get("/lines")
    assert r.status_code == 200
    assert "max-age" in r.headers["cache-control"]
    lines = r.json()["features"]
    # The three lines in their official colours, each with a route
    assert {l["properties"]["line"]: l["properties"]["colour"] for l in lines} == \
           {1: "#D93F5C", 2: "#00AA80", 3: "#FFB100"}
    for l in lines:
        assert l["geometry"]["type"] == "MultiLineString" and l["geometry"]["coordinates"]

def test_predict_one_day(client):
    r = client.get("/predict", params={"station_id": DONGDAEGU, "date": ORDINARY_DAY})
    assert r.status_code == 200
    body = r.json()
    assert body["holiday"] is None
    assert [h["hour"] for h in body["hours"]] == HOURS
    for h in body["hours"]:
        assert h["predicted"] >= 0
        assert h["label"] in LABELS

def test_holiday_name(client):
    body = client.get("/predict", params={"station_id": DONGDAEGU, "date": CHUSEOK}).json()
    assert body["holiday"] == "추석"

def test_game(client):
    body = client.get("/predict", params={"station_id": DONGDAEGU, "date": GAME_DAY}).json()
    assert body["game"] == {"type": "regular", "start": "18:30"}
    assert client.get("/predict", params={"station_id": DONGDAEGU, "date": ORDINARY_DAY}).json()["game"] is None
    assert client.get("/network", params={"date": GAME_DAY, "hour": 21}).json()["game"]["start"] == "18:30"

def test_game_evening_is_busier(client):
    # 수성알파시티 (2380) next to the ballpark: the evening crowd after an 18:30 game is well above usual
    hours = client.get("/predict", params={"station_id": 2380, "date": GAME_DAY}).json()["hours"]
    assert next(h for h in hours if h["hour"] == 21)["label"] == "busier"

def test_network(client):
    r = client.get("/network", params={"date": ORDINARY_DAY, "hour": 8})
    assert r.status_code == 200
    stations = r.json()["stations"]
    all_ids = {s["station_id"] for s in client.get("/stations").json()}
    assert {s["station_id"] for s in stations} == all_ids
    assert all(s["label"] in LABELS for s in stations)

def test_network_matches_predict(client):
    # The map and one station's day view must show the same number
    network = client.get("/network", params={"date": ORDINARY_DAY, "hour": 8}).json()["stations"]
    day = client.get("/predict", params={"station_id": DONGDAEGU, "date": ORDINARY_DAY}).json()["hours"]
    assert next(s for s in network if s["station_id"] == DONGDAEGU)["predicted"] == \
           next(h for h in day if h["hour"] == 8)["predicted"]

def test_unknown_station(client):
    r = client.get("/predict", params={"station_id": 9999, "date": ORDINARY_DAY})
    assert r.status_code == 404

@pytest.mark.parametrize("day, status", [("2023-01-01", 200), ("2027-12-31", 200),
                                         ("2022-12-31", 422), ("2028-01-01", 422), ("2026-13-01", 422)])
def test_date_range(client, day, status):
    # Only days the holiday file covers, otherwise the holiday features would be wrong
    assert client.get("/predict", params={"station_id": DONGDAEGU, "date": day}).status_code == status

@pytest.mark.parametrize("hour, status", [(5, 200), (23, 200), (4, 422), (24, 422)])
def test_hour_range(client, hour, status):
    assert client.get("/network", params={"date": ORDINARY_DAY, "hour": hour}).status_code == status

def test_cors(client):
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    other = client.get("/health", headers={"Origin": "https://example.com"})
    assert "access-control-allow-origin" not in other.headers

def test_same_predictions_as_evaluation(client):
    """The API must build the features exactly like src/evaluation/metrics.py.

    If they differ, the predictions are wrong without any error, so this compares the two directly.
    Needs the raw data and scikit-learn, so it only runs on the development machine.
    """
    pytest.importorskip("sklearn")
    if not (REPO_ROOT / "data" / "raw" / "stationsUsage").exists():
        pytest.skip("no raw data")
    sys.path.insert(0, str(REPO_ROOT / "src" / "evaluation"))
    import metrics

    predictor = client.app.state.predictor
    model, meta = metrics.loadModel(predictor.model_path)
    _, test = metrics.loadData(meta)
    # An ordinary day, 추석, a baseball holiday at 수성알파시티, New Year's Day at 용지, an 18:30 game evening
    for station_id, day in [(1350, date(2026, 3, 10)), (1350, date(2026, 9, 25)),
                            (2380, date(2026, 5, 5)), (3410, date(2026, 1, 1)), (2380, date(2026, 4, 10))]:
        rows = test[(test["station_id"].astype(int) == station_id) & (test["datetime"].dt.date == day)]
        expected = model.predict(rows[meta["features"]])
        api = predictor.predict([station_id], day, hours=rows["datetime"].dt.hour.tolist())["predicted"].to_numpy()
        np.testing.assert_allclose(api, expected, rtol=1e-5, err_msg=f"{station_id} {day}")
