"""Monte Carlo check of the SDP markdown policy against "no discount" (offline only).

Spec: Project doc claude/MC_EVALUATION_SPEC.md (2026-12-02).
Not part of the site or the upload pipeline; run once on a PC:

    python scripts/mc_evaluation.py                 # 1,000 runs per item, beta x 0.5/1.0/1.5
    python scripts/mc_evaluation.py --runs 200      # quicker check

Inputs are exactly what the site used for the demo base date (2018-02-21): each item's
`dynamicDiscount` in public/data/forecast-dashboard.json carries the 7-day forecast,
the team initial stock, the v5 shelf life ("just arrived"), the final beta, price 1.0,
disposal 0.05 and cost rate 0.6. Freshness exponent 2.0 as in model/model_b_sdp.py.

One run of one item:
  start with the initial stock I0 and shelf life L; for t = L..1 (day h = L-t+1)
    d   = policy(t, stock)                     (0% for "no discount", SDP policy table otherwise)
    lam = q(h) * g(t) * exp(beta_true * -ln(1-d)),  g(t) = 1 - ((L-t)/L)^2
    X   = Poisson(lam) drawn from a shared uniform U[run, day] (inverse CDF)
    sold = min(stock, X); stock -= sold
  leftover stock at the end is disposed.
  profit = sum(price*(1-d)*sold) - disposal*price*leftover - cost_rate*price*I0

Both policies use the same uniforms (common random numbers, fixed seed per item).
beta sensitivity: demand uses beta_true = estimated beta x {0.5, 1.0, 1.5}; the SDP policy is
always the one solved with the estimated beta (what the site recommends).

Outputs (model/results/):
  mc_evaluation.csv          one row per item x beta multiplier x policy
  mc_evaluation_summary.csv  totals per beta multiplier x policy
  mc_evaluation.png          summary figure
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import poisson

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
from model_b_sdp import SDPDynamicMarkdown  # noqa: E402

DASHBOARD = ROOT / "public/data/forecast-dashboard.json"
OUT_DIR = ROOT / "model/results"
FRESHNESS_BETA = 2.0
MULTIPLIERS = (0.5, 1.0, 1.5)


def load_items(path=DASHBOARD):
    """Items whose site discount result is ok, with the inputs the site used."""
    items = json.loads(Path(path).read_text(encoding="utf-8"))["items"]
    rows = []
    for item in items:
        dd = item.get("dynamicDiscount") or {}
        if dd.get("status") != "ok":
            continue
        rows.append({"item": item["id"], "commodity": dd["commodity"], "sub_commodity": dd["sub_commodity"],
                     "q_by_day": [float(v) for v in dd["q_by_day"]], "inventory": int(dd["current_inventory"]),
                     "life": int(dd["remaining_shelf_life"]), "beta": float(dd["final_beta"]),
                     "price": float(dd.get("price", 1.0)), "cost_rate": float(dd.get("cost_rate_assumption", 0.6)),
                     "disposal": float(dd.get("disposal_cost_rate", 0.05)),
                     "site_discount": dd.get("recommended_discount_percent")})
    return rows


def solve_sdp(row, discounts=None):
    """discounts=(0.0,) gives the exact expectation of "never discount" (used as a sanity check)."""
    table = pd.DataFrame({"commodity": [row["commodity"]], "sub_commodity": [row["sub_commodity"]],
                          "final_beta": [row["beta"]], "beta_source": ["mc_evaluation"]})
    extra = {} if discounts is None else {"discounts": discounts}
    return SDPDynamicMarkdown(row["q_by_day"], row["life"], table, row["commodity"], row["sub_commodity"],
                              freshness_beta=FRESHNESS_BETA, price=row["price"],
                              disposal_cost=row["disposal"], I_max=row["inventory"], **extra).solve()


def simulate(row, model, policy, beta_true, uniforms):
    """Vectorised over runs. policy: 'none' or 'sdp'. Returns per-run arrays."""
    runs, life = uniforms.shape
    stock = np.full(runs, row["inventory"], dtype=np.int64)
    revenue = np.zeros(runs)
    sold_total = np.zeros(runs)
    stockout_days = np.zeros(runs)
    discount_days = np.zeros(runs)
    for day in range(life):              # day 0 = arrival day, t = L - day
        t = life - day
        if policy == "sdp":
            rate = model.policy[t, np.minimum(stock, model.I_max)]
        else:
            rate = np.zeros(runs)
        lift = np.exp(beta_true * -np.log1p(-rate))
        lam = model.q_by_day[day] * model.freshness(t) * lift
        demand = poisson.ppf(uniforms[:, day], lam)            # common random numbers via inverse CDF
        demand = np.where(lam > 0, demand, 0.0)
        sold = np.minimum(stock, demand)
        revenue += row["price"] * (1 - rate) * sold
        sold_total += sold
        stockout_days += (demand > stock)
        discount_days += (rate > 0) & (stock > 0)
        stock = stock - sold.astype(np.int64)
    waste = stock.astype(float)
    profit = revenue - row["disposal"] * row["price"] * waste - row["cost_rate"] * row["price"] * row["inventory"]
    return {"profit": profit, "revenue": revenue, "sold": sold_total, "waste": waste,
            "stockout_days": stockout_days, "discount_days": discount_days}


def item_metrics(row, sim, life):
    inv = row["inventory"]
    return {"mean_profit": sim["profit"].mean(), "p5_profit": np.percentile(sim["profit"], 5),
            "mean_revenue": sim["revenue"].mean(), "mean_sold": sim["sold"].mean(),
            "mean_waste": sim["waste"].mean(), "waste_rate": sim["waste"].mean() / inv if inv else np.nan,
            "stockout_day_rate": sim["stockout_days"].mean() / life,
            "stockout_run_rate": (sim["stockout_days"] > 0).mean(),
            "discount_day_rate": sim["discount_days"].mean() / life}


def evaluate(rows, runs=1000, multipliers=MULTIPLIERS, seed=20261202):
    records = []
    for index, row in enumerate(rows):
        model = solve_sdp(row)
        life = row["life"]
        # Fixed seed per item; the same uniforms feed both policies and every beta multiplier.
        uniforms = np.random.default_rng([seed, index]).random((runs, life))
        never = solve_sdp(row, discounts=(0.0,))
        expected = {"none": float(never.V[life, row["inventory"]]), "sdp": float(model.V[life, row["inventory"]])}
        for mult in multipliers:
            for policy in ("none", "sdp"):
                sim = simulate(row, model, policy, row["beta"] * mult, uniforms)
                rec = {"item": row["item"], "beta_estimated": row["beta"], "beta_multiplier": mult,
                       "policy": policy, "inventory": row["inventory"], "shelf_life": life,
                       "site_discount_percent": row["site_discount"], "runs": runs,
                       **item_metrics(row, sim, life)}
                if mult == 1.0:
                    # Exact expectation of (revenue - disposal) from the same recursion; MC should match it.
                    rec["sdp_expected_value"] = expected[policy]
                    rec["mc_value"] = float((sim["revenue"] - row["disposal"] * row["price"] * sim["waste"]).mean())
                records.append(rec)
    return pd.DataFrame(records)


def summarize(detail):
    groups = []
    for (mult, policy), part in detail.groupby(["beta_multiplier", "policy"], sort=True):
        inv = part["inventory"].sum()
        groups.append({"beta_multiplier": mult, "policy": policy, "items": len(part),
                       "total_mean_profit": part["mean_profit"].sum(),
                       "total_p5_profit": part["p5_profit"].sum(),
                       "total_sold": part["mean_sold"].sum(), "total_waste": part["mean_waste"].sum(),
                       "waste_rate": part["mean_waste"].sum() / inv,
                       "stockout_day_rate": part["stockout_day_rate"].mean(),
                       "stockout_run_rate": part["stockout_run_rate"].mean()})
    summary = pd.DataFrame(groups)
    wide = detail.pivot_table(index=["item", "beta_multiplier"], columns="policy",
                              values=["mean_profit", "p5_profit"]).reset_index()
    extra = []
    for mult, part in wide.groupby("beta_multiplier"):
        gain = part[("mean_profit", "sdp")] - part[("mean_profit", "none")]
        extra.append({"beta_multiplier": mult,
                      "items_sdp_better": int((gain > 1e-9).sum()), "items_same": int((gain.abs() <= 1e-9).sum()),
                      "items_sdp_worse": int((gain < -1e-9).sum()),
                      "items_p5_sdp_better_or_same": int((part[("p5_profit", "sdp")] >= part[("p5_profit", "none")] - 1e-9).sum())})
    summary = summary.merge(pd.DataFrame(extra), on="beta_multiplier")
    base = summary[summary.policy == "none"].set_index("beta_multiplier")
    for col in ("total_mean_profit", "total_p5_profit", "total_waste"):
        summary[f"{col}_change_pct_vs_none"] = [
            100 * (getattr(r, col) - base.loc[r.beta_multiplier, col]) / abs(base.loc[r.beta_multiplier, col])
            if base.loc[r.beta_multiplier, col] else np.nan for r in summary.itertuples()]
    return summary


def plot(summary, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labels = [f"β×{m:g}" for m in MULTIPLIERS]
    x = np.arange(len(MULTIPLIERS))
    sdp = summary[summary.policy == "sdp"].set_index("beta_multiplier").loc[list(MULTIPLIERS)]
    none = summary[summary.policy == "none"].set_index("beta_multiplier").loc[list(MULTIPLIERS)]
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.6))
    ax = axes[0]
    for offset, col, color, name in ((-0.18, "total_mean_profit_change_pct_vs_none", "#2f8f5b", "Mean profit"),
                                     (0.18, "total_p5_profit_change_pct_vs_none", "#9cc9a8", "5th-percentile profit")):
        vals = sdp[col].to_numpy()
        bars = ax.bar(x + offset, vals, width=0.36, color=color, label=name)
        for bar, val in zip(bars, vals):
            ax.annotate(f"{val:+.1f}%", (bar.get_x() + bar.get_width() / 2, val), ha="center",
                        va="bottom" if val >= 0 else "top", fontsize=8, xytext=(0, 2 if val >= 0 else -2),
                        textcoords="offset points")
    ax.axhline(0, color="#333", linewidth=0.8)
    ax.set_title("SDP vs no discount: profit change (%)", fontsize=10)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    ax.margins(y=0.2)
    for ax, col, title in ((axes[1], "waste_rate", "Waste / initial stock"),
                           (axes[2], "stockout_run_rate", "Runs with ≥1 stock-out day")):
        ax.bar(x - 0.18, none[col], width=0.36, color="#9aa5a0", label="No discount")
        ax.bar(x + 0.18, sdp[col], width=0.36, color="#2f8f5b", label="SDP")
        ax.set_title(title, fontsize=10)
        ax.set_ylim(0, max(none[col].max(), sdp[col].max()) * 1.3)
        ax.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    for ax in axes:
        ax.set_xticks(x, labels)
        ax.set_xlabel("true β = estimated β × multiplier", fontsize=8)
        ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle(f"Monte Carlo, 1,000 runs per item, {int(sdp['items'].iloc[0])} demo items (SDP policy always solved with the estimated β)",
                 fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=20261202)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    rows = load_items()
    detail = evaluate(rows, runs=args.runs, seed=args.seed)
    summary = summarize(detail)
    args.out.mkdir(parents=True, exist_ok=True)
    detail.to_csv(args.out / "mc_evaluation.csv", index=False, encoding="utf-8-sig")
    summary.to_csv(args.out / "mc_evaluation_summary.csv", index=False, encoding="utf-8-sig")
    plot(summary, args.out / "mc_evaluation.png")
    pd.set_option("display.width", 200)
    print(f"items {len(rows)}, runs {args.runs}")
    print(summary.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
