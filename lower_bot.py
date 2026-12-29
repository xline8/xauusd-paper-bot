"""M15 and M30 paper-trading versions, below the H1 bot.

Same three primary families and textbook parameters as the H1
research (donchian, bollinger, macd), decision candles in liquid
hours 08:00-18:00 broker-server time, stop and target distances from
half the previous day's daily ATR. Each raw version is the control.
Beside it, an AI version takes only the setups a meta-model trained
on that timeframe's own history scores above a fixed threshold, the
same meta-labeling recipe as the H1 bot. The raw setup is always
recorded, so raw against AI stays a clean comparison.

Stop loss is a fixed 52.5 pips (5.25 price units) for every
version since the realistic-broker conversion on 2026-12-21; take
profit keeps each family's risk:reward. Raw historical numbers
below are the fixed-stop backtest on 2014-2023 confirmation data
with 0.30 costs. AI and news candidates have no fixed-stop
backtest yet, so their messages say so. All raw families lost
money in that backtest; these versions are experimental evidence
collectors, not proven setups. Each version keeps its own
simulated portfolio under real broker lot rules.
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
from news_filter import load_calendar, news_record  # noqa: E402
from messages import render_lower_messages  # noqa: E402
from sizing import (current_balance, fixed_levels, is_dead,  # noqa: E402
                    revive_dead_versions, version_of)
from strategies import TEXTBOOK, feature_matrix, generate  # noqa: E402

SERVER_TZ = ZoneInfo("Europe/Bucharest")
FAMILIES = ("donchian", "bollinger", "macd")
TIMEFRAMES = {
    "15m": {"seconds": 900, "fetch_tf": "15"},
    "30m": {"seconds": 1800, "fetch_tf": "30"},
    "15m_ai": {},
    "15m_news": {},
    "30m_ai": {},
}
# Same fixed thresholds as the H1 meta candidates, chosen in advance.
AI_THRESHOLDS = {"donchian": 0.50, "bollinger": 0.55, "macd": 0.50}
# Fixed 52.5 pip stop backtest 2014-2023, costs 0.30 included.
# Raw families only; AI and news candidates are not backtested
# under this stop yet and carry no historical expectancy.
RECORD = {
    "m15_donchian": {"win_rate_pct": 41.7, "expectancy_r": -0.060,
                     "n_trades": 5253},
    "m15_bollinger": {"win_rate_pct": 50.0, "expectancy_r": -0.052,
                      "n_trades": 5297},
    "m15_macd": {"win_rate_pct": 41.8, "expectancy_r": -0.061,
                 "n_trades": 4610},
    "m30_donchian": {"win_rate_pct": 41.7, "expectancy_r": -0.067,
                     "n_trades": 3930},
    "m30_bollinger": {"win_rate_pct": 49.3, "expectancy_r": -0.055,
                      "n_trades": 3784},
    "m30_macd": {"win_rate_pct": 41.4, "expectancy_r": -0.080,
                 "n_trades": 3238},
}


def m30_due(minute: int) -> bool:
    """Runs land at :02/:17/:32/:47; a 30m candle just closed at
    :00 and :30, so only the :02 and :32 runs check M30."""
    return minute % 30 < 15


def build_bars(candles: list[dict]) -> pd.DataFrame:
    bars = pd.DataFrame(candles).rename(columns={
        "open": "Open", "high": "High", "low": "Low",
        "close": "Close", "volume": "Volume"})
    bars["ts_server"] = pd.to_datetime(
        bars["time"], unit="s", utc=True) \
        .dt.tz_convert(SERVER_TZ).dt.tz_localize(None)
    bars["hour_server"] = bars["ts_server"].dt.hour
    bars["dow"] = bars["ts_server"].dt.day_of_week
    bars["log_ret"] = np.log(bars["Close"] / bars["Close"].shift(1))
    bars["range_pct"] = (bars["High"] - bars["Low"]) / bars["Close"]
    tr = pd.concat([bars["High"] - bars["Low"],
                    (bars["High"] - bars["Close"].shift()).abs(),
                    (bars["Low"] - bars["Close"].shift()).abs()],
                   axis=1).max(axis=1)
    bars["atr_14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    bars["atr_pct"] = bars["atr_14"] / bars["Close"]
    return bars


def ai_probability(timeframe: str, family: str, bars: pd.DataFrame,
                   atr_unit: pd.Series, daily: list[dict],
                   last_idx: int) -> float:
    """Meta-model score, or None when no model file is present.

    Model files stay out of git, so a fresh clone has none; the
    raw versions still run and only the AI copies are skipped.
    """
    model_path = ROOT / f"model_{timeframe}_{family}.pkl"
    if not model_path.exists():
        return None
    with open(model_path, "rb") as handle:
        bundle = pickle.load(handle)
    daily_frame = pd.DataFrame(daily).rename(columns={
        "open": "Open", "high": "High", "low": "Low",
        "close": "Close", "volume": "Volume"})
    daily_frame["ts_server"] = pd.to_datetime(
        daily_frame["time"], unit="s", utc=True) \
        .dt.tz_convert(SERVER_TZ).dt.tz_localize(None)
    matrix = feature_matrix(bars, atr_unit, daily_frame)
    features = matrix[bundle["columns"]].iloc[[last_idx]]
    return float(bundle["model"].predict_proba(features)[0, 1])


def ai_record(raw: dict, probability: float) -> dict:
    """The AI version's copy of a raw setup it chose to take."""
    timeframe, family = raw["candidate"].split("_", 1)
    return {**raw,
            "candidate": f"{timeframe}_ai_{family}",
            "timeframe": f"{raw['timeframe']}_ai",
            "model_probability": round(probability, 3)}


