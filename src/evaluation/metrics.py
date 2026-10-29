import json
import re
import sys
from pathlib import Path

import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score

ROOT = Path(__file__).resolve().parents[2]  # src/evaluation/ -> project root
MODEL_DIR = ROOT / 'models'
REPORTS_DIR = ROOT / 'reports'

sys.path.append(str(ROOT / 'src' / 'processing'))
sys.path.append(str(ROOT / 'src' / 'training'))
from metro_data import load_metro, clean_metro
from holiday_data import load_holidays, add_holiday_features
from train import createFeatures

def latestModel():
    # Only xgb_metro_YYYYMMDD_HHMMSS.ubj/.json, not the _meta/_test files
    models = [p for p in MODEL_DIR.glob('xgb_metro_*')
              if p.suffix in ('.ubj', '.json') and re.fullmatch(r'xgb_metro_\d{8}_\d{6}', p.stem)]
    if not models:
        raise FileNotFoundError(f"No trained models in {MODEL_DIR}, run src/training/train.py first")
    # The timestamp sorts in time order, so the last one is the newest
    return sorted(models)[-1]

def loadModel(path):
    model = xgb.XGBRegressor()
    model.load_model(path)
    with open(path.with_name(f'{path.stem}_meta.json'), encoding='utf-8') as f:
        meta = json.load(f)
    return model, meta

def loadData(meta):
    df = clean_metro(load_metro(ROOT / 'data' / 'raw' / 'stationsUsage'))
    df = add_holiday_features(df, load_holidays(ROOT / 'data' / 'raw' / 'holidays'))
    df = createFeatures(df)
    # Training years are only needed for the baseline
    trainPart = df[(df['datetime'] >= meta['trainStart']) & (df['datetime'] < meta['testStart'])]
    test = df[df['datetime'] >= meta['testStart']].copy()
    # Same categories as in training, otherwise the category codes don't match the model
    for c, cats in meta['categories'].items():
        test[c] = pd.Categorical(test[c], categories=cats)
    return trainPart, test

def baseline(trainPart, test, target):
    # No machine learning: average ridership per station x hour x weekday in the training years
    keys = ['station_id', 'hour', 'dayofweek']
    avg = trainPart.groupby(keys, observed=True)[target].mean().rename('baseline')
    basePred = test.join(avg, on=keys)['baseline']
    # A station x hour x weekday missing from training gets the overall average
    return basePred.fillna(trainPart[target].mean()).to_numpy()

def scores(y, pred):
    return {'RMSE': mean_squared_error(y, pred) ** 0.5, 'MAE': mean_absolute_error(y, pred), 'R2': r2_score(y, pred)}

def worstDays(test, pred, target, n=10):
    # All stations combined per day, the days where the model is furthest off in percent
    daily = (test.assign(prediction=pred)
             .groupby(test['datetime'].dt.date)
             .agg(actual=(target, 'sum'), predicted=('prediction', 'sum'), holiday=('holiday_name', 'first')))
    daily['errorPct'] = (daily['predicted'] - daily['actual']) / daily['actual'] * 100
    daily['weekday'] = pd.to_datetime(daily.index).day_name()
    worst = daily.reindex(daily['errorPct'].abs().sort_values(ascending=False).index).head(n)
    return worst.rename_axis('date').reset_index()

def makeReport(path, meta, modelScores, baseScores, worst):
    # Markdown so the report reads as a formatted page on GitHub and in VS Code
    rows = [f"| {r.date} | {r.weekday} | {r.holiday if pd.notna(r.holiday) else ''} "
            f"| {r.actual:,.0f} | {r.predicted:,.0f} | {r.errorPct:+.1f} |"
            for r in worst.itertuples()]
    # How much smaller the model's error is than the baseline's
    better = {k: (baseScores[k] - modelScores[k]) / baseScores[k] * 100 for k in ['RMSE', 'MAE']}
    return f"""# {path.stem}

Model file: `{path.name}`
Features: {', '.join(meta['features'])}
Trained on {meta['trainStart']} .. {meta['testStart']} (exclusive), tested from {meta['testStart']}
Best params: {meta['bestParams']}, rounds: {meta['bestRound']}, validation RMSE: {meta['validRMSE']:.2f}

## Test results

Baseline: average ridership for the same station, hour and weekday in the training years.

| | RMSE | MAE | R² |
|---|---|---|---|
| Model | {modelScores['RMSE']:.2f} | {modelScores['MAE']:.2f} | {modelScores['R2']:.4f} |
| Baseline | {baseScores['RMSE']:.2f} | {baseScores['MAE']:.2f} | {baseScores['R2']:.4f} |
| Model's error smaller by | {better['RMSE']:.1f} % | {better['MAE']:.1f} % | |

## Worst predicted days

All stations combined, sorted by the size of the error in percent.

| Date | Weekday | Holiday | Actual | Predicted | Error % |
|---|---|---|---|---|---|
""" + '\n'.join(rows) + '\n'

def main():
    path = latestModel()
    model, meta = loadModel(path)
    trainPart, test = loadData(meta)

    y = test[meta['target']]
    pred = model.predict(test[meta['features']])
    modelScores = scores(y, pred)
    baseScores = scores(y, baseline(trainPart, test, meta['target']))
    print(f"Model: {path.name}")
    print(f"Test results: \nRMSE: {modelScores['RMSE']:.2f}  MAE: {modelScores['MAE']:.2f}  R²: {modelScores['R2']:.4f}")
    print(f"Baseline: \nRMSE: {baseScores['RMSE']:.2f}  MAE: {baseScores['MAE']:.2f}  R²: {baseScores['R2']:.4f}")

    worst = worstDays(test, pred, meta['target'])
    print("\nWorst predicted days:")
    print(worst.to_string(index=False))

    REPORTS_DIR.mkdir(exist_ok=True)
    reportPath = REPORTS_DIR / f'{path.stem}.md'
    reportPath.write_text(makeReport(path, meta, modelScores, baseScores, worst), encoding='utf-8')
    print(f"\nSaved {reportPath.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
