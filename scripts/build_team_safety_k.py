"""Demo initial-stock scenario for the team rule → model/results/team_safety_k.json.

Since 2026-12-04 the demo uses the teammate's "기본형 + 랜덤 감소" file
(초기재고/initial_stock_기본형_랜덤감소.py): k = 0 (average W-day sales) and, to show short stock,
a random share of items (--halve-frac, default 50%) gets its stock cut by a random 30–60%
(--halve-cut-min/--halve-cut-max). The values are read from that file's command-line defaults, so a
new teammate file is picked up by re-running this script. The teammate default seed is random, so the
demo fixes DEMO_SEED to keep the same items cut on every run and every date.
User uploads still pick k automatically (safety_k_search, k ≤ k_max = 0) in model/team_initial_stock.py.

Run: python scripts/build_team_safety_k.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "model"))
import team_initial_stock as tis  # noqa: E402

SCENARIO = "기본형_랜덤감소"
DEMO_SEED = 20261204  # fixed so the same items are cut on every run (teammate default: random)
SCENARIO_FILE = ROOT / "초기재고" / f"initial_stock_{SCENARIO}.py"


def scenario_k(path=SCENARIO_FILE):
    text = Path(path).read_text(encoding="utf-8")
    global_k = re.search(r'"--safety-k",\s*type=float,\s*default=(-?[\d.]+)', text)
    by_window = re.search(r'"--safety-k-by-window",\s*default="([^"]*)"', text)
    pairs = [part.split(":") for part in (by_window.group(1) if by_window else "").split(",") if part.strip()]
    number = lambda flag, fallback: float(m.group(1)) if (m := re.search(
        rf'"{flag}",\s*type=float,\s*default=(-?[\d.]+)', text)) else fallback
    return {"global_k": float(global_k.group(1)) if global_k else 0.0,
            "by_window": {int(w): float(k) for w, k in pairs},
            "halve": {"frac": number("--halve-frac", 0.0), "cut_min": number("--halve-cut-min", 0.3),
                      "cut_max": number("--halve-cut-max", 0.6), "seed": DEMO_SEED},
            "source": f"scenario_{SCENARIO}", "scenario_file": SCENARIO_FILE.name}


def main():
    k = scenario_k()
    tis.K_FILE.write_text(json.dumps(k, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(k, ensure_ascii=False))


if __name__ == "__main__":
    main()
