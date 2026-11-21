"""Re-evaluate the bundled dunnhumby h=1 model without replacing demo artifacts."""

import argparse
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model/SCM_Project"))
import finalmodel as model


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "data/runs/dunnhumby-recheck")
    parser.add_argument("--all-horizons", action="store_true")
    args = parser.parse_args()
    output = args.output.resolve()
    reports = output / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    for name in ("holiday_calendar_trans.csv", "weekday_phase_trans.csv", "category_map.csv", "series_meta.csv"):
        shutil.copy2(model.REPORT_DIR / name, reports / name)
    model.REPORT_DIR = reports
    model.SHARE_DIR = output / "forecast_share"
    model.LGBM_PARAMS = {**model.LGBM_PARAMS, "n_jobs": 1}
    if not args.all_horizons:
        model.HORIZONS = (1,)
    model.main()


if __name__ == "__main__":
    main()
