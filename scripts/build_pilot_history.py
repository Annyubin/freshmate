"""Export dunnhumby forecast origins and their available horizons."""
import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "model/SCM_Project/forecast_share"
OUTPUT = ROOT / "public/data/pilot-history.json.gz"


def build():
    with (SOURCE / "series_info.csv").open(encoding="utf-8-sig", newline="") as stream:
        names = {row["series_id"]: row["path"].rsplit(" > ", 1)[-1] for row in csv.DictReader(stream)}
    rows = defaultdict(lambda: {"q": 0.0, "q50": 0.0, "q90": 0.0, "q95": 0.0, "actual": 0.0, "date": "", "holidayWindow": ""})
    with (SOURCE / "forecast.csv").open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            name = names.get(row["series_id"])
            if not name:
                continue
            value = rows[(row["origin_date"], name, int(row["h"]))]
            for key, column in (("q", "forecast"), ("q50", "q50"), ("q90", "q90"), ("q95", "q95"), ("actual", "actual")):
                value[key] += float(row[column])
            value["date"] = row["target_date"]
            value["holidayWindow"] = row["holiday_window"] or value["holidayWindow"]
    by_date = defaultdict(lambda: defaultdict(dict))
    for (date, name, horizon), value in rows.items():
        by_date[date][name][horizon] = value
    complete = {date: {name: [values[h] for h in range(1, 8) if h in values]
                       for name, values in items.items() if 1 in values}
                for date, items in by_date.items()}
    complete = {date: items for date, items in complete.items() if items}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("wb") as stream, gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as compressed:
        compressed.write(json.dumps(complete, separators=(",", ":")).encode("utf-8"))
    print(f"Wrote {len(complete)} complete dates to {OUTPUT}")


if __name__ == "__main__":
    build()
