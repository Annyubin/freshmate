"""Train a store-scoped LightGBM from that store's cumulative sales history."""

import argparse
import json
import math
import os
import sys
import gc
from datetime import timedelta
from pathlib import Path

os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np
import pandas as pd


def read_table(path, columns):
    if path.suffix == ".parquet":
        frame = pd.read_parquet(path, columns=list(set(columns)))
    elif path.suffix == ".xlsx":
        frame = pd.read_excel(path, usecols=list(set(columns)))
    else:
        for encoding in ("utf-8-sig", "cp949"):
            try:
                frame = pd.read_csv(path, usecols=list(set(columns)), encoding=encoding, low_memory=False)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ValueError("CSV 인코딩을 읽을 수 없습니다")
    if frame.empty or len(frame) > 1_000_000:
        raise ValueError("입력은 1~1,000,000행이어야 합니다. 대용량 파일은 품목·기간을 나눠 주세요.")
    return frame


def daily_panel(path, config, history_path=None):
    mapping = config["mapping"]
    missing = set(("date", "item", "quantity")) - set(mapping)
    if missing:
        raise ValueError(f"필수 컬럼 매핑 누락: {', '.join(sorted(missing))}")
    raw = read_table(path, mapping.values()).rename(columns={source: field for field, source in mapping.items()})
    unit = config["unit"]
    if unit not in ("quantity", "normalized", "revenue"):
        raise ValueError("판매값의 단위를 수량·정규화 값·매출액 중에서 확인해 주세요.")
    raw["date"] = pd.to_datetime(raw["date"], errors="coerce").dt.normalize()
    raw["quantity"] = pd.to_numeric(raw["quantity"], errors="coerce")
    if raw["date"].isna().any() or raw["quantity"].isna().any() or (raw["quantity"] < 0).any():
        raise ValueError("날짜·판매값에 빈 값, 해석할 수 없는 값 또는 음수가 있어요.")
    if unit == "normalized":
        scale = float(config.get("inverseScale") or 0)
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError("정규화 값을 원래 개수로 되돌릴 배율을 입력해야 합니다.")
        raw["quantity"] *= scale
    if unit == "revenue":
        if "price" not in raw:
            raise ValueError("매출액을 판매 개수로 변환하려면 실제 개당 가격 컬럼이 필요합니다.")
        raw["price"] = pd.to_numeric(raw["price"], errors="coerce")
        if raw["price"].isna().any() or (raw["price"] <= 0).any():
            raise ValueError("가격은 모두 0보다 커야 합니다.")
        raw["quantity"] /= raw["price"]
    if raw["item"].isna().any():
        raise ValueError("비어 있는 품목 ID가 있습니다.")
    raw["item"] = raw["item"].astype(str).str.strip()
    raw["store"] = raw["store"].astype(str).str.strip() if "store" in raw else "all"
    if raw["item"].eq("").any() or raw["item"].str.lower().eq("nan").any():
        raise ValueError("비어 있는 품목 ID가 있습니다.")
    for field in ("price", "discount", "traffic"):
        raw[field] = pd.to_numeric(raw[field], errors="coerce") if field in raw else np.nan
    if "discount" in mapping:
        mode = config.get("discountMode", "rate")
        if mode == "multiplier":
            raw["discount"] = 1 - raw["discount"]
        elif mode == "percent":
            raw["discount"] /= 100
        if not bool(raw["discount"].dropna().between(0, 1).all()):
            raise ValueError("할인율은 0~1 범위여야 합니다. 할인값의 뜻을 확인해 주세요.")
    for field in ("path", "commodity"):
        raw[field] = raw[field].astype(str).str.strip() if field in raw else ""
    # Current stock uploaded by the store: per item, the value on its latest dated row that has one.
    latest_stock = {}
    if "stock" in raw:
        raw["stock"] = pd.to_numeric(raw["stock"], errors="coerce")
        if (raw["stock"] < 0).any():
            raise ValueError("재고 값에 음수가 있어요. 재고는 0 이상 개수로 넣어 주세요.")
        if "remaining_shelf_life" in raw:
            raw["remaining_shelf_life"] = pd.to_numeric(raw["remaining_shelf_life"], errors="coerce")
        known = raw.dropna(subset=["stock"]).sort_values("date")
        for (store_id, item_id), rows in known.groupby(["store", "item"]):
            last = rows.iloc[-1]
            life = last.get("remaining_shelf_life") if "remaining_shelf_life" in rows else None
            latest_stock[(store_id, item_id)] = {
                "stock": int(round(float(last["stock"]))), "date": pd.Timestamp(last["date"]).date().isoformat(),
                "remainingShelfLife": int(life) if life is not None and pd.notna(life) and life >= 1 else None}
    grouped = raw.groupby(["store", "item", "date"], as_index=False).agg(
        quantity=("quantity", "sum"), price=("price", "mean"),
        discount=("discount", "mean"), traffic=("traffic", "mean"),
        path=("path", "first"), commodity=("commodity", "first"))
    if history_path is not None and history_path.is_file():
        history = pd.read_csv(history_path, parse_dates=["date"])
        expected = set(grouped.columns)
        if set(history.columns) != expected:
            raise ValueError("저장된 내 매장 이력의 형식이 올바르지 않습니다.")
        if history["date"].isna().any() or history[["store", "item"]].isna().any().any():
            raise ValueError("저장된 내 매장 이력에 날짜 또는 상품이 비어 있습니다.")
        # This upload replaces any earlier value for the same store, item and day.
        grouped = pd.concat([history[grouped.columns], grouped], ignore_index=True)
        grouped = grouped.drop_duplicates(["store", "item", "date"], keep="last")
    if len(grouped) > 1_000_000:
        raise ValueError("누적 판매 이력이 100만 행을 넘었습니다. 기간을 나눠 관리해 주세요.")
    if grouped["store"].nunique() != 1:
        raise ValueError("다른 매장 데이터가 섞이지 않도록 한 계정에서는 한 매장 ID만 분석할 수 있습니다.")
    cumulative = grouped.sort_values(["store", "item", "date"]).reset_index(drop=True)
    ranked = grouped.groupby(["store", "item"])["quantity"].sum().sort_values(ascending=False).head(int(os.environ.get("FRESHMATE_MAX_ITEMS", "15")))
    selected = set(ranked.index.tolist())
    grouped = grouped[grouped.apply(lambda row: (row["store"], row["item"]) in selected, axis=1)]
    panels = []
    for (store, item), part in grouped.groupby(["store", "item"]):
        part = part.sort_values("date").tail(730).set_index("date")
        days = pd.date_range(part.index.min(), part.index.max(), freq="D")
        if len(days) < 36:
            raise ValueError(f"{store}/{item}: 최소 36일의 연속 이력이 필요해요.")
        missing_days = len(days) - len(part)
        if missing_days and not config.get("fillMissingDays"):
            raise ValueError(f"{store}/{item}: 날짜 {missing_days}일이 빠져 있어요. 0 판매일로 채울지 확인해 주세요.")
        part = part.reindex(days)
        # Preserve what was observed before continuity filling. Price-response
        # estimators must not treat carried or backfilled values as observations.
        part["day_observed"] = part["quantity"].notna()
        part["price_observed"] = part["price"].notna()
        part["discount_observed"] = part["discount"].notna()
        part["quantity"] = part["quantity"].fillna(0)
        for field in ("price", "discount", "path", "commodity"):
            part[field] = part[field].ffill().bfill()
        part["traffic"] = part["traffic"].fillna(np.nan)
        part["store"], part["item"] = store, item
        part["date"] = days
        part = part.reset_index(drop=True)
        part.attrs["uploaded_stock"] = latest_stock.get((store, item))
        panels.append(part)
    return panels, len(selected), len(ranked), cumulative


