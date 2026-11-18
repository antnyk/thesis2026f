import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score

ROOT = Path(__file__).resolve().parents[2]  # src/evaluation/ -> project root
MODEL_DIR = ROOT / 'models'
REPORTS_DIR = ROOT / 'reports'

sys.path.append(str(ROOT / 'src' / 'processing'))
from metro_data import load_metro, clean_metro
from holiday_data import load_holidays, add_holiday_features
from baseball_data import load_games, add_game_features
from features import createFeatures
from busyness import build_usual, busyness_label, LIMITS, LABELS, MIN_USUAL

# Busyness limits to compare, from wide (only big changes get a label) to narrow
LIMIT_OPTIONS = [(0.6, 1.4), (0.7, 1.3), (0.75, 1.25), (0.8, 1.2), (0.85, 1.15), (0.9, 1.1)]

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
    # Older models don't use these columns, they only pick meta['features']
    df = add_game_features(df, *load_games(ROOT / 'data' / 'raw' / 'baseball'))
    # Same categories as in training, otherwise the category codes don't match the model
    df = createFeatures(df, meta['categories'])
    # Training years are only needed for the baseline
    trainPart = df[(df['datetime'] >= meta['trainStart']) & (df['datetime'] < meta['testStart'])]
    test = df[df['datetime'] >= meta['testStart']].copy()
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
    # Samsung home game in Daegu that day (played games only, the same the model sees): type and start time.
    # start = middle of the hour - offset; on a doubleheader day the first game
    games = test[test['game_type'].astype(str) != '']
    start = games['datetime'].dt.hour + 0.5 - games['game_offset']
    games = games.assign(start=start).groupby(games['datetime'].dt.date).agg(
        gameType=('game_type', 'first'), start=('start', 'min'))
    gameText = games['gameType'].astype(str) + ' ' + games['start'].map(lambda h: f"{int(h):02d}:{round(h % 1 * 60):02d}")
    daily['game'] = gameText.reindex(daily.index).fillna('')
    worst = daily.reindex(daily['errorPct'].abs().sort_values(ascending=False).index).head(n)
    return worst.rename_axis('date').reset_index()

def contingency(forecast, observed):
    # Rows = forecast category x_i, columns = observed category y_j, cells = counts n(x_i, y_j)
    return pd.crosstab(pd.Categorical(forecast, LABELS), pd.Categorical(observed, LABELS), dropna=False)

def gerritySkill(table):
    """Gerrity skill score for ordered categories (Gerrity 1992, CAWCR forecast verification).

    1 = perfect and 0 = no better than chance, and it uses the order
    less < usual < busier: mixing up less and busier costs more than being off by one, and hits
    in the rarer categories are worth more than hits in usual.
    """
    n = table.to_numpy()
    total = n.sum()
    k = len(n)
    # a_r from the cumulative share of observations up to category r
    cumulative = np.cumsum(n.sum(axis=0)) / total
    a = (1 - cumulative[:-1]) / cumulative[:-1]
    # Scoring matrix s_ij, symmetric
    s = np.empty((k, k))
    for i in range(k):
        for j in range(i, k):
            s[i, j] = s[j, i] = (np.sum(1 / a[:i]) - (j - i) + np.sum(a[j:])) / (k - 1)
    return (n * s).sum() / total

def labelTest(trainPart, test, pred, meta):
    """How well the model's less / usual / busier label matches the label of what actually happened."""
    target = meta['target']
    # "Usual" from the 12 months before the test period, so it never contains the days it is tested against
    usual = build_usual(trainPart, end=meta['testStart'])
    keys = ['station_id', 'dayofweek', 'hour']
    part = test.assign(prediction=pred).join(usual.set_index(keys)['usual'], on=keys)
    # Quiet hours are always "usual" in the API, they would only make every option look equally good
    part = part[part['usual'] >= MIN_USUAL]
    isHoliday = part['holiday_name'].astype(str).replace('nan', '') != ''

    rows = []
    for limits in LIMIT_OPTIONS:
        row = {'limits': limits}
        for name, sub in [('ordinary', part[~isHoliday]), ('holiday', part[isHoliday])]:
            predLabel = busyness_label(sub['prediction'], sub['usual'], limits)
            actualLabel = busyness_label(sub[target], sub['usual'], limits)
            for label in LABELS:
                row[f'{name} {label}'] = np.mean(predLabel == label) * 100
            row[f'{name} agree'] = np.mean(predLabel == actualLabel) * 100
            table = contingency(predLabel, actualLabel)
            row[f'{name} GSS'] = gerritySkill(table)
        rows.append(row)

    # Contingency table for the limits in use, laid out like in forecast verification
    # (CAWCR, multi-category forecasts): rows = forecast category, columns = observed category, counts
    confusion = {}
    for name, sub in [('Ordinary days', part[~isHoliday]), ('Holidays', part[isHoliday])]:
        confusion[name] = contingency(busyness_label(sub['prediction'], sub['usual']),
                                      busyness_label(sub[target], sub['usual']))
    return pd.DataFrame(rows), confusion, len(part[~isHoliday]), len(part[isHoliday])

