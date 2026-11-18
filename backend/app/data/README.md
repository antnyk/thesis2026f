# Backend data

The station names (`name_ko`, `name_en`) and coordinates (`lat`, `lon`) in `stations.csv`, and the line
routes and colours in `metro_lines.geojson`, are from [OpenStreetMap](https://www.openstreetmap.org/).

**© OpenStreetMap contributors**, available under the
[Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
See <https://www.openstreetmap.org/copyright>.

## Baseball games

`samsung_home_games.csv` (Samsung Lions home games, used for the game features) is **not in git**. It is
copied by hand from the KBO schedule on [koreabaseball.com](https://www.koreabaseball.com/Schedule/Schedule.aspx),
whose terms forbid automated collection and redistribution. To build it, save the schedule tables as
`data/raw/baseball/baseball<year><pre|reg|post>.csv`, then run:

```bash
uv run src/processing/parse_kbo_schedule.py
uv run src/processing/build_backend_data.py
```

The Docker image is built from the local files, so the file is included in the image even though git doesn't have it.
