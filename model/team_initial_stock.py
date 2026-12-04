"""Teammate initial-stock rule (초기재고/initial_stock.py) applied to the site's items.

Rule (teammate code in 초기재고/, imported directly):
- W = min(shelf life, 7) days; daily sales on open days, recent W-day blocks
- S = ceil(mean(W-day block sums) + k_W * std(block sums)), never below 0
- uploads: k chosen by safety_k_search.select_k with r = margin / cost (site assumption: margin 40%,
  cost 60%) on the store's own history; the teammate's k_max default (0) keeps k ≤ 0
- demo: teammate scenario "기본형 + 랜덤 감소" (초기재고/initial_stock_기본형_랜덤감소.py): k = 0, then a random
  share of items gets its stock cut by a random 30–60% (fixed seed) to show short stock; settings in
  model/results/team_safety_k.json (scripts/build_team_safety_k.py). The same items are cut on every date.
- this demo stock is treated as the current stock (today's arrival) by the screens and the SDP

Freshness is not part of this step: the discount step (SDP) models the demand decline with age.
"""
from __future__ import annotations

import json
import math
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
TEAM_DIR = HERE.parent / "초기재고"  # teammate folder, used as is (not copied)
sys.path.insert(0, str(TEAM_DIR))
import initial_stock as team  # noqa: E402  (teammate module)
import safety_k_search as team_k  # noqa: E402
import initial_stock_기본형_랜덤감소 as team_cut  # noqa: E402  (random stock cut for the demo)

MARGIN_RATE, COST_RATE = 40, 60
K_FILE = HERE / "results/team_safety_k.json"
PANEL = HERE / "SCM_Project/data/cache/panel.parquet"
DAY_ONE = pd.Timestamp("2016-03-23")  # model DAY 1, display calendar of the teammate model (finalmodel.py DISPLAY_SHIFT_DAYS)


def day_of(date: str) -> int:
    return int((pd.Timestamp(date) - DAY_ONE).days) + 1


def window_days(shelf_life: float) -> int:
    return int(max(1, min(math.floor(float(shelf_life)), team.MAX_WINDOW)))


def _config(k_global=0.0, k_by_window=None):
    return team.Config(product_col="item", date_col="DAY", qty_col="quantity",
                       safety_k=float(k_global), safety_k_by_window=k_by_window)


def prepare(sales: pd.DataFrame):
    """sales: columns item, DAY (int), quantity. Returns open days and per-item daily arrays (teammate code)."""
    cfg = _config()
    schema = team.detect_schema(sales, cfg)
    clean, _report, _origin = team.clean_and_validate(sales, schema, cfg)
    open_days, _closed = team.build_calendar(clean, cfg)
    return open_days, team.daily_matrix(clean, open_days)


def product_table(lives: dict) -> pd.DataFrame:
    keys = list(lives)
    return pd.DataFrame({"_key": keys, "shelf_life_days": [float(lives[k]) for k in keys],
                         "window_days": [window_days(lives[k]) for k in keys]})


def select_k(series_hist: dict, prod: pd.DataFrame) -> dict:
    """Teammate k selection on history only; returns {global_k, by_window, r, val_days}."""
    n = len(next(iter(series_hist.values())))
    result = team_k.select_k(series_hist, prod, min(139, n // 3), team_k.cost_ratio(MARGIN_RATE, COST_RATE))
    return {"global_k": result["global_k"], "by_window": {int(w): k for w, k in result["by_window"].items()},
            "r": result["r"], "val_days": result["val_days"], "margin_rate": MARGIN_RATE, "cost_rate": COST_RATE,
            "source": "auto_select"}


def stocks(series_hist: dict, prod: pd.DataFrame, k: dict, cut_map: dict | None = None) -> dict:
    """{item: plan} with the teammate S and the parts shown on screen. cut_map {item: cut rate} applies
    the teammate random stock cut (initialStock = ceil(raw × (1 − cut)))."""
    cfg = _config(k["global_k"], k["by_window"])
    table = team.compute_initial_stock(series_hist, prod, cfg)
    table = team_cut.apply_halving(table, cut_map or {}, cfg).merge(prod, on="_key")
    plans = {}
    for row in table.to_dict("records"):
        w = int(row["window_days"])
        k_w = float(k["by_window"].get(w, k["global_k"]))
        plans[row["_key"]] = {"initialStock": int(row["initial_stock"]), "windowDays": w,
                              "blockMean": round(float(row["block_sum_mean"]), 3),
                              "blockStd": round(float(row["block_sum_std"]), 3),
                              "safetyK": k_w, "safetyStock": round(k_w * float(row["block_sum_std"]), 3),
                              "expectedDemand": round(float(row["block_sum_mean"]), 3),
                              "historyDays": int(row["history_days"]), "stockStatus": row["status"],
                              "stockSource": "team_initial_stock", "kSource": k.get("source", "auto_select"),
                              "stockBeforeCut": int(row["initial_stock_before_cut"]),
                              "cutRate": float(row["cut_rate"]) if pd.notna(row["cut_rate"]) else None}
    return plans


# ---------- demo (dunnhumby) ----------
@lru_cache(maxsize=1)
def demo_sales() -> pd.DataFrame:
    panel = pd.read_parquet(PANEL, columns=["DAY", "qty", "path"])
    panel["item"] = panel["path"].str.rsplit(" > ", n=1).str[-1]
    sales = panel.groupby(["item", "DAY"], as_index=False)["qty"].sum().rename(columns={"qty": "quantity"})
    return sales


@lru_cache(maxsize=1)
def demo_series():
    return prepare(demo_sales())


def demo_k() -> dict:
    k = json.loads(K_FILE.read_text(encoding="utf-8"))
    k["by_window"] = {int(w): float(v) for w, v in k["by_window"].items()}  # JSON keys are strings
    return k


def demo_plans(date: str, lives: dict) -> dict:
    """Initial stock for each demo item using sales up to and including `date`."""
    open_days, series = demo_series()
    cut = int(np.searchsorted(open_days, day_of(date) + 1))
    names = [name for name in lives if name in series]
    hist = {name: series[name][:cut] for name in names}
    if not hist:
        return {}
    k = demo_k()
    return stocks(hist, product_table({name: lives[name] for name in names}), k, demo_cuts(k))


@lru_cache(maxsize=1)
def _demo_cut_map(frac: float, cut_min: float, cut_max: float, seed: int) -> tuple:
    """Pick the cut items once on the full demo history, so every date cuts the same items."""
    _open_days, series = demo_series()
    cfg = team_cut.Config(halve_frac=frac, halve_cut_min=cut_min, halve_cut_max=cut_max, halve_seed=seed)
    cut_map, _seed = team_cut.pick_halved_keys(series, cfg)
    return tuple(sorted(cut_map.items()))


def demo_cuts(k: dict) -> dict:
    halve = k.get("halve") or {}
    if not halve.get("frac"):
        return {}
    return dict(_demo_cut_map(float(halve["frac"]), float(halve["cut_min"]), float(halve["cut_max"]),
                              int(halve["seed"])))
