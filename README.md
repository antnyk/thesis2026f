# Thesis 2026 Autumn / Opinnäytetyö 2026 Syksy

### Main idea
Predicting Daegu metro network busyness per station and hour, with holidays and baseball games along with other features

An XGBoost model predicts the riders (boarding + alighting) at every station for every hour from 05:00 to 24:00, while the metro runs. The API compares
the prediction with a usual day at the same station, weekday and hour and labels the hour **less than usual**, **usual** or
**busier than usual**. The frontend shows the labels on a map of Daegu.

### Results
Final model `xgb_metro_20261111_054547`, tested on 2026-01-01 – 2026-09-30, which was not used in training.
Riders per station and hour.

| | RMSE | MAE | R² |
|---|---|---|---|
| Model | 86.0 | 42.0 | 0.969 |
| Baseline (average of the same station, hour and weekday) | 138.6 | 62.4 | 0.920 |

The model's error is **38 % smaller** (RMSE). Full results, the worst predicted days and the busyness labels:
[reports/xgb_metro_20261111_054547.md](reports/xgb_metro_20261111_054547.md)

### Structure
- backend -> API, communication with the deployed model
- data -> data files (not in git, see [Data](#data))
- frontend -> simple frontend with stations you can click
- models -> finished models (not in git)
- notebooks -> data exploration, early experiments, the training run on Kaggle and analysis of the final model
- reports -> test results and figures for each model, made by `src/evaluation`
- src -> data fetching, data filtering, model training, evaluation
- tests -> tests for the data processing (the API's tests are in `backend/tests`)

## Setup
Python 3.13 and Node.js. From the project root:
```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
nbstripout --install
```
`nbstripout --install` clears notebook outputs when committing. It's a git setting, so every new clone needs it once.

## Data
The raw data files are not in git. They go to `data/raw/`:

| Folder | What | Where from |
|---|---|---|
| `stationsUsage/` | Riders per station, day and hour, boarding and alighting | 대구교통공사 역별일별시간별승하차인원현황 files from [data.go.kr](https://www.data.go.kr), one per year |
| `holidays/` | Korean public holidays | `src/fetch/fetch_korea_holidays.py` (data.go.kr API) |
| `baseball/` | Samsung Lions home games | Copied by hand from koreabaseball.com, then `src/processing/parse_kbo_schedule.py` |
| `stationReference/` | Station coordinates and line routes | `src/fetch/fetch_station_coords.py` and `src/fetch/fetch_metro_lines.py` (OpenStreetMap, © OpenStreetMap contributors) |
| `asos/` | Hourly weather | `src/fetch/fetch_asos_weather.py` (data.go.kr API). Only used in the early experiments |

Then build the tables the API needs (`backend/app/data/`):
```
python src/processing/build_backend_data.py
```

## Training and evaluation
```
python src/training/train.py         # tune, train, save to models/
python src/evaluation/metrics.py     # test results -> reports/<model>.md
python src/evaluation/plots.py       # figures -> reports/figures/
```
The final model was trained on Kaggle with a GPU and 100 Optuna trials:
[notebooks/training/kaggle_train.ipynb](notebooks/training/kaggle_train.ipynb). `train.py` does the same locally, its
`N_TRIALS` is low for testing. Evaluation always uses the newest model in `models/`.

Tests: `pytest`

## Running locally
Backend, from the `backend` folder (uses the newest model in `models/`, API docs at http://localhost:8080/docs):
```
uvicorn app.main:app --reload --port 8080
```
Frontend, from the `frontend` folder, opens at http://localhost:5173 (see [frontend/README.md](frontend/README.md)):
```
npm install
npm run dev
```
http://localhost:5173/demo.html shows the map fixed at 2026-05-05 13:00, a holiday (어린이날) with a home game at 14:00,
where all three busyness levels show. It's only on the dev server, the build doesn't include it.

## Docker
The backend image, built from the project root with the model in it:
```
docker build -t metro-api .
docker run -p 8080:8080 metro-api
```
The model is set with `--build-arg MODEL=xgb_metro_...` (default: the final model). The API runs on Google Cloud Run.

# .env
Data.go.kr service key as: DATA_GO_KR_SERVICE_KEY

All environment variables:

| Variable | Used by | What |
|---|---|---|
| `DATA_GO_KR_SERVICE_KEY` | `src/fetch` | data.go.kr API key for the holidays and the weather, read from `.env` |
| `ODDS_API_KEY` | backend | Optional. Coming games from The Odds API for the days the hand-copied schedule doesn't cover yet |
| `MODEL_PATH` | backend | Optional. The model file, default the newest in `models/` (the Docker image sets it) |
| `ALLOWED_ORIGINS` | backend | Optional. The frontend addresses allowed to call the API, comma separated. Default: the local dev servers |
| `VITE_API_URL` | frontend | The API address, in `frontend/.env.local` |
