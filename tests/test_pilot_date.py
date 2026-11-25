import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import pilot_date


def test_selected_date_replaces_forecast_and_stock_without_reusing_comparison(tmp_path):
    snapshot = tmp_path / "snapshot.json"
    history = tmp_path / "history.json"
    snapshot.write_text(json.dumps({"source": "test", "scope": "test", "items": [{
        "id": "APPLES", "decisionDate": "2007-02-21", "sigma": 2,
        "qBase": 99, "qByH": [99] * 7, "policies": [{"name": "old"}],
        "daily": [{"date": f"2007-02-{day:02d}", "actual": 10 + (-1) ** day, "forecast": 10}
                  for day in range(13, 21)],
        "dynamicDiscount": {"status": "ok"}, "simulation": {"shelfLifeDays": 3, "costRate": 0.6},
    }]}), encoding="utf-8")
    row = lambda q: {"q": q, "q50": q, "q90": q + 1, "q95": q + 2,
                     "actual": 0, "date": "2007-02-21", "holidayWindow": ""}
    history.write_text(json.dumps({"2007-02-20": {"APPLES": [row(10)] * 7},
                                   "2007-02-27": {"APPLES": [row(12)]}}), encoding="utf-8")
    previous = pilot_date.build("2007-02-20", snapshot, history, tmp_path / "raw.parquet")["items"][0]
    assert previous["qBase"] == 10
    assert previous["simulation"]["initialStock"] > 24
    assert previous["policies"] == []
    assert previous["dynamicDiscount"] is None
    last = pilot_date.build("2007-02-27", snapshot, history, tmp_path / "raw.parquet")["items"][0]
    assert last["qByH"] == [12]
    assert last["simulation"] is None
