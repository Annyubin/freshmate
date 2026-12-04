"""The site uses the teammate initial-stock code (초기재고/) unchanged."""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
import team_initial_stock as tis  # noqa: E402


def test_site_imports_teammate_folder_directly():
    assert Path(tis.team.__file__).resolve() == (ROOT / "초기재고/initial_stock.py").resolve()


def test_demo_stock_is_mean_with_fixed_random_cut():
    k = tis.demo_k()
    # Demo uses the teammate's 기본형 + 랜덤 감소 file: k = 0, half of the items cut by 30–60% (fixed seed).
    assert k["source"] == "scenario_기본형_랜덤감소" and k["global_k"] == 0.0 and not k["by_window"]
    assert k["halve"]["frac"] == 0.5 and (k["halve"]["cut_min"], k["halve"]["cut_max"]) == (0.3, 0.6)
    cuts = tis.demo_cuts(k)
    assert cuts == tis.demo_cuts(k)                       # same items every run (fixed seed)
    assert all(0.3 <= rate <= 0.6 for rate in cuts.values())
    plan = tis.demo_plans("2007-02-21", {"BANANAS": 3, "APPLES GALA (BULK&BAG)": 7})
    for item, w in (("BANANAS", 3), ("APPLES GALA (BULK&BAG)", 7)):
        p = plan[item]
        assert p["windowDays"] == w and p["safetyK"] == 0.0
        assert p["stockBeforeCut"] == math.ceil(p["blockMean"] - 1e-9)
        expected = p["stockBeforeCut"] if p["cutRate"] is None else math.ceil(p["blockMean"] * (1 - p["cutRate"]) - 1e-9)
        assert p["initialStock"] == expected
    assert plan["APPLES GALA (BULK&BAG)"]["cutRate"] == cuts["APPLES GALA (BULK&BAG)"]


def test_dashboard_uses_team_stock():
    items = json.loads((ROOT / "public/data/forecast-dashboard.json").read_text(encoding="utf-8"))["items"]
    banana = next(item for item in items if item["id"] == "BANANAS")["simulation"]
    assert banana["stockSource"] == "team_initial_stock" and banana["windowDays"] == 3


def test_upload_k_search_never_goes_above_the_mean():
    import inspect
    # Teammate's new safety_k_search caps k at k_max = 0 by default (no stock above the mean).
    assert inspect.signature(tis.team_k.select_k).parameters["k_max"].default == 0.0
