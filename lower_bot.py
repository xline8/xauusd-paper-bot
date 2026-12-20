"""M15 and M30 paper-trading versions, below the H1 bot.

Same three primary families and textbook parameters as the H1
research (donchian, bollinger, macd), decision candles in liquid
hours 08:00-18:00 broker-server time, stop and target distances from
half the previous day's daily ATR. No AI filter: the existing models
were trained on H1 candles and do not transfer silently.

Historical numbers below come from a backtest of exactly these rules
on 2014-2023 confirmation data with the research engine, textbook
parameters, no tuning. Every family lost money there, so these
versions are experimental evidence collectors, not proven setups.
Each version keeps its own simulated portfolio in the close report.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parent
RESEARCH = Path.home() / "workspace" / "xauusd-research"
sys.path.insert(0, str(RESEARCH))
sys.path.insert(0, str(ROOT))

from bot import daily_atr_unit, fetch  # noqa: E402
from scripts.round2_common import TEXTBOOK  # noqa: E402
from scripts.run_search import generate  # noqa: E402

SERVER_TZ = ZoneInfo("Europe/Bucharest")
FAMILIES = ("donchian", "bollinger", "macd")
TIMEFRAMES = {
    "15m": {"seconds": 900, "fetch_tf": "15", "label": "M15"},
    "30m": {"seconds": 1800, "fetch_tf": "30", "label": "M30"},
}
# Backtest 2014-2023, textbook parameters, costs included.
RECORD = {
    "m15_donchian": {"win_rate_pct": 44.8, "expectancy_r": -0.037,
                     "n_trades": 3580},
    "m15_bollinger": {"win_rate_pct": 49.0, "expectancy_r": -0.042,
                      "n_trades": 3539},
    "m15_macd": {"win_rate_pct": 44.9, "expectancy_r": -0.054,
                 "n_trades": 3158},
    "m30_donchian": {"win_rate_pct": 44.9, "expectancy_r": -0.033,
                     "n_trades": 3062},
    "m30_bollinger": {"win_rate_pct": 47.9, "expectancy_r": -0.048,
                      "n_trades": 3053},
    "m30_macd": {"win_rate_pct": 44.3, "expectancy_r": -0.059,
                 "n_trades": 2530},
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
    return bars


def check_timeframe(timeframe: str, candles: list[dict],
                    daily: list[dict], now_ts: int,
                    state: dict) -> tuple[list[dict], int | None]:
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
            found.append({
                "candidate": f"{timeframe}_{family}",
                "timeframe": timeframe,
                "direction": "LONG" if setup.direction == 1
                             else "SHORT",
                "entry_reference": float(last["close"]),
                "stop_loss": round(float(setup.stop_loss), 2),
                "take_profit": round(float(setup.take_profit), 2),
                "decision_candle_time": int(last["time"]),
                "evaluated_at": datetime.fromtimestamp(
                    now_ts, timezone.utc).isoformat(),
            })
    return found, int(last["time"])


def _id_number(value: float, digits: int) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def format_message(record: dict) -> str:
    label = TIMEFRAMES[record["timeframe"]]["label"]
    stats = RECORD[record["candidate"]]
    family = record["candidate"].split("_", 1)[1]
    risk_reward = TEXTBOOK[family]["tp_atr"] / TEXTBOOK[family]["sl_atr"]
    return (
        f"SETUP XAU/USD {record['direction']} (paper, versi {label}, "
        "eksperimental)\n"
        f"Kandidat: {record['candidate']}\n"
        f"Keyakinan historis: menang "
        f"{_id_number(stats['win_rate_pct'], 1)}% dari "
        f"{stats['n_trades']} trade backtest 2014-2023, rata-rata "
        f"{_id_number(stats['expectancy_r'], 3)}R per trade "
        "(negatif, belum terbukti menang)\n"
        f"Entry sekitar: {record['entry_reference']:.2f}\n"
        f"Stop loss: {record['stop_loss']:.2f}\n"
        f"Take profit: {record['take_profit']:.2f}\n"
        f"Risk:reward 1:{_id_number(risk_reward, 1)}, berlaku sampai "
        "akhir hari server\n"
        f"Portofolio versi {label} terpisah, mulai $10, risiko 20% "
        "saldo per setup. Ini pengumpulan bukti forward, bukan saran "
        "keuangan.")


def main() -> int:
    now = datetime.now(timezone.utc)
    now_ts = int(now.timestamp())
    state_path = ROOT / "lower_state.json"
    state = json.loads(state_path.read_text()) \
        if state_path.exists() else {}

    due = ["15m"] + (["30m"] if m30_due(now.minute) else [])
    daily = None
    messages = []
    for timeframe in due:
        candles = fetch(TIMEFRAMES[timeframe]["fetch_tf"], 1000)
        if daily is None:
            daily = fetch("D", 60)
        found, checked = check_timeframe(
            timeframe, candles, daily, now_ts, state)
        if checked is not None:
            state[timeframe] = checked
        for record in found:
            with open(ROOT / "setups.jsonl", "a") as handle:
                handle.write(json.dumps(record) + "\n")
            messages.append(format_message(record))
    state_path.write_text(json.dumps(state))

    print("\n\n".join(messages) if messages else "NO_SETUP")
    return 0


if __name__ == "__main__":
    sys.exit(main())