def check_timeframe(timeframe: str, candles: list[dict],
                    daily: list[dict], now_ts: int,
                    state: dict,
                    calendar: dict | None = None,
                    ) -> tuple[list[dict], int | None]:
    """Setups on the latest closed candle, and that candle's time.

    Returns no checked candle when the latest closed candle is stale
    (market closed or data lagging) or was already checked, so a
    backdated setup can never be recorded.
    """
    seconds = TIMEFRAMES[timeframe]["seconds"]
    closed = [c for c in candles if c["time"] + seconds <= now_ts]
    if not closed:
        return [], None
    last = closed[-1]
    candle_end = last["time"] + seconds
    if now_ts - candle_end > seconds:
        return [], None
    if state.get(timeframe) == last["time"]:
        return [], None
    now_day = datetime.fromtimestamp(now_ts, SERVER_TZ).date()
    candle_day = datetime.fromtimestamp(last["time"], SERVER_TZ).date()
    if candle_day != now_day:
        return [], None

    bars = build_bars(candles)
    last_idx = int(bars.index[bars["time"] == last["time"]][-1])
    atr_unit = pd.Series(daily_atr_unit(daily), index=bars.index)
    found = []
    for family in FAMILIES:
        setups = generate(family, bars, atr_unit, None,
                          TEXTBOOK[family])
        for setup in setups:
            if setup.decision_idx != last_idx:
                continue
            stop_loss, take_profit = fixed_levels(
                float(last["close"]), setup.direction, family)
            record = {
                "candidate": f"m{timeframe[:-1]}_{family}",
                "timeframe": timeframe,
                "direction": "LONG" if setup.direction == 1
                             else "SHORT",
                "entry_reference": float(last["close"]),
                "stop_loss": stop_loss,
                "take_profit": take_profit,
                "decision_candle_time": int(last["time"]),
                "evaluated_at": datetime.fromtimestamp(
                    now_ts, timezone.utc).isoformat(),
            }
            found.append(record)
            probability = ai_probability(
                timeframe, family, bars, atr_unit, daily, last_idx)
            if probability is not None \
                    and probability >= AI_THRESHOLDS[family]:
                ai = ai_record(record, probability)
                found.append(ai)
                if timeframe == "15m":
                    news = news_record(
                        ai, calendar or load_calendar(),
                        int(last["time"]) + seconds)
                    if news is not None:
                        found.append(news)
    return found, int(last["time"])


def _item(record: dict, balance: float | None = None) -> dict:
    if balance is None:
        balance = current_balance(version_of(record["candidate"]))
    family = record["candidate"].rsplit("_", 1)[1]
    return {"record": record, "balance": balance,
            "stats": RECORD.get(record["candidate"]),
            "risk_reward": TEXTBOOK[family]["tp_atr"]
            / TEXTBOOK[family]["sl_atr"]}


def format_message(record: dict,
                   balance: float | None = None) -> str:
    return render_lower_messages([_item(record, balance)])


def format_messages(records: list[dict]) -> str:
    return render_lower_messages([_item(r) for r in records])


def main() -> int:
    revive_dead_versions()
    now = datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    state_path = ROOT / "lower_state.json"
    state = json.loads(state_path.read_text()) \
        if state_path.exists() else {}

    due = ["15m"] + (["30m"] if m30_due(now.minute) else [])
    daily = None
    found_records = []
    for timeframe in due:
        candles = fetch(TIMEFRAMES[timeframe]["fetch_tf"], 1000)
        if daily is None:
            daily = fetch("D", 60)
        found, checked = check_timeframe(
            timeframe, candles, daily, now_ts, state)
        if checked is not None:
            state[timeframe] = checked
        for record in found:
            if is_dead(version_of(record["candidate"])):
                continue
            with open(ROOT / "setups.jsonl", "a") as handle:
                handle.write(json.dumps(record) + "\n")
            found_records.append(record)
    state_path.write_text(json.dumps(state))

    print(format_messages(found_records)
          if found_records else "NO_SETUP")
    return 0


if __name__ == "__main__":
    sys.exit(main())