def feature_rows(panels, preprocess, calendar, active_window):
    """Use the supplied claudebuild.make_features for uploaded daily panels."""
    calendar_keys = {pd.Timestamp(date).normalize(): key for date, key in
                     zip(calendar["date"], calendar["hol_key"]) if pd.notna(date)}
    future, holdout, user_training = [], [], []
    outside_calendar = False
    for part in panels:
        part = part.sort_values("date").reset_index(drop=True)
        n = len(part)
        store, item = str(part["store"].iloc[0]), str(part["item"].iloc[0])
        path, commodity = str(part["path"].iloc[-1]), str(part["commodity"].iloc[-1])
        is_core = bool((part["quantity"] > 0).sum() >= 80)
        panel = pd.DataFrame({
            "series_id": [f"{store}/{item}"] * (n + 7), "DAY": np.arange(1, n + 8),
            "path": part["path"].astype(str).tolist() + [path] * 7,
            "commodity": part["commodity"].astype(str).tolist() + [commodity] * 7,
            "is_core": [is_core] * (n + 7),
            "qty": np.r_[part["quantity"].to_numpy(dtype=float), np.full(7, np.nan)],
            "shelf_price": np.r_[part["price"].to_numpy(dtype=float), np.full(7, np.nan)],
            "disc_rate": np.r_[part["discount"].to_numpy(dtype=float), np.full(7, np.nan)],
            "traffic": np.r_[part["traffic"].to_numpy(dtype=float), np.full(7, np.nan)],
        })
        first_date = pd.Timestamp(part["date"].iloc[0]).normalize()
        for h in range(1, 8):
            rows = preprocess.make_features(panel, h).set_index("DAY")
            for target_day in range(29 + h, n + 1):
                record = rows.loc[target_day].to_dict()
                record.pop("dow_idx", None)
                target_date = first_date + timedelta(days=target_day - 1)
                record.update({"DAY": target_day, "target": float(part["quantity"].iloc[target_day - 1]),
                               "hol_key": calendar_keys.get(target_date) or "none",
                               "dow_real": target_date.weekday(), "active": True})
                user_training.append((h, record))
            target_days = [n + h] + list(range(max(1, n - 27), n + 1))
            for target_day in target_days:
                if target_day - h < 28:
                    continue
                target_date = first_date + timedelta(days=target_day - 1)
                origin_date = target_date - timedelta(days=h)
                record = rows.loc[target_day].to_dict()
                record.pop("target", None)
                record.pop("dow_idx", None)
                key = calendar_keys.get(target_date)
                if key is None:
                    outside_calendar = True
                days_since = record["days_since_sale"]
                record.update({
                    "DAY": target_day,
                    "hol_key": key or "none", "dow_real": target_date.weekday(),
                    "active": bool(pd.notna(days_since) and days_since <= active_window),
                    "target_date": target_date.date().isoformat(),
                    "origin_date": origin_date.date().isoformat(),
                    "store": store, "item": item, "h": h,
                })
                if target_day <= n:
                    record["actual"] = float(part["quantity"].iloc[target_day - 1])
                    holdout.append(record)
                else:
                    future.append(record)
    return future, holdout, user_training, outside_calendar


