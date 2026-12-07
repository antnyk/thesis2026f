import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')  # only saving files, no window
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

ROOT = Path(__file__).resolve().parents[2]  # src/evaluation/ -> project root
REPORTS_DIR = ROOT / 'reports'
FIGURES_DIR = REPORTS_DIR / 'figures'
FIGURES_HEADING = '## Figures'
# Station names today, Korean and romanised (built by src/processing/build_backend_data.py)
STATIONS_CSV = ROOT / 'backend' / 'app' / 'data' / 'stations.csv'

sys.path.append(str(Path(__file__).resolve().parent))
from metrics import latestModel, loadModel, loadData, baseline
from busyness import build_usual, LIMITS, MIN_USUAL

# Ordinary week (no holidays) and the 설날 week with the marathon Sunday 2026-02-22
NORMAL_WEEK = ('2026-03-09', '2026-03-15')
SEOLLAL_WEEK = ('2026-02-16', '2026-02-22')
WEEKDAYS = ['ma', 'ti', 'ke', 'to', 'pe', 'la', 'su']

# DejaVu Sans (the default) can't draw Hangul, the Korean font is used for station and holiday names
plt.rcParams['font.family'] = ['DejaVu Sans', 'Noto Sans CJK KR']
# Grid lines behind the bars, not on top of them
plt.rcParams['axes.axisbelow'] = True

def stampModel(fig, text):
    # Model name small and light under the plot's bottom right corner, below the tick labels, so a figure
    # can always be traced to its model. Tied to the plot area (the last axes), not the figure edge,
    # so it doesn't widen the saved image
    # Below the x axis title if there is one, so a long name can't run over it
    ax = fig.axes[-1]
    ax.annotate(text, xy=(1, 0), xycoords='axes fraction', xytext=(0, -32 if ax.get_xlabel() else -20),
                textcoords='offset points', ha='right', va='top', fontsize=7, color='grey', alpha=0.7)

def thousands(ax):
    ax.yaxis.set_major_formatter(lambda x, _: f"{x / 1000:.0f}k")

def actualVsPredicted(test, pred, target, start, end, title):
    # 1 and 2: does the model follow the daily rhythm, all stations summed per hour
    hourly = (test.assign(prediction=pred)
              .groupby('datetime')[[target, 'prediction']].sum()
              .loc[start:f'{end} 23:00'])

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(hourly.index, hourly[target], color='blue', linewidth=1.5, label="Toteutunut")
    ax.plot(hourly.index, hourly['prediction'], color='red', linewidth=1.5, linestyle="--", label="Ennuste")

    # Holiday names under the day, so the reader knows why a day looks different
    names = test.groupby(test['datetime'].dt.normalize())['holiday_name'].first()
    for day in pd.date_range(start, end):
        if names.get(day, '') not in ('', None):
            ax.text(day + pd.Timedelta(hours=14), 0, names[day], ha='center', va='bottom')

    # A tick and the date for every day
    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_major_formatter(lambda x, _: f"{WEEKDAYS[mdates.num2date(x).weekday()]} {mdates.num2date(x):%d.%m.}")
    ax.set_title(f"{title}, {pd.Timestamp(start):%d.%m.} – {pd.Timestamp(end):%d.%m.%Y}")
    ax.set_ylabel("Nousut + poistumiset per tunti")
    thousands(ax)
    ax.legend(loc="upper right")
    ax.grid()
    return fig

def dailyError(test, pred, target):
    # 3: are the errors random or clustered on holidays and events
    daily = (test.assign(prediction=pred)
             .groupby(test['datetime'].dt.normalize())
             .agg(actual=(target, 'sum'), predicted=('prediction', 'sum'), holiday=('holiday_name', 'first')))
    daily['errorPct'] = (daily['predicted'] - daily['actual']) / daily['actual'] * 100
    isHoliday = daily['holiday'].fillna('') != ''

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.bar(daily.index[~isHoliday], daily.loc[~isHoliday, 'errorPct'], color='blue', label="Tavallinen päivä")
    ax.bar(daily.index[isHoliday], daily.loc[isHoliday, 'errorPct'], color='red', label="Vapaapäivä")
    ax.axhline(0, color='black', linewidth=0.8)

    # Dates on the 1st and 15th of each month
    ax.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 15]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d.%m.'))
    ax.set_title(f"Ennusteen virhe päivittäin, kaikki asemat, {daily.index.min():%d.%m.} – {daily.index.max():%d.%m.%Y}")
    ax.set_ylabel("Virhe % (+ = ennuste liian suuri)")
    ax.legend(loc="lower right")
    ax.grid()
    return fig

