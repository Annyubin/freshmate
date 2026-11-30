import json
import gzip
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import pilot_date


def test_selected_date_replaces_forecast_and_stock_without_reusing_comparison(tmp_path):
    snapshot = tmp_path / "snapshot.json"
    history = tmp_path / "history.json"
    snapshot.write_text(json.dumps({"source": "test", "scope": "test", "items": [{
        "id": "BANANAS", "decisionDate": "2007-02-21", "sigma": 2,
        "qBase": 99, "qByH": [99] * 7, "policies": [{"name": "old"}],
        "daily": [{"date": f"2007-02-{day:02d}", "actual": 10 + (-1) ** day, "forecast": 10}
                  for day in range(13, 21)],
        "dynamicDiscount": {"status": "ok"}, "simulation": {"shelfLifeDays": 3, "costRate": 0.6},
    }]}), encoding="utf-8")
    row = lambda q: {"q": q, "q50": q, "q90": q + 1, "q95": q + 2,
                     "actual": 0, "date": "2007-02-21", "holidayWindow": ""}
    history.write_text(json.dumps({"2007-02-20": {"BANANAS": [row(10)] * 7},
                                   "2007-02-27": {"BANANAS": [row(12)]}}), encoding="utf-8")
    previous = pilot_date.build("2007-02-20", snapshot, history, tmp_path / "raw.parquet", include_discount=False)["items"][0]
    assert previous["qBase"] == 10
    # Initial stock follows the team rule on real sales up to the chosen date, not the forecast.
    expected = pilot_date.tis.demo_plans("2007-02-20", {"BANANAS": 3})["BANANAS"]
    assert previous["simulation"]["initialStock"] == expected["initialStock"]
    assert previous["simulation"]["windowDays"] == 3
    assert previous["policies"] == []
    assert previous["dynamicDiscount"] is None
    last = pilot_date.build("2007-02-27", snapshot, history, tmp_path / "raw.parquet", include_discount=False)["items"][0]
    assert last["qByH"] == [12]
    assert last["simulation"] is None


def test_precomputed_discount_archive_keeps_date_specific_results(tmp_path):
    path = tmp_path / "discounts.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump({"2007-02-20": [{"id": "BANANAS", "dynamicDiscount": {"status": "ok"}}],
                   "2007-02-27": []}, stream)
    archive = pilot_date.discount_archive(str(path))
    assert archive["2007-02-20"][0]["dynamicDiscount"]["status"] == "ok"
    assert archive["2007-02-27"] == []