def build_user_dashboard(output, panels, holdout_predictions, config):
    from kr_holidays import label_for as holiday_label
    """Shape an upload analysis like the demo dashboard (public/data/forecast-dashboard.json).

    One item per uploaded product (an account has one store). Past rows are the
    store's real daily sales; `forecast` is the h=1 holdout prediction when it exists.
    """
    category = {"PRODUCE": "PRODUCE", "DAIRY": "DAIRY", "DAIRY DELI": "DAIRY DELI"}.get(config.get("category"), "")
    plans = {plan["item"]: plan for plan in output.get("inventoryPlans", [])}
    decisions = {(row["store_id"], row["product_id"]): row
                 for row in ((output.get("discount") or {}).get("decisions") or [])}
    items = []
    for part in panels:
        store, item = str(part["store"].iloc[0]), str(part["item"].iloc[0])
        curve_rows = sorted((row for row in output["forecasts"] if row["store"] == store and row["item"] == item),
                            key=lambda row: row["h"])
        if not curve_rows:
            continue
        curve = [round(float(row["forecast"]), 3) for row in curve_rows]
        dates = [pd.Timestamp(value).date().isoformat() for value in part["date"]]
        actual = [float(value) for value in part["quantity"]]
        held = {int(row["DAY"]): float(row["forecast"]) for row in holdout_predictions
                if row["store"] == store and row["item"] == item and "DAY" in row}
        start = max(0, len(dates) - 60)
        daily = [{"day": index + 1, "date": dates[index], "actual": round(actual[index], 3),
                  "forecast": round(held[index + 1], 3) if index + 1 in held else None}
                 for index in range(start, len(dates))]
        residuals = [actual[day - 1] - value for day, value in held.items()]
        recent = actual[-28:]
        sigma = float(np.std(residuals, ddof=1)) if len(residuals) >= 2 else 0.0
        total = sum(actual[day - 1] for day in held)
        wape = 100 * sum(abs(value) for value in residuals) / total if held and total > 0 else None
        rmse = math.sqrt(sum(value * value for value in residuals) / len(residuals)) if residuals else 0.0
        plan = plans.get(f"{store} / {item}")
        simulation = None
        if plan:
            life = int(plan["shelfLifeDays"])
            full = curve + [curve[-1]] * max(0, life - len(curve))
            remaining, path = float(plan["initialStock"]), [float(plan["initialStock"])]
            for index, demand in enumerate(full[:life]):
                remaining = max(0.0, remaining - demand * (1 - (index / life) ** 2))
                path.append(round(remaining, 2))
            simulation = {"initialStock": plan["initialStock"], "shelfLifeDays": life,
                          "shelfLifeSource": plan.get("shelfLifeSource", ""), "inventorySources": [plan.get("stockSource", "")],
                          "safetyStock": plan["safetyStock"], "expectedDemand": plan["expectedDemand"],
                          "baseInventoryPath": path, "discountInventoryPath": None, "costRate": 0.6,
                          **{key: plan[key] for key in ("windowDays", "blockMean", "blockStd", "safetyK", "historyDays",
                                                         "stockSource", "planStock", "stockDate", "remainingShelfLife")
                             if key in plan}}
        decision = decisions.get((store, item))
        # Upper planning range from this item's own 14-day validation error (normal
        # approximation, h=1 error reused for every horizon). Not a model quantile.
        quantiles = None
        if sigma > 0:
            quantiles = {"q50": curve,
                         "q90": [round(value + 1.2816 * sigma, 3) for value in curve],
                         "q95": [round(value + 1.6449 * sigma, 3) for value in curve]}
        items.append({"id": item, "store": store, "category": category or str(part["commodity"].iloc[-1]),
                      "qBase": curve[0], "qByH": curve, "quantiles": quantiles,
                      "quantileMethod": "validation_error_normal" if quantiles else None,
                      "future": [{"date": pd.Timestamp(row["targetDate"]).date().isoformat(), "actual": 0,
                                  "holidayWindow": holiday_label(row["targetDate"])} for row in curve_rows],
                      "decisionDate": dates[-1], "actualMean": round(sum(recent) / len(recent), 3) if recent else 0,
                      "sigma": round(sigma, 3), "wape": round(wape, 2) if wape is not None else None,
                      "rmse": round(rmse, 3), "daily": daily, "policies": [],
                      "simulation": simulation, "discountEligible": bool(simulation),
                      "dynamicDiscount": decision})
    return {"source": "my_store_upload", "scope": "user", "items": items,
            "evaluation": output.get("evaluation"), "warnings": output.get("warnings", [])}