def groupRMSE(test, pred, basePred, target, key):
    # RMSE of each group over the whole test period, the same metric that chose the model in training
    sq = pd.DataFrame({key: test[key].to_numpy(),
                       'Malli': (test[target].to_numpy() - pred) ** 2,
                       'Perustaso': (test[target].to_numpy() - basePred) ** 2})
    return sq.groupby(key, observed=True)[['Malli', 'Perustaso']].mean() ** 0.5

def period(test):
    return f"{test['datetime'].min():%d.%m.} – {test['datetime'].max():%d.%m.%Y}"

def rmseByHour(test, pred, basePred, target):
    # 4: in which hours the model beats the baseline
    byHour = groupRMSE(test, pred, basePred, target, 'hour')

    fig, ax = plt.subplots(figsize=(12, 4))
    byHour.plot.bar(ax=ax, color=['red', 'gray'], rot=0)
    ax.set_title(f"RMSE tunneittain, kaikki asemat, {period(test)}")
    ax.set_xlabel("Tunti")
    ax.set_ylabel("RMSE (nousut + poistumiset per asema per tunti)")
    ax.legend(loc="upper left")
    ax.grid()
    return fig

def groupMAE(test, pred, basePred, target, key):
    # MAE of each group: every error counts the same, so a few huge misses weigh less than in RMSE
    ab = pd.DataFrame({key: test[key].to_numpy(),
                       'Malli': np.abs(test[target].to_numpy() - pred),
                       'Perustaso': np.abs(test[target].to_numpy() - basePred)})
    return ab.groupby(key, observed=True)[['Malli', 'Perustaso']].mean()

def rmseByStation(test, pred, basePred, target, n=10):
    # 5: the hardest stations for the model by RMSE, with MAE next to it. RMSE much above MAE = a few big misses
    rmse = groupRMSE(test, pred, basePred, target, 'station_id').nlargest(n, 'Malli')
    mae = groupMAE(test, pred, basePred, target, 'station_id').loc[rmse.index]
    byStation = pd.DataFrame({"Malli, RMSE": rmse['Malli'], "Malli, MAE": mae['Malli'],
                              "Perustaso, RMSE": rmse['Perustaso'], "Perustaso, MAE": mae['Perustaso']})
    dataNames = test.drop_duplicates('station_id').set_index('station_id')['station_name']
    byStation.index, renamed = stationLabels(byStation.index, dataNames)

    fig, ax = plt.subplots(figsize=(12, 7))
    # The model in reds and the baseline in greys, MAE the lighter shade of each
    byStation.plot.barh(ax=ax, color=['red', '#ff9999', 'gray', '#cccccc'], width=0.8)
    ax.invert_yaxis()  # worst at the top
    ax.set_title(f"RMSE ja MAE, {n} vaikeinta asemaa (RMSE:n mukaan), {period(test)}")
    ax.set_xlabel("Virhe (nousut + poistumiset per tunti)")
    ax.legend(loc="lower right")
    ax.grid()
    if renamed:
        # Under the plot's bottom left corner, on the same line as the model name on the right
        ax.annotate("* aseman uusi nimi, datassa asema on vanhalla nimellä", xy=(0, 0), xycoords='axes fraction',
                    xytext=(0, -32), textcoords='offset points', ha='left', va='top', fontsize=9, color='#3d3d3d')
    return fig

def stationLabels(ids, dataNames):
    # "Suseong Alpha City* (2380)": today's name romanised, from stations.csv (OpenStreetMap). The ridership
    # data uses the name the station had then, so a '*' marks a station that has been renamed since.
    # Returns the labels and whether any station got a '*'
    stations = pd.read_csv(STATIONS_CSV).set_index('station_id')

    def plain(name):
        # 반월당1 -> 반월당, 동대구역 -> 동대구: the line number and "역" (station) are not a new name
        return str(name).rstrip('0123456789').removesuffix('역')

    labels, anyRenamed = [], False
    for s in ids:
        if s not in stations.index or pd.isna(stations.at[s, 'name_en']):
            labels.append(f"{dataNames[s]} ({s})")  # no romanised name, the name in the data as before
            continue
        renamed = plain(dataNames[s]) != plain(stations.at[s, 'name_ko'])
        anyRenamed |= renamed
        # A transfer station's line number from the data name, so the two lines can be told apart: Banwoldang 1
        name = str(dataNames[s])
        line = name[len(name.rstrip('0123456789')):]
        line = f" {line}" if line else ''
        labels.append(f"{stations.at[s, 'name_en']}{line}{'*' if renamed else ''} ({s})")
    return labels, anyRenamed

