"""Adapt reviewed retail history to the SCM model's actual feature columns.

Uses SCM_Project/finalmodel.py's feature order and LightGBM fit_predict function.
The original repository does not save a trained model, so this fits from its
cached historical feature files for each requested horizon.
"""

import argparse
import json
import math
import os
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

os.environ.setdefault("LOKY_MAX_CPU_COUNT", "4")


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


def daily_panel(path, config):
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
    grouped = raw.groupby(["store", "item", "date"], as_index=False).agg(
        quantity=("quantity", "sum"), price=("price", "mean"),
        discount=("discount", "mean"), traffic=("traffic", "mean"),
        path=("path", "first"), commodity=("commodity", "first"))
    ranked = grouped.groupby(["store", "item"])["quantity"].sum().sort_values(ascending=False).head(5)
    selected = set(ranked.index.tolist())
    grouped = grouped[grouped.apply(lambda row: (row["store"], row["item"]) in selected, axis=1)]
    panels = []
    for (store, item), part in grouped.groupby(["store", "item"]):
        part = part.sort_values("date").set_index("date")
        days = pd.date_range(part.index.min(), part.index.max(), freq="D")
        if len(days) < 35:
            raise ValueError(f"{store}/{item}: 최소 35일의 연속 이력이 필요해요.")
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
        panels.append(part.reset_index(drop=True))
    return panels, len(selected), len(ranked)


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
            target_days = [n + h] + (list(range(max(1, n - 27), n + 1)) if h == 1 else [])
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("input", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    panels, selected_count, _ = daily_panel(args.input, config)
    sys.path.insert(0, str(args.source))
    sys.path.insert(0, str(args.source / "SCM_Project"))
    import claudebuild as preprocess
    import finalmodel as fm
    import lightgbm as lgb

    if args.smoke:
        fm.LGBM_PARAMS["n_estimators"] = 8
    cal, phase, _, _, cats = fm.load_context()
    warnings = ["claudebuild.make_features로 업로드 시계열 특징을 만들고 기존 과거 자료와 함께 LightGBM을 학습합니다. 원본 평가 파이프라인의 시간순 보정·분위수는 신규 자료에 재사용하지 않습니다."]
    if any(str(part["path"].iloc[-1]) not in cats["path"] for part in panels):
        warnings.append("새 품목의 분류 경로가 원래 학습 범주에 없어 해당 범주 특징은 미지 값으로 처리됩니다.")
    if any(part["traffic"].isna().all() for part in panels):
        warnings.append("방문량 컬럼이 없어 방문량 특징은 결측으로 처리됩니다.")
    future, holdout, user_training, outside_calendar = feature_rows(panels, preprocess, cal, fm.ev.ACTIVE_WINDOW)
    if outside_calendar:
        warnings.append("원본 trans-prod 달력 밖의 날짜에는 미국 공휴일 특징을 추정하지 않고 '없음'으로 처리합니다.")
    predictions = []
    holdout_predictions = []
    model_dir = args.output / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    for h in range(1, 8):
        print(f"SCM horizon {h}/7: historical + uploaded data -> LightGBM", flush=True)
        train = pd.read_parquet(args.source / f"SCM_Project/data/cache/features_h{h}.parquet")
        train = fm.add_context(train[train["target"].notna()], cal, phase)
        future_rows = [row for row in future if row["h"] == h]
        if not future_rows:
            continue
        test = pd.DataFrame(future_rows)
        test["dow_real"] = pd.Categorical(test["dow_real"], categories=range(7))
        user_rows = pd.DataFrame([row for horizon, row in user_training if horizon == h])
        if user_rows.empty:
            warnings.append(f"h={h}: 업로드 이력이 짧아 사용자별 학습 행이 없습니다. 기존 학습 데이터로만 예측합니다.")
        else:
            for field in ("path", "commodity"):
                cats[field] = sorted(set(cats[field]) | set(user_rows[field].dropna().astype(str)))
        historical = train[(train["DAY"] > fm.EDGE_SKIP) & train["active"]]
        training = pd.concat([historical, user_rows], ignore_index=True) if not user_rows.empty else historical
        training["dow_real"] = pd.Categorical(training["dow_real"], categories=range(7))
        weights = np.r_[np.ones(len(historical)), np.full(len(user_rows), 20.0)]
        fitted = lgb.LGBMRegressor(**fm.LGBM_PARAMS)
        fitted.fit(fm.prep_X(training, cats), training["target"], sample_weight=weights)
        fitted.booster_.save_model(str(model_dir / f"lightgbm_h{h}.txt"))
        values = np.clip(fitted.predict(fm.prep_X(test, cats)), 0, None)
        for row, value in zip(future_rows, values):
            result = {"store": row["store"], "item": row["item"], "originDate": row["origin_date"],
                      "targetDate": row["target_date"], "h": row["h"], "forecast": round(float(value), 4)}
            predictions.append(result)
        if h == 1 and holdout:
            holdout_frame = pd.DataFrame(holdout)
            holdout_frame["dow_real"] = pd.Categorical(holdout_frame["dow_real"], categories=range(7))
            baseline = fm.fit_predict(lgb, train, int(train["DAY"].max()) + 1, holdout_frame, cats)
            for row, value in zip(holdout, baseline):
                holdout_predictions.append({"store": row["store"], "item": row["item"],
                                            "actual": row["actual"], "forecast": float(value)})
        del train
    output = {"source": "SCM_Project/claudebuild.py + uploaded-data LightGBM training",
              "model": {"family": "LightGBM", "trainingRows": len(user_training),
                        "horizons": 7, "storage": "user-scoped models/<upload-id>/lightgbm_h*.txt"},
              "unit": "개" if config["unit"] != "normalized" else "복원된 개수",
              "nSeries": selected_count, "forecasts": predictions, "warnings": warnings,
              "holdoutDays": 28, "inventoryPlans": [], "discount": None}
    if config.get("runDiscount", True):
        from inventory_plan import Z, freshness, initial_stock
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
            for item_row in enriched.to_dict(orient="records"):
                if pd.isna(item_row["shelf_life_days"]):
                    warnings.append(f"{item_row['item']}: 유통기한(일) 매핑이 없어 할인 실험을 생략했어요. 수요예측은 유지됩니다.")
                    continue
                lifetime = int(item_row["shelf_life_days"])
                curve = expand_forecast([item_row[f"q_h{h}"] for h in range(1, 8)], lifetime)
                stock = initial_stock(curve, float(item_row["sigma_e"]), lifetime)
                safety = Z * float(item_row["sigma_e"]) * math.sqrt(lifetime)
                expected = sum(curve[lifetime - day] * freshness(day, lifetime)
                               for day in range(1, lifetime + 1))
                item_row["initial_stock"] = stock
                item_row["initial_stock_source"] = "forecast_95pct_safety"
                output["inventoryPlans"].append({"item": item_row["item"], "initialStock": stock,
                                                 "expectedDemand": round(expected, 2),
                                                 "safetyStock": round(safety, 2),
                                                 "shelfLifeDays": lifetime,
                                                 "shelfLifeSource": item_row["shelf_life_source"],
                                                 "stockSource": "forecast_95pct_safety"})
        from discount_beta_pipeline import estimate_discount_betas, normalize_category, prepare_discount_history
        history_rows = []
        for part in panels:
            item_name = str(part["item"].iloc[0])
            source_path = str(part["path"].iloc[-1])
            commodity = normalize_category(str(part["commodity"].iloc[-1]) or config["category"])
            sub = normalize_category(source_path.rsplit(" > ", 1)[-1] if " > " in source_path else item_name)
            valid = part.loc[part["day_observed"] & part["discount_observed"]]
            for row in valid.itertuples(index=False):
                history_rows.append({"date": row.date, "product_id": item_name,
                                     "store_id": row.store, "quantity": max(0, round(float(row.quantity))),
                                     "discount_rate": float(row.discount),
                                     "commodity": commodity, "sub_commodity": sub})
        targets = []
        beta_items = []
        for part in panels:
            item_name = str(part["item"].iloc[0])
            store_name = str(part["store"].iloc[0])
            source_path = str(part["path"].iloc[-1])
            commodity = normalize_category(str(part["commodity"].iloc[-1]) or config["category"])
            sub = normalize_category(source_path.rsplit(" > ", 1)[-1] if " > " in source_path else item_name)
            targets.append((commodity, sub))
            beta_items.append({"store": store_name, "item": item_name,
                               "commodity": commodity, "sub_commodity": sub})
        if history_rows:
            prepared = prepare_discount_history(pd.DataFrame(history_rows))
            beta_table = estimate_discount_betas(prepared, targets=targets)
        else:
            beta_table = pd.DataFrame([{"commodity": commodity, "sub_commodity": sub,
                                        "final_beta": np.nan, "beta_source": "unavailable",
                                        "n_obs": 0, "n_discount": 0}
                                       for commodity, sub in sorted(set(targets))])
            warnings.append("관측된 할인율 이력이 없어 β를 추정할 수 없습니다. 할인 추천은 표시하지 않습니다.")
        output["discount"] = {"assumption": "최종 β는 관측된 과거 할인·판매 이력에서만 추정합니다. 자동 할인 결과는 초기재고 계획·새 상품 유통기한·마지막 관측 가격을 사용한 시나리오입니다. 실제 현재 재고·남은 유통기한·정가를 입력하면 다시 계산합니다.",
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
                                       "remaining_shelf_life": plan["shelfLifeDays"],
                                       "price": float(prices.iloc[-1]),
                                       "disposal_cost_rate": config.get("disposalCostRate", 0.05)}])
            metadata = pd.DataFrame([{"product_id": item, "commodity": relation["commodity"],
                                      "sub_commodity": relation["sub_commodity"],
                                      "shelf_life_days": plan["shelfLifeDays"]}])
            decision = run_dynamic_discount_pipeline(pd.DataFrame(), future, inventory, metadata,
                                                     refresh_beta=False, beta_table=beta_table)
            record = json.loads(decision.to_json(orient="records", force_ascii=False, date_format="iso"))[0]
            record["input_source"] = "initial_stock_plan_and_latest_observed_price"
            output["discount"]["decisions"].append(record)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "analysis.json").write_text(json.dumps(output, ensure_ascii=False), encoding="utf-8")
    print(f"RESULT:{args.output / 'analysis.json'}", flush=True)


if __name__ == "__main__":
    main()
