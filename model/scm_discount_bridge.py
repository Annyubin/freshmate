"""Connect each decision day's h=1..7 subcommodity forecasts to the SDP.

Original paths remain available for forecast evaluation. Forecasts from paths
with the same SUB_COMMODITY name are summed into one discount decision; their
historical residuals are summed by day before estimating forecast error.
Repeated workbook names use the smallest recorded nonblank expiry.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from shelf_life import WORKBOOK, load_shelf_life
from shelf_life_review import catalog, load_approvals, resolve


FORECAST_PATH = Path("SCM_Project/forecast_share/forecast.csv")
SERIES_PATH = Path("SCM_Project/forecast_share/series_info.csv")
OUTPUT_DIR = Path("results/scm_project")


def _score(actual, forecast):
    residual = actual - forecast
    abs_error = np.abs(residual)
    return {"mae": float(abs_error.mean()),
            "rmse": float(np.sqrt(np.mean(residual ** 2))),
            "wape": float(100 * abs_error.sum() / actual.sum()) if actual.sum() else np.nan,
            "bias": float(residual.mean())}


def build_bridge(forecast_path=FORECAST_PATH, series_path=SERIES_PATH,
                 shelf_file=WORKBOOK):
    """Return path-level daily rows and one discount parameter row per SUB_COMMODITY."""
    columns = ["origin_day", "origin_date", "series_id", "h", "target_day", "forecast", "actual"]
    forecast = pd.read_csv(forecast_path, usecols=columns, low_memory=False)
    info = pd.read_csv(series_path, usecols=["series_id", "path", "category"])
    expiry = load_shelf_life(shelf_file)
    reference = catalog(shelf_file)
    approvals = load_approvals()
    if info["series_id"].duplicated().any():
        raise ValueError("series_info.csv has duplicate series_id")
    if (info["path"].str.count(" > ") != 2).any():
        raise ValueError("Expected DEPARTMENT > COMMODITY > SUB_COMMODITY paths")
    info["subcommodity"] = info["path"].str.rsplit(" > ", n=1).str[-1]
    if (forecast["target_day"] - forecast["origin_day"] != forecast["h"]).any():
        raise ValueError("Forecast origin, horizon and target day do not align")
    decision_day = int(forecast.groupby("h")["origin_day"].max().min())
    decision = forecast.loc[forecast["origin_day"] == decision_day].copy()
    if decision.duplicated(["series_id", "h"]).any():
        raise ValueError("Duplicate forecast for decision day, series and horizon")
    decision_date = str(decision["origin_date"].iloc[0])
    decision = decision.merge(info[["series_id", "subcommodity"]], on="series_id", validate="many_to_one")
    by_h = decision.groupby(["subcommodity", "h"])["forecast"].sum().unstack()
    if set(by_h.columns) != set(range(1, 8)) or by_h.isna().any().any():
        raise ValueError("Every subcommodity needs h=1..7 on the same decision day")
    h1 = forecast.loc[forecast["h"] == 1].copy()
    if h1.empty or (h1["target_day"] - h1["origin_day"] != 1).any():
        raise ValueError("Expected one-day-ahead forecasts with target_day=origin_day+1")
    if h1.duplicated(["series_id", "target_day"]).any():
        raise ValueError("Duplicate h=1 forecast for a series and target day")
    if h1[["forecast", "actual"]].isna().any().any():
        raise ValueError("Forecast or actual contains missing values")
    if (h1[["forecast", "actual"]] < 0).any().any():
        raise ValueError("Forecast and actual must be nonnegative")
    joined = h1.merge(info[["series_id", "path"]], on="series_id", how="inner",
                      validate="many_to_one")
    if len(joined) != len(h1):
        raise ValueError("Some forecast series are missing from series_info.csv")
    daily = joined.groupby(["path", "target_day"], as_index=False)[["forecast", "actual"]].sum()
    # Include the documented closed day (Dec 25) as zero, just like the old
    # chain-level daily panel. No days beyond the new model's evaluation span.
    days = np.arange(h1["target_day"].min(), h1["target_day"].max() + 1)
    grid = pd.MultiIndex.from_product([sorted(info["path"].unique()), days], names=["path", "target_day"])
    daily = daily.set_index(["path", "target_day"]).reindex(grid, fill_value=0).reset_index()
    daily["residual"] = daily["actual"] - daily["forecast"]
    daily["subcommodity"] = daily["path"].str.rsplit(" > ", n=1).str[-1]
    sub_daily = daily.groupby(["subcommodity", "target_day"], as_index=False)[["forecast", "actual"]].sum()

    scores = []
    for path, part in daily.groupby("path", sort=False):
        actual, pred = part["actual"].to_numpy(), part["forecast"].to_numpy()
        scores.append({"item": path, "n_days": len(part), **_score(actual, pred)})
    params = []
    for subcommodity, part in sub_daily.groupby("subcommodity", sort=False):
        actual, pred = part["actual"].to_numpy(), part["forecast"].to_numpy()
        values = _score(actual, pred)
        raw_life, daily_life, shelf_source = resolve(subcommodity, "demo", reference, approvals, expiry)
        source_paths = sorted(info.loc[info["subcommodity"] == subcommodity, "path"].unique())
        params.append({"dataset": "scm_project", "item": subcommodity,
                       "subcommodity": subcommodity,
                       "category": "; ".join(sorted({path.split(" > ", 1)[0] for path in source_paths})),
                       "source_path_count": len(source_paths), "source_paths": "; ".join(source_paths),
                       "decision_day": decision_day, "decision_date": decision_date,
                       **{f"q_h{h}": float(by_h.loc[subcommodity, h]) for h in range(1, 8)},
                       "shelf_life_days_raw": raw_life,
                       "shelf_life_days": daily_life,
                       "shelf_life_source": shelf_source,
                       "q_base": float(by_h.loc[subcommodity, 1]), "actual_mean": float(actual.mean()),
                       "sigma_e": float(np.std(actual - pred, ddof=1)),
                       "rmse": values["rmse"], "bias": values["bias"],
                       "zero_share": float(np.mean(actual == 0)), "n_test": len(part)})
    scores.append({"item": "ALL_SERIES", "n_days": len(days),
                   **_score(daily["actual"].to_numpy(), daily["forecast"].to_numpy())})
    return daily, pd.DataFrame(params), pd.DataFrame(scores)


def run(output_dir=OUTPUT_DIR, seeds=(0, 1, 2, 3, 4), n_ep=2000,
        forecast_path=FORECAST_PATH, series_path=SERIES_PATH,
        shelf_file=WORKBOOK):
    """예측 결과와 과거 평가 지표를 저장한다. 할인 계산은 통합 파이프라인에서 수행한다."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    _, params, scores = build_bridge(forecast_path, series_path, shelf_file)
    params.to_csv(output_dir / "forecast_params.csv", index=False, encoding="utf-8-sig")
    scores.to_csv(output_dir / "forecast_metrics.csv", index=False, encoding="utf-8-sig")
    return params, scores


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--forecast", type=Path, default=FORECAST_PATH)
    parser.add_argument("--series-info", type=Path, default=SERIES_PATH)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    parser.add_argument("--shelf-life", type=Path, default=WORKBOOK)
    parser.add_argument("--n-ep", type=int, default=2000)
    args = parser.parse_args()
    params, scores = run(args.output_dir, n_ep=args.n_ep,
                                     forecast_path=args.forecast,
                                     series_path=args.series_info,
                                     shelf_file=args.shelf_life)
    print(f"Connected {len(params)} subcommodities; {params['shelf_life_days'].notna().sum()} have mapped shelf life.")
    print(scores.tail(1).to_string(index=False))
    print(f"Forecast parameters and evaluation written to {args.output_dir}.")


if __name__ == "__main__":
    main()
