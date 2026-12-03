"""Demo safety factor k for the team initial stock → model/results/team_safety_k.json.

The demo uses the teammate's fixed "혼돈형" scenario (초기재고/initial_stock_혼돈형.py), so the demo
shows both generous and short stock instead of k picked automatically. The k values are read from
that file's command-line defaults (--safety-k, --safety-k-by-window), so a new teammate file is
picked up by re-running this script. User uploads still pick k automatically (safety_k_search,
k ≤ k_max = 0) in model/team_initial_stock.py.

Run: python scripts/build_team_safety_k.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
import team_initial_stock as tis  # noqa: E402

SCENARIO = "혼돈형"
SCENARIO_FILE = ROOT / "초기재고" / f"initial_stock_{SCENARIO}.py"


def scenario_k(path=SCENARIO_FILE):
    text = Path(path).read_text(encoding="utf-8")
    global_k = re.search(r'"--safety-k",\s*type=float,\s*default=(-?[\d.]+)', text)
    by_window = re.search(r'"--safety-k-by-window",\s*default="([^"]*)"', text)
    pairs = [part.split(":") for part in (by_window.group(1) if by_window else "").split(",") if part.strip()]
    return {"global_k": float(global_k.group(1)) if global_k else 0.0,
            "by_window": {int(w): float(k) for w, k in pairs},
            "source": f"scenario_{SCENARIO}", "scenario_file": SCENARIO_FILE.name}


def main():
    k = scenario_k()
    tis.K_FILE.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(k, ensure_ascii=False))


if __name__ == "__main__":
    main()
