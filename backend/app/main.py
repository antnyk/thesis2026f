"""Daegu metro busyness API.

Run locally from the backend folder:  uvicorn app.main:app --reload   (docs at http://127.0.0.1:8000/docs)
"""
import os
from contextlib import asynccontextmanager
from datetime import date as Date
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .predictor import Predictor

Label = Literal["less", "usual", "busier"]

class Station(BaseModel):
    station_id: int
    station_name: str
    name_ko: str
    name_en: str
    line: int
    lat: float
    lon: float

class HourPrediction(BaseModel):
    hour: int
    predicted: int
    usual: float | None  # None when there is no usual for that hour
    label: Label

class StationPrediction(BaseModel):
    station_id: int
    predicted: int
    usual: float | None
    label: Label

class Game(BaseModel):
    # A Samsung Lions home game in Daegu that day
    type: Literal["preseason", "regular", "postseason"]
    start: str  # "18:30", Korean time

class StationDay(BaseModel):
    station_id: int
    date: Date
    holiday: str | None
    game: Game | None
    hours: list[HourPrediction]

class NetworkHour(BaseModel):
    date: Date
    hour: int
    holiday: str | None
    game: Game | None
    stations: list[StationPrediction]

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Model and tables are loaded once when the server starts, not on every request
    app.state.predictor = Predictor()
    yield

app = FastAPI(title="Daegu metro busyness", version="1.0", lifespan=lifespan)

# The frontend's address, comma separated. Local dev servers by default
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS.split(","), allow_methods=["GET"], allow_headers=["*"])

def check_date(predictor, day):
    if not predictor.covers(day):
        raise HTTPException(422, f"No holiday data for {day}, predictions are available for "
                                 f"{predictor.first_day} .. {predictor.last_day}")

@app.get("/health")
def health(request: Request):
    p = request.app.state.predictor
    # odds_api: whether coming games are fetched from The Odds API (ODDS_API_KEY set) and how many it lists
    return {"status": "ok", "model": p.model_name,
            "odds_api": {"enabled": p.upcoming.enabled, "games": len(p.upcoming.games())}}

# Stations and lines only change when a new image is deployed, so the browser may keep them for a day
STATIC_CACHE = "public, max-age=86400"

@app.get("/stations", response_model=list[Station])
def stations(request: Request, response: Response):
    response.headers["Cache-Control"] = STATIC_CACHE
    return request.app.state.predictor.stations.to_dict("records")

@app.get("/lines")
def lines(request: Request, response: Response):
    """The metro lines as GeoJSON for the map: one feature per line, with its colour in "colour"."""
    response.headers["Cache-Control"] = STATIC_CACHE
    return request.app.state.predictor.lines

@app.get("/predict", response_model=StationDay)
def predict(request: Request, station_id: int, date: Date):
    """One station's whole day, hours 5-23."""
    p = request.app.state.predictor
    if station_id not in p.station_ids:
        raise HTTPException(404, f"Unknown station_id {station_id}, see /stations")
    check_date(p, date)
    hours = p.records(p.predict([station_id], date))
    return {"station_id": station_id, "date": date, "holiday": p.holiday_name(date), "game": p.game(date),
            "hours": hours}

@app.get("/network", response_model=NetworkHour)
def network(request: Request, date: Date, hour: int = Query(ge=5, le=23)):
    """All stations at one hour, for colouring the map."""
    p = request.app.state.predictor
    check_date(p, date)
    stations = p.records(p.predict(sorted(p.station_ids), date, hours=[hour]))
    return {"date": date, "hour": hour, "holiday": p.holiday_name(date), "game": p.game(date),
            "stations": stations}