def featureImportance(model):
    # 6: total gain = how much each feature's splits reduced the loss, summed over all trees, as % of the whole
    gain = pd.Series(model.get_booster().get_score(importance_type='total_gain'))
    share = (gain / gain.sum() * 100).sort_values(ascending=False)

    fig, ax = plt.subplots(figsize=(12, 4))
    sns.set_color_codes('deep')
    sns.barplot(x=share.to_numpy(), y=share.index, ax=ax)
    ax.bar_label(ax.containers[0], fmt='%.1f %%', padding=3)
    ax.set_title("Piirteiden tärkeys (osuus kokonais-gainista)")
    ax.set_xlabel("%")
    ax.set_ylabel("")
    ax.set_xlim(0, share.max() * 1.1)  # room for the percentage after the longest bar
    ax.grid()
    return fig

def ratioHistogram(trainPart, test, pred, target, testStart, holidays):
    # 7 and 8: how far from usual the hours really are, and where the label limits cut
    usual = build_usual(trainPart, end=testStart)
    keys = ['station_id', 'dayofweek', 'hour']
    part = test.assign(prediction=pred).join(usual.set_index(keys)['usual'], on=keys)
    # Same hours as in the label test of metrics.py, quiet hours are always "usual"
    part = part[part['usual'] >= MIN_USUAL]
    isHoliday = part['holiday_name'].astype(str).replace('nan', '') != ''
    part = part[isHoliday] if holidays else part[~isHoliday]

    # % of station-hours, everything over 2x usual in the last bar
    bins = np.arange(0, 2.02, 0.02)
    weights = np.full(len(part), 100 / len(part))
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.hist((part[target] / part['usual']).clip(upper=2), bins=bins, weights=weights,
            color='blue', alpha=0.5, label="Toteutunut")
    ax.hist((part['prediction'] / part['usual']).clip(upper=2), bins=bins, weights=weights,
            histtype='step', color='red', linewidth=1.5, label="Ennuste")
    for limit in LIMITS:
        ax.axvline(limit, color='black', linestyle='--', linewidth=1)
    ax.text(LIMITS[0], ax.get_ylim()[1] * 0.95, "vähemmän  ", ha='right', va='top')
    ax.text(LIMITS[1], ax.get_ylim()[1] * 0.95, "  vilkkaampi", ha='left', va='top')

    days = "vapaapäivät" if holidays else "tavalliset päivät"
    ax.set_title(f"Matkustajat suhteessa tavalliseen, {days}, {period(test)}")
    ax.set_xlabel("Matkustajat / tavallinen (sama asema, viikonpäivä ja tunti)")
    ax.set_ylabel("% asema-tunneista")
    ax.legend(loc="upper right")
    ax.grid()
    return fig

def addToReport(reportPath, saved):
    # Figures section at the end of metrics.py's report. An older one is replaced, so running again doesn't add a second
    report = reportPath.read_text(encoding='utf-8').split(f'\n{FIGURES_HEADING}\n')[0].rstrip('\n')
    # Paths relative to the report, it is in reports/ and the figures in reports/figures/
    links = [f"![{title}]({out.relative_to(REPORTS_DIR).as_posix()})" for title, out in saved]
    reportPath.write_text(f"{report}\n\n{FIGURES_HEADING}\n\n" + '\n\n'.join(links) + '\n', encoding='utf-8')

def main():
    path = latestModel()
    model, meta = loadModel(path)
    trainPart, test = loadData(meta)
    target = meta['target']
    pred = model.predict(test[meta['features']])
    basePred = baseline(trainPart, test, target)

    figures = {
        'normal_week': actualVsPredicted(test, pred, target, *NORMAL_WEEK, "Toteutunut vs. ennuste, tavallinen viikko"),
        'seollal_week': actualVsPredicted(test, pred, target, *SEOLLAL_WEEK, "Toteutunut vs. ennuste, 설날 ja maratonsunnuntai"),
        'daily_error': dailyError(test, pred, target),
        'rmse_by_hour': rmseByHour(test, pred, basePred, target),
        'rmse_by_station': rmseByStation(test, pred, basePred, target),
        'feature_importance': featureImportance(model),
        'ratio_ordinary': ratioHistogram(trainPart, test, pred, target, meta['testStart'], holidays=False),
        'ratio_holidays': ratioHistogram(trainPart, test, pred, target, meta['testStart'], holidays=True),
    }

    # Model name in the file name, so every model keeps its own figures like its own report
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    saved = []
    for name, fig in figures.items():
        out = FIGURES_DIR / f'{path.stem}_{name}.png'
        stampModel(fig, path.stem)
        fig.savefig(out, dpi=150, bbox_inches='tight')
        saved.append((fig.axes[0].get_title(), out))
        plt.close(fig)
        print(f"Saved {out.relative_to(ROOT)}")

    reportPath = REPORTS_DIR / f'{path.stem}.md'
    if reportPath.exists():
        addToReport(reportPath, saved)
        print(f"Added the figures to {reportPath.relative_to(ROOT)}")
    else:
        print(f"No report {reportPath.relative_to(ROOT)} yet, run src/evaluation/metrics.py first to get the figures in it")


if __name__ == "__main__":
    main()
