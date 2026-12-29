"""Hourly paper-trading check: meta-labeled Donchian + pooled.

Runs every hour; only speaks when a primary signal fires in liquid
hours and the meta-model probability clears 0.50, exactly as
backtested in Round 2. Silent otherwise (prints NO_SETUP).
"""

from __future__ import annotations

import json
import pickle
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bot import daily_atr_unit, fetch  # noqa: E402
from cot_whale import fade_allows, load_or_refresh, whale_state  # noqa: E402
from messages import (MESSAGE_SEPARATOR,  # noqa: E402
                      render_hourly_meta,
                      render_whale_message)
from sizing import (current_balance, fixed_levels, is_dead,  # noqa: E402
                    revive_dead_versions)
from strategies import (PRIMARIES, TEXTBOOK, feature_matrix,  # noqa: E402
                        feature_set_columns, generate)

SERVER_TZ = ZoneInfo("Europe/Bucharest")
# family -> (candidate name, probability threshold as backtested)
FAMILY_CANDIDATES = {
    "donchian": ("meta_donchian", 0.50),
    "bollinger": ("meta_bollinger", 0.55),
    "macd": ("meta_macd", 0.50),
}


def candle_is_fresh(candle_time: int, now_ts: float) -> bool:
    # A candle that closed over an hour ago means the market is
    # closed or data is lagging; never record it as a live setup.
    return now_ts - (candle_time + 3600) <= 3600


