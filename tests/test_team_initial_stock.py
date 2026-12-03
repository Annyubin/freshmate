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


def test_demo_stock_follows_block_mean_plus_k_sigma():
    k = tis.demo_k()
    # Demo uses the teammate's fixed 혼돈형 scenario (initial_stock_혼돈형.py defaults).
    assert k["source"] == "scenario_혼돈형" and k["by_window"] == {3: 3.0, 4: -0.2, 5: 3.0, 7: 0.0}
    plan = tis.demo_plans("2007-02-21", {"BANANAS": 3, "APPLES GALA (BULK&BAG)": 7})
    for item, w in (("BANANAS", 3), ("APPLES GALA (BULK&BAG)", 7)):
        p = plan[item]
        assert p["windowDays"] == w
        assert p["safetyK"] == k["by_window"][w]
        assert p["initialStock"] == math.ceil(max(p["blockMean"] + p["safetyK"] * p["blockStd"], 0) - 1e-9) \
            or abs(p["initialStock"] - (p["blockMean"] + p["safetyK"] * p["blockStd"])) < 1.01


def test_dashboard_uses_team_stock():
    items = json.loads((ROOT / "public/data/forecast-dashboard.json").read_text(encoding="utf-8"))["items"]
    banana = next(item for item in items if item["id"] == "BANANAS")["simulation"]
    assert banana["stockSource"] == "team_initial_stock" and banana["windowDays"] == 3


def test_upload_k_search_never_goes_above_the_mean():
    import inspect
    # Teammate's new safety_k_search caps k at k_max = 0 by default (no stock above the mean).
    assert inspect.signature(tis.team_k.select_k).parameters["k_max"].default == 0.0
