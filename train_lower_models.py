"""Train AI meta-filters for the M15 and M30 paper versions.

Same recipe as the H1 meta candidates: primary setups from the
textbook rules, labeled by whether the backtest engine trade made
money, LightGBM on the base feature set, fixed thresholds. Models
are judged walk-forward over the 2014-2023 confirmation blocks,
training only on setups before each block. Final live models train
on every labeled setup up to 2023. Hold-out data is never loaded.
"""

from __future__ import annotations

import pickle
import sys
from pathlib import Path

import lightgbm as lgb
import pandas as pd

ROOT = Path(__file__).resolve().parent
RESEARCH = Path.home() / "workspace" / "xauusd-research"
sys.path.insert(0, str(RESEARCH))
sys.path.insert(0, str(ROOT))

from scripts.round2_common import (TEXTBOOK, evaluate_confirmation,  # noqa: E402
                                   labeled_primary)
from scripts.round2_meta import evaluate_meta  # noqa: E402
from scripts.run_ml import MODEL_PARAMS  # noqa: E402
from scripts.run_search import generate  # noqa: E402
from src.data.split import load_split  # noqa: E402
from src.features.matrix import feature_matrix, feature_set_columns  # noqa: E402

FAMILIES = ("donchian", "bollinger", "macd")
# Same fixed thresholds as the H1 meta candidates, chosen in advance.
THRESHOLDS = {"donchian": 0.50, "bollinger": 0.55, "macd": 0.50}


def context(timeframe: str):
    """Bars up to 2023 plus the daily-ATR unit, as in the H1 research."""
    bars = pd.concat([load_split(timeframe, "train"),
                      load_split(timeframe, "validation")],
                     ignore_index=True)
    daily = pd.concat([load_split("1d", "train"),
                       load_split("1d", "validation")],
                      ignore_index=True)
    daily["date"] = daily["ts_server"].dt.date
    daily["atr_unit_next"] = daily["atr_14"].shift(1) / 2
    lookup = daily.set_index("date")
    atr_unit = bars["ts_server"].dt.date.map(
        lookup["atr_unit_next"]).astype(float)
    return bars, atr_unit, daily


def main() -> int:
    columns = feature_set_columns("base")
    for timeframe in ("15m", "30m"):
        bars, atr_unit, daily = context(timeframe)
        matrix = feature_matrix(bars, atr_unit, daily)
        for family in FAMILIES:
            setups = generate(family, bars, atr_unit, None,
                              TEXTBOOK[family])
            _, raw = evaluate_confirmation(bars, setups)
            rows = labeled_primary(bars, atr_unit, None, family)
            _, filtered, _ = evaluate_meta(
                bars, rows, matrix[columns], THRESHOLDS[family])
            print(
                f"{timeframe} {family}: raw n={raw['n_trades']} "
                f"win={raw['win_rate_pct']:.1f}% exp={raw['expectancy_r']:.4f}R"
                f" | ai n={filtered['n_trades']} "
                f"win={filtered['win_rate_pct']:.1f}% "
                f"exp={filtered['expectancy_r']:.4f}R",
                flush=True)
            model = lgb.LGBMClassifier(**MODEL_PARAMS)
            model.fit(matrix[columns].iloc[
                [r["decision_idx"] for r in rows]],
                [r["label"] for r in rows])
            path = ROOT / f"model_{timeframe}_{family}.pkl"
            with open(path, "wb") as handle:
                pickle.dump({"model": model, "columns": columns}, handle)
            print(f"  saved {path.name} from {len(rows)} labeled setups",
                  flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