def build_bars(hourly: list[dict]) -> pd.DataFrame:
    bars = pd.DataFrame(hourly)
    bars = bars.rename(columns={"open": "Open", "high": "High",
                                "low": "Low", "close": "Close",
                                "volume": "Volume"})
    bars["ts_utc"] = pd.to_datetime(bars["time"], unit="s", utc=True)
    bars["ts_server"] = bars["ts_utc"].dt.tz_convert(SERVER_TZ) \
        .dt.tz_localize(None)
    bars["hour_server"] = bars["ts_server"].dt.hour
    bars["dow"] = bars["ts_server"].dt.dayofweek
    bars["log_ret"] = np.log(bars["Close"] / bars["Close"].shift(1))
    bars["range_pct"] = (bars["High"] - bars["Low"]) / bars["Close"]
    tr = pd.concat([bars["High"] - bars["Low"],
                    (bars["High"] - bars["Close"].shift()).abs(),
                    (bars["Low"] - bars["Close"].shift()).abs()],
                   axis=1).max(axis=1)
    bars["atr_14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    bars["atr_pct"] = bars["atr_14"] / bars["Close"]
    return bars


def whale_record(setup, entry_reference: float, candle_time: int,
                 evaluated_at: str, state: dict) -> dict:
    stop_loss, take_profit = fixed_levels(
        entry_reference, setup.direction, "donchian")
    return {
        "evaluated_at": evaluated_at,
        "candidate": "whale_fade_donchian",
        "timeframe": "whale",
        "direction": "LONG" if setup.direction == 1 else "SHORT",
        "entry_reference": entry_reference,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "decision_candle_time": candle_time,
        "cot_report_date": state["report_date"],
        "cot_net": state["net"],
        "cot_change_4w": state["change_4w"],
        "whale_direction": state["whale_direction"],
    }


def format_whale_message(record: dict,
                         balance: float | None = None) -> str:
    if balance is None:
        balance = current_balance("Whale Fade (H1)")
    return render_whale_message(record, balance)


def main() -> int:
    revive_dead_versions()
    hourly = fetch("60", 1000)
    daily = fetch("D", 60)
    bars = build_bars(hourly)
    now = datetime.now(timezone.utc)
    closed = bars[bars["time"] + 3600 <= now.timestamp()]
    if closed.empty:
        print("NO_SETUP")
        return 0
    last_idx = int(closed.index[-1])
    last = bars.iloc[last_idx]
    if not candle_is_fresh(int(last["time"]), now.timestamp()):
        print("NO_SETUP")
        return 0

    state_path = ROOT / "hourly_state.json"
    state = json.loads(state_path.read_text()) if state_path.exists() \
        else {}
    if state.get("last_candle_time") == int(last["time"]):
        print("NO_SETUP")
        return 0
    state_path.write_text(json.dumps(
        {"last_candle_time": int(last["time"])}))

    unit_value = daily_atr_unit(daily)
    atr_unit = pd.Series(unit_value, index=bars.index)
    daily_frame = pd.DataFrame(daily).rename(
        columns={"open": "Open", "high": "High", "low": "Low",
                 "close": "Close", "volume": "Volume"})
    daily_frame["ts_server"] = pd.to_datetime(
        daily_frame["time"], unit="s", utc=True) \
        .dt.tz_convert(SERVER_TZ).dt.tz_localize(None)
    matrix = feature_matrix(bars, atr_unit, daily_frame)
    cols = feature_set_columns("base")

    setups_found = []
    donchian_setups = []
    for family in PRIMARIES:
        setups = generate(family, bars, atr_unit, None, TEXTBOOK[family])
        for setup in setups:
            if setup.decision_idx != last_idx:
                continue
            if family == "donchian":
                donchian_setups.append(setup)
            # Model files stay out of git; a fresh clone has none
            # and only the whale version below can still fire.
            if family in FAMILY_CANDIDATES:
                candidate, threshold = FAMILY_CANDIDATES[family]
                model_path = ROOT / f"model_{family}.pkl"
                if model_path.exists():
                    with open(model_path, "rb") as handle:
                        bundle = pickle.load(handle)
                    features = matrix[bundle["columns"]].iloc[[last_idx]]
                    prob = float(bundle["model"]
                                 .predict_proba(features)[0, 1])
                    if prob >= threshold:
                        setups_found.append(
                            (candidate, setup, prob, family))
            pooled_path = ROOT / "model_pooled.pkl"
            if pooled_path.exists():
                with open(pooled_path, "rb") as handle:
                    bundle = pickle.load(handle)
                features = matrix[cols].iloc[[last_idx]].copy()
                for name in PRIMARIES:
                    features[f"primary_{name}"] = \
                        1.0 if name == family else 0.0
                features = features[bundle["columns"]]
                prob = float(bundle["model"]
                             .predict_proba(features)[0, 1])
                if prob >= 0.50:
                    setups_found.append(("meta_pooled", setup, prob, family))
    if is_dead("H1"):
        setups_found = []

    whale_messages = []
    if donchian_setups and not is_dead("Whale Fade (H1)"):
        server_day = now.astimezone(SERVER_TZ).date()
        state = whale_state(load_or_refresh(), server_day)
        if state is not None:
            for setup in donchian_setups:
                direction = "LONG" if setup.direction == 1 \
                    else "SHORT"
                if not fade_allows(direction,
                                   state["whale_direction"]):
                    continue
                record = whale_record(
                    setup, float(last["Close"]), int(last["time"]),
                    now.isoformat(), state)
                with open(ROOT / "setups.jsonl", "a") as handle:
                    handle.write(json.dumps(record) + "\n")
                whale_messages.append(format_whale_message(record))

    if not setups_found and not whale_messages:
        print("NO_SETUP")
        return 0

    messages = []
    for candidate, setup, prob, family in setups_found:
        direction = "LONG" if setup.direction == 1 else "SHORT"
        entry = float(last["Close"])
        stop_loss, take_profit = fixed_levels(
            entry, setup.direction, family)
        record = {
            "evaluated_at": now.isoformat(),
            "candidate": candidate,
            "primary": setup.reason,
            "direction": direction,
            "model_probability": round(prob, 3),
            "entry_reference": entry,
            "stop_loss": stop_loss,
            "take_profit": take_profit,
        }
        with open(ROOT / "setups.jsonl", "a") as handle:
            handle.write(json.dumps(record) + "\n")
        messages.append(render_hourly_meta(
            candidate, setup.reason, prob, entry, stop_loss,
            take_profit, current_balance("H1"), setup.direction,
            family))
    messages.extend(whale_messages)
    print(MESSAGE_SEPARATOR.join(messages))
    return 0


if __name__ == "__main__":
    sys.exit(main())