def labelReport(labels, confusion, nOrdinary, nHoliday):
    def score(r, column):
        # The best score of the group in bold
        text = f"{r[column]:.3f}"
        return f"**{text}**" if r[column] == labels[column].max() else text
    def cells(r, name):
        return (" | ".join(f"{r[f'{name} {c}']:.1f}" for c in LABELS + ['agree'])
                + f" | {score(r, f'{name} GSS')}")
    rows = [f"| {r['limits'][0]:.2f} / {r['limits'][1]:.2f} | {cells(r, 'ordinary')} | {cells(r, 'holiday')} |"
            for r in labels.to_dict('records')]
    tables = []
    for name, cm in confusion.items():
        # n(x_i, y_j) in the cells, N(x_i) row totals, N(y_j) column totals, N all
        lines = [f"| predicted \\ actual | {' | '.join(LABELS)} | N(x_i) |", "|---|---|---|---|---|"]
        lines += [f"| {f} | " + " | ".join(f"{cm.loc[f, o]:,}" for o in LABELS) + f" | {cm.loc[f].sum():,} |"
                  for f in LABELS]
        lines.append("| N(y_j) | " + " | ".join(f"{cm[o].sum():,}" for o in LABELS) + f" | N = {cm.values.sum():,} |")
        tables.append(f"**{name}**, number of station-hours\n\n" + '\n'.join(lines))
    return f"""## Busyness labels

The API labels each hour less than usual / usual / busier than usual by prediction / usual, where usual is the
mean of ordinary days for the same station, weekday and hour. Here usual comes from the 12 months before the test
period, and the predicted label is compared with the label of the actual ridership. Hours with usual under
{MIN_USUAL} riders are left out (the API always calls them usual): {nOrdinary:,} ordinary and {nHoliday:,} holiday station-hours.

Label shares in % of the predicted labels; agree = predicted label is the same as the actual one (%);
GSS = Gerrity skill score, agree compared with chance (1 = perfect, 0 = no better than chance) where
less < usual < busier is an order: mixing up less and busier costs more than being off by one, and hits in the
rare categories count more. Best of each in bold.

| Limits | Ordinary: less | usual | busier | agree | GSS | Holidays: less | usual | busier | agree | GSS |
|---|---|---|---|---|---|---|---|---|---|---|
""" + '\n'.join(rows) + f"""

Contingency tables with the limits in use ({LIMITS[0]:.2f} / {LIMITS[1]:.2f}), as in multi-category forecast
verification: n(x_i, y_j) = station-hours with predicted label i and actual label j. The diagonal over N is agree.

""" + '\n\n'.join(tables) + '\n'

def makeReport(path, meta, modelScores, baseScores, worst, labels):
    # Markdown so the report reads as a formatted page on GitHub and in VS Code
    rows = [f"| {r.date} | {r.weekday} | {r.holiday if pd.notna(r.holiday) else ''} | {r.game} "
            f"| {r.actual:,.0f} | {r.predicted:,.0f} | {r.errorPct:+.1f} |"
            for r in worst.itertuples()]
    # How much smaller the model's error is than the baseline's
    better = {k: (baseScores[k] - modelScores[k]) / baseScores[k] * 100 for k in ['RMSE', 'MAE']}
    return f"""# {path.stem}

Model file: `{path.name}`
Features: {', '.join(meta['features'])}
Trained on {meta['trainStart']} .. {meta['testStart']} (exclusive), tested from {meta['testStart']}
Best params: {meta['bestParams']}, rounds: {meta['bestRound']}, validation RMSE: {meta['validRMSE']:.2f}
Game-hour year decay: {f"{meta['yearDecay']:.2f}" if 'yearDecay' in meta else 'none (all years equal)'}

## Test results

Baseline: average ridership for the same station, hour and weekday in the training years.

| | RMSE | MAE | R² |
|---|---|---|---|
| Model | {modelScores['RMSE']:.2f} | {modelScores['MAE']:.2f} | {modelScores['R2']:.4f} |
| Baseline | {baseScores['RMSE']:.2f} | {baseScores['MAE']:.2f} | {baseScores['R2']:.4f} |
| Model's error smaller by | {better['RMSE']:.1f} % | {better['MAE']:.1f} % | |

## Worst predicted days

All stations combined, sorted by the size of the error in percent. Baseball game: a played Samsung home game
in Daegu that day, its type and start time.

| Date | Weekday | Holiday | Baseball game | Actual | Predicted | Error % |
|---|---|---|---|---|---|---|
""" + '\n'.join(rows) + '\n\n' + labels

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

    labels, confusion, nOrdinary, nHoliday = labelTest(trainPart, test, pred, meta)
    print("\nBusyness labels (% of predicted labels, agree = same as the actual label):")
    print(labels.round(1).to_string(index=False))

    REPORTS_DIR.mkdir(exist_ok=True)
    reportPath = REPORTS_DIR / f'{path.stem}.md'
    report = makeReport(path, meta, modelScores, baseScores, worst, labelReport(labels, confusion, nOrdinary, nHoliday))
    reportPath.write_text(report, encoding='utf-8')
    print(f"\nSaved {reportPath.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
