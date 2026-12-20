"""M15 and M30 paper-trading versions, below the H1 bot.

Same three primary families and textbook parameters as the H1
research (donchian, bollinger, macd), decision candles in liquid
hours 08:00-18:00 broker-server time, stop and target distances from
half the previous day's daily ATR. Each raw version is the control.
Beside it, an AI version takes only the setups a meta-model trained
on that timeframe's own history scores above a fixed threshold, the
same meta-labeling recipe as the H1 bot. The raw setup is always
recorded, so raw against AI stays a clean comparison.

Historical numbers below come from a backtest of exactly these rules
on 2014-2023 confirmation data with the research engine, textbook
parameters, no tuning; the AI numbers are walk-forward, each model
trained only on setups before the block it judged. Raw families all
lost money there and the AI filter only helped some of them, so
these versions are experimental evidence collectors, not proven
setups. Each version keeps its own simulated portfolio.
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
RESEARCH = Path.home() / "workspace" / "xauusd-research"
sys.path.insert(0, str(RESEARCH))
sys.path.insert(0, str(ROOT))

from bot import daily_atr_unit, fetch  # noqa: E402
from news_filter import load_calendar, news_record  # noqa: E402
from sizing import current_balance, lot_line, version_of  # noqa: E402
from scripts.round2_common import TEXTBOOK  # noqa: E402
from scripts.run_search import generate  # noqa: E402
from src.features.matrix import feature_matrix  # noqa: E402

SERVER_TZ = ZoneInfo("Europe/Bucharest")
FAMILIES = ("donchian", "bollinger", "macd")
TIMEFRAMES = {
    "15m": {"seconds": 900, "fetch_tf": "15", "label": "M15"},
    "30m": {"seconds": 1800, "fetch_tf": "30", "label": "M30"},
    "15m_ai": {"label": "M15-AI"},
    "15m_news": {"label": "M15-AI + Berita"},
    "30m_ai": {"label": "M30-AI"},
}
# Same fixed thresholds as the H1 meta candidates, chosen in advance.
AI_THRESHOLDS = {"donchian": 0.50, "bollinger": 0.55, "macd": 0.50}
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
    # Walk-forward 2014-2023 after the AI filter, same backtest.
    "m15_ai_donchian": {"win_rate_pct": 49.8, "expectancy_r": 0.070,
                        "n_trades": 607},
    "m15_ai_bollinger": {"win_rate_pct": 42.7, "expectancy_r": -0.199,
                         "n_trades": 218},
    "m15_ai_macd": {"win_rate_pct": 46.2, "expectancy_r": 0.002,
                    "n_trades": 416},
    "m30_ai_donchian": {"win_rate_pct": 47.3, "expectancy_r": 0.010,
                        "n_trades": 655},
    "m30_ai_bollinger": {"win_rate_pct": 50.9, "expectancy_r": -0.046,
                         "n_trades": 277},
    "m30_ai_macd": {"win_rate_pct": 48.0, "expectancy_r": -0.001,
                    "n_trades": 273},
    # News-filter clone of M15-AI: no separate backtest, the twin's
    # numbers are shown until live evidence separates them.
    "m15_news_donchian": {"win_rate_pct": 49.8, "expectancy_r": 0.070,
                          "n_trades": 607},
    "m15_news_bollinger": {"win_rate_pct": 42.7,
                           "expectancy_r": -0.199, "n_trades": 218},
    "m15_news_macd": {"win_rate_pct": 46.2, "expectancy_r": 0.002,
                      "n_trades": 416},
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
    """Meta-model score for a setup on the latest closed candle."""
    with open(ROOT / f"model_{timeframe}_{family}.pkl", "rb") as handle:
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
            record = {
                "candidate": f"m{timeframe[:-1]}_{family}",
                "timeframe": timeframe,
                "direction": "LONG" if setup.direction == 1
                             else "SHORT",
                "entry_reference": float(last["close"]),
                "stop_loss": round(float(setup.stop_loss), 2),
                "take_profit": round(float(setup.take_profit), 2),
                "decision_candle_time": int(last["time"]),
                "evaluated_at": datetime.fromtimestamp(
                    now_ts, timezone.utc).isoformat(),
            }
            found.append(record)
            probability = ai_probability(
                timeframe, family, bars, atr_unit, daily, last_idx)
            if probability >= AI_THRESHOLDS[family]:
                ai = ai_record(record, probability)
                found.append(ai)
                if timeframe == "15m":
                    news = news_record(
                        ai, calendar or load_calendar(),
                        int(last["time"]) + seconds)
                    if news is not None:
                        found.append(news)
    return found, int(last["time"])


def _id_number(value: float, digits: int) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def format_message(record: dict,
                   balance: float | None = None) -> str:
    if balance is None:
        balance = current_balance(version_of(record["candidate"]))
    label = TIMEFRAMES[record["timeframe"]]["label"]
    stats = RECORD[record["candidate"]]
    family = record["candidate"].rsplit("_", 1)[1]
    risk_reward = TEXTBOOK[family]["tp_atr"] / TEXTBOOK[family]["sl_atr"]
    if record.get("news_filter") == "passed":
        probability = record["model_probability"]
        history = (
            "Setup ini lolos saringan berita: entry tidak berada "
            "di jendela pengumuman besar Amerika, dan posisi versi "
            "ini ditutup sebelum pengumuman besar berikutnya.\n"
            f"Analisis AI: peluang {probability:.0%} trade seperti "
            "ini untung, dinilai dari pola setup serupa di masa "
            "lalu. AI tidak tahu apakah take profit akan kena.\n"
            f"Historis kembarannya tanpa saringan berita: menang "
            f"{_id_number(stats['win_rate_pct'], 1)}% dari "
            f"{stats['n_trades']} trade uji historis 2014-2023, "
            f"rata-rata {_id_number(stats['expectancy_r'], 3)}R per "
            "trade. Saringan berita sendiri belum terbukti "
            "membantu, ini yang sedang diuji.\n")
        if record.get("next_event_name"):
            when = datetime.fromisoformat(
                record["next_event_time_utc"]) \
                .astimezone(ZoneInfo("Asia/Jakarta"))
            history += (
                f"Pengumuman besar berikutnya: "
                f"{record['next_event_name']}, "
                f"{when:%d %b %H:%M} WIB.\n")
        if record.get("calendar_stale"):
            history += (
                "Catatan: kalender berita hampir habis masa "
                "berlakunya, saringan ini mungkin melewatkan "
                "pengumuman yang belum tercatat.\n")
    elif "model_probability" in record:
        probability = record["model_probability"]
        history = (
            f"Analisis AI: peluang {probability:.0%} trade seperti "
            "ini untung, dinilai dari pola setup serupa di masa "
            "lalu. AI tidak tahu apakah take profit akan kena.\n"
            f"Historis sesudah saringan AI: menang "
            f"{_id_number(stats['win_rate_pct'], 1)}% dari "
            f"{stats['n_trades']} trade uji historis 2014-2023, "
            f"rata-rata {_id_number(stats['expectancy_r'], 3)}R per "
            "trade (belum terbukti menang di live)\n")
    else:
        history = (
            f"Keyakinan historis: menang "
            f"{_id_number(stats['win_rate_pct'], 1)}% dari "
            f"{stats['n_trades']} trade backtest 2014-2023, "
            f"rata-rata {_id_number(stats['expectancy_r'], 3)}R per "
            "trade (negatif, belum terbukti menang)\n")
    return (
        f"SETUP XAU/USD {record['direction']} (paper, versi {label}, "
        "eksperimental)\n"
        f"Kandidat: {record['candidate']}\n"
        + history +
        f"Entry sekitar: {record['entry_reference']:.2f}\n"
        f"Stop loss: {record['stop_loss']:.2f}\n"
        f"Take profit: {record['take_profit']:.2f}\n"
        + lot_line(balance, record["entry_reference"],
                   record["stop_loss"]) + "\n"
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