def fit_v2final(lgb, fm, params, train, test, cats, smoke=False):
    """Train and predict the way SCM_Project/finalmodel.py (v2-final) fit_predict does:
    predict sales ÷ item scale (recent 28-day mean), weight rows by scale, and pick the
    tree count by early stopping on the last 10% (min 7) of training days."""
    if "hol_key" in test and "hol_key" in train:   # v2 rule ③: holiday keys never seen in training → ordinary day
        test = test.copy()
        test.loc[~test["hol_key"].isin(set(train["hol_key"])), "hol_key"] = "none"
    Xtr, Xte = fm.prep_X(train, cats), fm.prep_X(test, cats)
    positive = train["rmean_28"][train["rmean_28"] > 0]
    floor = float(positive.quantile(fm.SCALE_FLOOR_Q)) if len(positive) else 1.0
    s_tr = np.maximum(train["rmean_28"].fillna(0).to_numpy(dtype=float), floor)
    s_te = np.maximum(test["rmean_28"].fillna(0).to_numpy(dtype=float), floor)
    Xtr, Xte = fm.scale_X(Xtr, s_tr), fm.scale_X(Xte, s_te)
    y = train["target"].to_numpy(dtype=float) / s_tr
    params = dict(params)
    days = np.sort(train["DAY"].unique())
    n_val = max(fm.VAL_MIN_DAYS, int(round(len(days) * fm.VAL_SHARE)))
    if fm.AUTO_RULES and not smoke and len(days) > n_val + 14:
        is_val = (train["DAY"] >= days[-n_val]).to_numpy()
        probe = lgb.LGBMRegressor(**params)
        probe.fit(Xtr[~is_val], y[~is_val], sample_weight=s_tr[~is_val],
                  eval_set=[(Xtr[is_val], y[is_val])], eval_sample_weight=[s_tr[is_val]],
                  callbacks=[lgb.early_stopping(fm.ES_PATIENCE, verbose=False)])
        params["n_estimators"] = max(int(probe.best_iteration_ or params["n_estimators"]), 1)
    model = lgb.LGBMRegressor(**params)
    model.fit(Xtr, y, sample_weight=s_tr)
    return model, np.clip(model.predict(Xte) * s_te, 0, None)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("input", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--history", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    panels, selected_count, _, cumulative = daily_panel(args.input, config, args.history)
    args.output.mkdir(parents=True, exist_ok=True)
    cumulative.to_csv(args.output / "history.csv.gz", index=False, compression="gzip")
    sys.path.insert(0, str(args.source))
    sys.path.insert(0, str(args.source / "SCM_Project"))
    import claudebuild as preprocess
    import finalmodel as fm   # teammate's final demand model (v2-final, 정리본)
    import lightgbm as lgb

    if args.smoke:
        fm.LGBM_PARAMS["n_estimators"] = 8
    # Korean public-holiday calendar (model/kr_holidays.py): "<holiday>_<offset>" keys like the demo's US calendar.
    from kr_holidays import korean_calendar
    first_day = min(pd.Timestamp(part["date"].min()) for part in panels)
    last_day = max(pd.Timestamp(part["date"].max()) for part in panels)
    cal = korean_calendar(first_day - pd.Timedelta(days=7), last_day + pd.Timedelta(days=14))
    cats = {"path": sorted(set(cumulative["path"].dropna().astype(str))),
            "commodity": sorted(set(cumulative["commodity"].dropna().astype(str))),
            "hol_key": ["none", *sorted(set(cal["hol_key"]))]}
    warnings = ["이 예측 모델은 이 계정에 업로드한 매장 이력으로만 학습했습니다. 외국 공개 판매 데이터(데모용)는 학습에 사용하지 않습니다."]
    if cal.empty:
        warnings.append("국내 공휴일 달력을 불러오지 못해 공휴일 특징 없이 예측했습니다.")
    else:
        warnings.append("국내 공휴일(설날·추석·크리스마스·어린이날·신정 앞뒤 며칠, 그 밖의 공휴일 당일)을 예측에 반영했습니다. "
                        "판매 이력에 같은 공휴일이 없으면 그날은 평소처럼 예측하고, 있어도 한두 번뿐이면 효과가 약하게 반영될 수 있어요. "
                        "공휴일 표시는 상품 상세·예측 정확도의 '조심할 날'에서 확인하세요.")
    if any(part["traffic"].isna().all() for part in panels):
        warnings.append("방문량 컬럼이 없어 방문량 특징은 결측으로 처리됩니다.")
    future, holdout, user_training, _ = feature_rows(panels, preprocess, cal, fm.ev.ACTIVE_WINDOW)
    predictions = []
    holdout_predictions = []
    evaluation_rows = []
    forecast_methods = []
    validation_rows = []
    model_dir = args.output / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    for h in range(1, 8):
        print(f"SCM horizon {h}/7: this store's cumulative data -> LightGBM", flush=True)
        future_rows = [row for row in future if row["h"] == h]
        if not future_rows:
            continue
        test = pd.DataFrame(future_rows)
        test["dow_real"] = pd.Categorical(test["dow_real"], categories=range(7))
        user_rows = pd.DataFrame([row for horizon, row in user_training if horizon == h])
        if user_rows.empty:
            raise ValueError(f"h={h}: 내 매장 학습 행이 없습니다. 최소 36일 이상의 판매 이력이 필요합니다.")
        user_rows["dow_real"] = pd.Categorical(user_rows["dow_real"], categories=range(7))
        params = {**fm.LGBM_PARAMS, "min_child_samples": 10, "num_leaves": 15, "n_jobs": 1,
                  "n_estimators": 8 if args.smoke else 200}
        horizon_holdout = [row for row in holdout if row["h"] == h]
        selected_method = {}
        if horizon_holdout:
            holdout_frame = pd.DataFrame(horizon_holdout)
            holdout_frame["dow_real"] = pd.Categorical(holdout_frame["dow_real"], categories=range(7))
            cutoff = holdout_frame.groupby("series_id")["DAY"].min().to_dict()
            validation_train = user_rows[user_rows.apply(
                lambda row: row["DAY"] < cutoff.get(row["series_id"], 0), axis=1)]
            if len(validation_train) >= 14:
                validation_model, model_values = fit_v2final(lgb, fm, params, validation_train, holdout_frame, cats, args.smoke)
            else:
                model_values = None
            for index, row in enumerate(horizon_holdout):
                baseline_value = max(0.0, float(holdout_frame.iloc[index]["rmean_7"]))
                validation_rows.append({"h": h, "DAY": row["DAY"], "series_id": row["series_id"], "store": row["store"],
                                        "item": row["item"], "actual": row["actual"],
                                        "baseline": baseline_value,
                                        "model": float(model_values[index]) if model_values is not None else None})
            for series_id in cutoff:
                series_rows = [row for row in validation_rows if row["h"] == h and row["series_id"] == series_id]
                if model_values is None or len(series_rows) < 28:
                    selected_method[series_id] = "own_7day_average"
                else:
                    selection_rows = sorted(series_rows, key=lambda row: row["DAY"])[:14]
                    model_error = sum(abs(row["actual"] - row["model"]) for row in selection_rows)
                    baseline_error = sum(abs(row["actual"] - row["baseline"]) for row in selection_rows)
                    selected_method[series_id] = "LightGBM" if model_error < baseline_error else "own_7day_average"
                forecast_methods.append({"store": series_rows[0]["store"], "item": series_rows[0]["item"],
                                         "h": h, "method": selected_method[series_id]})
            if h == 1:
                evaluable = {series_id for series_id in cutoff if sum(
                    row["h"] == 1 and row["series_id"] == series_id for row in validation_rows) >= 28}
                for row in validation_rows:
                    if row["h"] != 1 or row["series_id"] not in evaluable or row["DAY"] < cutoff[row["series_id"]] + 14:
                        continue
                    method = selected_method[row["series_id"]]
                    holdout_predictions.append({"store": row["store"], "item": row["item"],
                                                "DAY": int(row["DAY"]), "actual": row["actual"],
                                                "forecast": row["model"] if method == "LightGBM" else row["baseline"]})
                    evaluation_rows.append(row)
        fitted, values = fit_v2final(lgb, fm, params, user_rows, test, cats, args.smoke)
        fitted.booster_.save_model(str(model_dir / f"lightgbm_h{h}.txt"))
        for row, value in zip(future_rows, values):
            if selected_method.get(row["series_id"]) == "own_7day_average":
                value = max(0.0, float(row["rmean_7"]))
            result = {"store": row["store"], "item": row["item"], "originDate": row["origin_date"],
                      "targetDate": row["target_date"], "h": row["h"], "forecast": round(float(value), 4),
                      # Recent discount level the model saw (last_disc_rate); the SDP divides it back out.
                      "recentDiscountRate": round(float(np.clip(np.nan_to_num(float(row.get("last_disc_rate") or 0.0)), 0.0, 0.9)), 4)}
            predictions.append(result)
        del fitted, user_rows, test, values
        if "validation_model" in locals():
            del validation_model
        gc.collect()
    output = {"source": "SCM_Project/claudebuild.py + store-only LightGBM training (finalmodel.py v2-final)",
              "model": {"family": "LightGBM", "trainingRows": len(user_training),
                        "historyRows": len(cumulative), "trainingScope": "current_user_only",
                        "horizons": 7, "storage": "user-scoped models/<upload-id>/lightgbm_h*.txt",
                        "forecastMethods": forecast_methods},
              "unit": "개" if config["unit"] != "normalized" else "복원된 개수",
              "nSeries": selected_count, "forecasts": predictions, "warnings": warnings,
              "holdoutDays": 14, "inventoryPlans": [], "discount": None}
    if holdout_predictions:
        actual = sum(row["actual"] for row in holdout_predictions)
        output["evaluation"] = {"days": 14, "rows": len(holdout_predictions),
                                "wape": round(100 * sum(abs(row["actual"] - row["forecast"])
                                                        for row in holdout_predictions) / actual, 2) if actual > 0 else None,
                                "baselineWape": round(100 * sum(abs(row["actual"] - row["baseline"])
                                                                for row in evaluation_rows) / actual, 2) if actual > 0 else None,
                                "lightgbmWape": round(100 * sum(abs(row["actual"] - row["model"])
                                                                for row in evaluation_rows) / actual, 2)
                                if actual > 0 and all(row["model"] is not None for row in evaluation_rows) else None}
    else:
        warnings.append("이력이 짧아 독립된 마지막 14일 예측 오차율을 계산하지 못했습니다. 예측을 참고용으로만 사용해 주세요.")
    if config.get("runDiscount", True):
        import team_initial_stock as tis
        from demand_curve import expand_forecast
        from shelf_life import load_shelf_life
        from shelf_life_review import catalog, load_approvals, resolve
        shelf_map = load_shelf_life()
        shelf_reference = catalog()
        shelf_approvals = load_approvals()
        paths = {(str(part["store"].iloc[0]), str(part["item"].iloc[0])): str(part["path"].iloc[-1])
                 for part in panels}
        horizon_forecasts = {}
        for prediction in predictions:
            horizon_forecasts.setdefault((prediction["store"], prediction["item"]), {})[prediction["h"]] = prediction["forecast"]
        rows = []
        for result in predictions:
            if result["h"] != 1:
                continue
            residuals = [entry["actual"] - entry["forecast"] for entry in holdout_predictions
                         if entry["store"] == result["store"] and entry["item"] == result["item"]]
            if len(residuals) < 7:
                warnings.append(f"{result['store']}/{result['item']}: 오차 표본이 부족해 할인 실험을 생략했어요.")
                continue
            source_path = paths[(result["store"], result["item"])]
            raw_life, daily_life, shelf_source = resolve(result["item"], "upload", shelf_reference,
                                                        shelf_approvals, shelf_map)
            if daily_life is None and source_path:
                raw_life, daily_life, shelf_source = resolve(source_path, "upload", shelf_reference,
                                                            shelf_approvals, shelf_map)
            if daily_life is None and config.get("fallbackShelfLifeDays"):
                daily_life = int(config["fallbackShelfLifeDays"])
                raw_life = daily_life
                shelf_source = "user_fallback_assumption"
            by_h = horizon_forecasts[(result["store"], result["item"])]
            if set(by_h) != set(range(1, 8)):
                raise ValueError(f"{result['store']}/{result['item']}: h=1~7 예측이 모두 필요해요.")
            rows.append({"dataset": "scm_project", "item": f"{result['store']} / {result['item']}",
                         "category": config["category"], "q_base": result["forecast"],
                         **{f"q_h{h}": by_h[h] for h in range(1, 8)},
                         "shelf_life_days_raw": raw_life, "shelf_life_days": daily_life,
                         "shelf_life_source": shelf_source,
                         "sigma_e": float(np.std(residuals, ddof=1))})
        if rows:
            enriched = pd.DataFrame(rows)
            # Teammate initial stock (초기재고/): this store's own sales history, W-day blocks + k·σ,
            # k picked from this store's history with the site's margin/cost assumption (40/60).
            lives = {row["item"]: int(row["shelf_life_days"]) for row in rows if not pd.isna(row["shelf_life_days"])}
            first_date = min(pd.to_datetime(part["date"]).min() for part in panels)
            sales = pd.concat([pd.DataFrame({"item": f"{part['store'].iloc[0]} / {part['item'].iloc[0]}",
                                             "DAY": (pd.to_datetime(part["date"]) - first_date).dt.days + 1,
                                             "quantity": part["quantity"].astype(float)}) for part in panels],
                              ignore_index=True)
            _open_days, store_series = tis.prepare(sales)
            prod = tis.product_table({name: life for name, life in lives.items() if name in store_series})
            try:
                k_choice = tis.select_k({name: store_series[name] for name in prod["_key"]}, prod)
            except Exception:  # very short or flat history: no safety factor
                k_choice = {"global_k": 0.0, "by_window": {}}
                warnings.append("판매 이력이 짧아 안전재고 계수 k를 고르지 못해 k=0(평균 판매량만)으로 초기재고를 계산했어요.")
            store_plans = tis.stocks({name: store_series[name] for name in prod["_key"]}, prod, k_choice) if len(prod) else {}
            uploaded_stock = {f"{part['store'].iloc[0]} / {part['item'].iloc[0]}": part.attrs.get("uploaded_stock")
                              for part in panels if part.attrs.get("uploaded_stock")}
            if uploaded_stock:
                warnings.append(f"업로드한 재고 열에서 {len(uploaded_stock)}개 상품의 현재 재고를 읽었어요(상품별 마지막 날짜 값).")
            elif "stock" in config["mapping"]:
                warnings.append("재고 열을 연결했지만 값이 비어 있어, 팀 규칙으로 계산한 준비 목표를 현재 재고로 썼어요.")
            for item_row in enriched.to_dict(orient="records"):
                if pd.isna(item_row["shelf_life_days"]):
                    warnings.append(f"{item_row['item']}: 유통기한(일) 매핑이 없어 할인 실험을 생략했어요. 수요예측은 유지됩니다.")
                    continue
                lifetime = int(item_row["shelf_life_days"])
                plan = store_plans.get(item_row["item"])
                if not plan or plan["initialStock"] <= 0:
                    warnings.append(f"{item_row['item']}: 최근 판매가 없어 초기재고를 계산하지 못했어요.")
                    continue
                uploaded = uploaded_stock.get(item_row["item"])
                if uploaded is not None:
                    # The store's own current stock wins; the team rule stays as the suggested target.
                    plan = {**plan, "planStock": plan["initialStock"], "initialStock": uploaded["stock"],
                            "stockSource": "uploaded_stock", "stockDate": uploaded["date"]}
                    if uploaded["remainingShelfLife"]:
                        plan["remainingShelfLife"] = min(uploaded["remainingShelfLife"], lifetime)
                item_row["initial_stock"] = plan["initialStock"]
                item_row["initial_stock_source"] = plan.get("stockSource", "team_initial_stock")
                output["inventoryPlans"].append({"item": item_row["item"], **plan, "shelfLifeDays": lifetime,
                                                 "shelfLifeSource": item_row["shelf_life_source"]})
        from discount_beta_pipeline import normalize_category
        from user_final_beta import user_beta_table
        targets = []
        beta_items = []
        relations = {}
        for part in panels:
            item_name = str(part["item"].iloc[0])
            store_name = str(part["store"].iloc[0])
            source_path = str(part["path"].iloc[-1])
            commodity = normalize_category(str(part["commodity"].iloc[-1]) or config["category"])
            sub = normalize_category(source_path.rsplit(" > ", 1)[-1] if " > " in source_path else item_name)
            targets.append((commodity, sub))
            relations[item_name] = {"commodity": commodity, "sub_commodity": sub}
            beta_items.append({"store": store_name, "item": item_name,
                               "commodity": commodity, "sub_commodity": sub})
        # Teammate's final β rules on this store's own sales, borrowing the dunnhumby
        # item β when the store's Sub β cannot be used directly (model/user_final_beta.py).
        life_by_item = {plan["item"].partition(" / ")[2]: plan["shelfLifeDays"] for plan in output["inventoryPlans"]}
        beta_table = user_beta_table(panels, relations, life_by_item)
        if not any(part["discount_observed"].any() for part in panels):
            warnings.append("할인 열이 없어 이 매장의 할인 반응을 추정하지 못했습니다. 외국 공개 판매 데이터의 같은 상품 또는 분류 기본값으로 계산했습니다.")
        output["discount"] = {"assumption": "할인 반응도(β)는 팀 최종 규칙으로 이 매장의 판매가 있었던 날의 거래와 할인율에서 주차·요일 영향을 빼고 추정합니다. 이 상품의 추정치를 바로 쓸 수 없으면 외국 공개 판매 데이터의 같은 상품 β(없으면 분류 기본값)를 사용합니다. 자동 할인 결과는 초기재고 계획·새 상품 유통기한·마지막 관측 가격을 사용한 시나리오입니다. 실제 현재 재고·남은 유통기한·정가를 입력하면 다시 계산합니다.",
                              "betaTable": json.loads(beta_table.to_json(orient="records", force_ascii=False)),
                              "betaItems": beta_items,
                              "decisions": []}
        # Show an immediate planning scenario when the upload has an observed
        # price and a shelf-life based initial stock plan. Manual inputs can
        # replace this scenario through /api/upload/discount.
        from dynamic_discount_pipeline import run_dynamic_discount_pipeline
        plans = {plan["item"]: plan for plan in output["inventoryPlans"]}
        for part in panels:
            store, item = str(part["store"].iloc[0]), str(part["item"].iloc[0])
            plan = plans.get(f"{store} / {item}")
            prices = part.loc[part["price_observed"] & part["price"].gt(0), "price"]
            if plan is None or prices.empty:
                continue
            relation = next(row for row in beta_items if row["store"] == store and row["item"] == item)
            future = pd.DataFrame([{"date": row["targetDate"], "store_id": store,
                                    "product_id": item, "q_base": row["forecast"]}
                                   for row in predictions if row["store"] == store and row["item"] == item])
            inventory = pd.DataFrame([{"store_id": store, "product_id": item,
                                       "current_inventory": plan["initialStock"],
                                       "remaining_shelf_life": plan.get("remainingShelfLife") or plan["shelfLifeDays"],
                                       "price": float(prices.iloc[-1]),
                                       "disposal_cost_rate": config.get("disposalCostRate", 0.05),
                                       "recent_discount_rate": next((row.get("recentDiscountRate", 0.0) for row in predictions
                                                                     if row["store"] == store and row["item"] == item and row["h"] == 1), 0.0)}])
            metadata = pd.DataFrame([{"product_id": item, "commodity": relation["commodity"],
                                      "sub_commodity": relation["sub_commodity"],
                                      "shelf_life_days": plan["shelfLifeDays"]}])
            decision = run_dynamic_discount_pipeline(pd.DataFrame(), future, inventory, metadata,
                                                     refresh_beta=False, beta_table=beta_table)
            record = json.loads(decision.to_json(orient="records", force_ascii=False, date_format="iso"))[0]
            record["input_source"] = ("uploaded_stock_and_latest_observed_price" if plan.get("stockSource") == "uploaded_stock"
                                      else "initial_stock_plan_and_latest_observed_price")
            output["discount"]["decisions"].append(record)
    output["dashboard"] = build_user_dashboard(output, panels, holdout_predictions, config)
    # Keep source identifiers for joins and discount requests; expose English labels separately.
    from shelf_life_review import catalog, english_name
    english_reference = catalog()
    for row in output["forecasts"]:
        row["displayItem"] = english_name(row["item"], english_reference)
    for row in output["inventoryPlans"]:
        store, _, item = row["item"].partition(" / ")
        row["displayItem"] = f"{store} / {english_name(item, english_reference)}"
    if output.get("discount"):
        for row in output["discount"]["betaItems"]:
            row["displayItem"] = english_name(row["item"], english_reference)
        for row in output["discount"]["decisions"]:
            row["displayItem"] = english_name(row["product_id"], english_reference)
    for row in output["dashboard"]["items"]:
        row["displayItem"] = english_name(row["id"], english_reference)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "analysis.json").write_text(json.dumps(output, ensure_ascii=False), encoding="utf-8")
    print(f"RESULT:{args.output / 'analysis.json'}", flush=True)


if __name__ == "__main__":
    main()
