"""Strategy families and meta-model features, self-contained.

Copied from the research repo so a fresh clone runs without it:
the six classic generators with textbook parameters, and the
past-only feature matrix the meta-models score. Decisions use
only bars up to the decision bar. Parameters are frozen exactly
as backtested; changing them here changes every version.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Setup:
    """A trading decision made at the close of `decision_idx`."""

    decision_idx: int
    direction: int  # +1 long, -1 short
    stop_loss: float
    take_profit: float
    reason: str = ""


TEXTBOOK = {
    "ema_trend": {"fast": 12, "slow": 26, "sl_atr": 1.0, "tp_atr": 1.5},
    "donchian": {"channel": 24, "trend_filter": False,
                 "sl_atr": 1.0, "tp_atr": 1.5},
    "rsi_mean_reversion": {"period": 14, "band": 30,
                           "sl_atr": 1.0, "tp_atr": 1.0},
    "bollinger": {"mode": "fade", "k": 2.0, "sl_atr": 1.0, "tp_atr": 1.0},
    "macd": {"preset": "12-26-9", "sl_atr": 1.0, "tp_atr": 1.5},
    "asian_range_breakout": {"buffer_atr": 0.0, "sl_mode": "range",
                             "tp_atr": 1.5},
}
PRIMARIES = list(TEXTBOOK)


DECISION_HOURS = range(8, 19)  # server time, liquid hours


def _setups(bars: pd.DataFrame, signals: pd.Series, atr_unit: pd.Series,
            sl_atr: float, tp_atr: float, reason: str,
            hours=DECISION_HOURS) -> list[Setup]:
    setups = []
    closes = bars["Close"].to_numpy()
    hour = bars["hour_server"].to_numpy()
    unit = atr_unit.to_numpy()
    for idx in np.flatnonzero(signals.to_numpy()):
        if hour[idx] not in hours or not np.isfinite(unit[idx]):
            continue
        direction = int(signals.iloc[idx])
        setups.append(Setup(
            decision_idx=int(idx), direction=direction,
            stop_loss=closes[idx] - direction * sl_atr * unit[idx],
            take_profit=closes[idx] + direction * tp_atr * unit[idx],
            reason=reason))
    return setups


def _cross_up(fast: pd.Series, slow: pd.Series) -> pd.Series:
    return (fast > slow) & (fast.shift(1) <= slow.shift(1))


def _cross_down(fast: pd.Series, slow: pd.Series) -> pd.Series:
    return (fast < slow) & (fast.shift(1) >= slow.shift(1))


def ema_trend(bars, atr_unit, params) -> list[Setup]:
    fast = bars["Close"].ewm(span=params["fast"], adjust=False).mean()
    slow = bars["Close"].ewm(span=params["slow"], adjust=False).mean()
    signal = pd.Series(0, index=bars.index)
    signal[_cross_up(fast, slow)] = 1
    signal[_cross_down(fast, slow)] = -1
    return _setups(bars, signal, atr_unit, params["sl_atr"],
                   params["tp_atr"], "ema_trend")


def donchian(bars, atr_unit, params, daily_trend=None) -> list[Setup]:
    channel = params["channel"]
    upper = bars["High"].rolling(channel).max().shift(1)
    lower = bars["Low"].rolling(channel).min().shift(1)
    signal = pd.Series(0, index=bars.index)
    signal[bars["Close"] > upper] = 1
    signal[bars["Close"] < lower] = -1
    if params["trend_filter"] and daily_trend is not None:
        signal = signal.where(signal * daily_trend > 0, 0)
    return _setups(bars, signal, atr_unit, params["sl_atr"],
                   params["tp_atr"], "donchian")


def _rsi(close: pd.Series, period: int) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period,
                                       adjust=False).mean()
    return 100 - 100 / (1 + gain / loss.replace(0, np.nan))


def rsi_mean_reversion(bars, atr_unit, params) -> list[Setup]:
    rsi = _rsi(bars["Close"], params["period"])
    band = params["band"]
    signal = pd.Series(0, index=bars.index)
    signal[(rsi < band) & (rsi.shift(1) >= band)] = 1
    signal[(rsi > 100 - band) & (rsi.shift(1) <= 100 - band)] = -1
    return _setups(bars, signal, atr_unit, params["sl_atr"],
                   params["tp_atr"], "rsi_mean_reversion")


def bollinger(bars, atr_unit, params) -> list[Setup]:
    middle = bars["Close"].rolling(20).mean()
    std = bars["Close"].rolling(20).std()
    upper = middle + params["k"] * std
    lower = middle - params["k"] * std
    signal = pd.Series(0, index=bars.index)
    if params["mode"] == "fade":
        signal[(bars["Close"] < lower)
               & (bars["Close"].shift(1) >= lower.shift(1))] = 1
        signal[(bars["Close"] > upper)
               & (bars["Close"].shift(1) <= upper.shift(1))] = -1
    else:
        signal[(bars["Close"] > upper)
               & (bars["Close"].shift(1) <= upper.shift(1))] = 1
        signal[(bars["Close"] < lower)
               & (bars["Close"].shift(1) >= lower.shift(1))] = -1
    return _setups(bars, signal, atr_unit, params["sl_atr"],
                   params["tp_atr"], "bollinger")


def macd(bars, atr_unit, params) -> list[Setup]:
    fast_span, slow_span, signal_span = (
        int(part) for part in params["preset"].split("-"))
    fast = bars["Close"].ewm(span=fast_span, adjust=False).mean()
    slow = bars["Close"].ewm(span=slow_span, adjust=False).mean()
    line = fast - slow
    signal_line = line.ewm(span=signal_span, adjust=False).mean()
    signal = pd.Series(0, index=bars.index)
    signal[_cross_up(line, signal_line)] = 1
    signal[_cross_down(line, signal_line)] = -1
    return _setups(bars, signal, atr_unit, params["sl_atr"],
                   params["tp_atr"], "macd")


def asian_range_breakout(bars, atr_unit, params) -> list[Setup]:
    setups = []
    frame = bars.assign(date=bars["ts_server"].dt.date)
    for _, day in frame.groupby("date"):
        asian = day[day["hour_server"].between(1, 7)]
        if len(asian) < 4:
            continue
        range_high, range_low = asian["High"].max(), asian["Low"].min()
        for idx, row in day[day["hour_server"].between(8, 12)].iterrows():
            unit = atr_unit.iloc[idx]
            if not np.isfinite(unit):
                continue
            buffer = params["buffer_atr"] * unit
            direction = 0
            if row["Close"] > range_high + buffer:
                direction = 1
            elif row["Close"] < range_low - buffer:
                direction = -1
            if direction == 0:
                continue
            if params["sl_mode"] == "range":
                stop = range_low if direction == 1 else range_high
                if direction * (row["Close"] - stop) <= 0:
                    continue
            else:
                stop = row["Close"] - direction * unit
            setups.append(Setup(
                decision_idx=int(idx), direction=direction,
                stop_loss=float(stop),
                take_profit=float(row["Close"]
                                  + direction * params["tp_atr"] * unit),
                reason="asian_range_breakout"))
            break  # one setup per day from this family
    return setups


GENERATORS = {
    "ema_trend": ema_trend,
    "donchian": donchian,
    "rsi_mean_reversion": rsi_mean_reversion,
    "bollinger": bollinger,
    "macd": macd,
    "asian_range_breakout": asian_range_breakout,
}


BASE_FEATURES = ["hour", "dow", "atr_pct", "range_pct", "log_ret",
                 "ret_6h", "rsi14", "ema_diff_atr", "dist_upper_atr",
                 "volume_z"]
ANATOMY_FEATURES = ["body_ratio", "upper_wick_ratio", "lower_wick_ratio",
                    "close_location", "range_vs_atr"]
CONTEXT_FEATURES = ["gap_pct", "dist_prev_high_atr", "dist_prev_low_atr",
                    "prev_day_range_atr"]


def feature_matrix(bars: pd.DataFrame, atr_unit: pd.Series,
                   daily: pd.DataFrame) -> pd.DataFrame:
    ema_fast = bars["Close"].ewm(span=12, adjust=False).mean()
    ema_slow = bars["Close"].ewm(span=50, adjust=False).mean()
    upper = bars["High"].rolling(24).max().shift(1)
    volume_log = np.log1p(bars["Volume"])
    bar_range = (bars["High"] - bars["Low"]).replace(0, np.nan)

    daily = daily.copy()
    daily["date"] = daily["ts_server"].dt.date
    daily["prev_high"] = daily["High"].shift(1)
    daily["prev_low"] = daily["Low"].shift(1)
    daily["prev_close"] = daily["Close"].shift(1)
    daily["prev_range"] = (daily["High"] - daily["Low"]).shift(1)
    daily["day_open"] = daily["Open"]
    lookup = daily.set_index("date")
    dates = bars["ts_server"].dt.date

    features = pd.DataFrame({
        "hour": bars["hour_server"],
        "dow": bars["dow"],
        "atr_pct": bars["atr_pct"],
        "range_pct": bars["range_pct"],
        "log_ret": bars["log_ret"],
        "ret_6h": np.log(bars["Close"] / bars["Close"].shift(6)),
        "rsi14": _rsi(bars["Close"], 14),
        "ema_diff_atr": (ema_fast - ema_slow) / atr_unit,
        "dist_upper_atr": (bars["Close"] - upper) / atr_unit,
        "volume_z": (volume_log - volume_log.rolling(500).mean())
        / volume_log.rolling(500).std(),
        "body_ratio": (bars["Close"] - bars["Open"]).abs() / bar_range,
        "upper_wick_ratio": (bars["High"]
                             - bars[["Open", "Close"]].max(axis=1))
        / bar_range,
        "lower_wick_ratio": (bars[["Open", "Close"]].min(axis=1)
                             - bars["Low"]) / bar_range,
        "close_location": (bars["Close"] - bars["Low"]) / bar_range,
        "range_vs_atr": bar_range / bars["atr_14"],
        "gap_pct": np.log(dates.map(lookup["day_open"])
                          / dates.map(lookup["prev_close"])),
        "dist_prev_high_atr": (bars["Close"]
                               - dates.map(lookup["prev_high"])) / atr_unit,
        "dist_prev_low_atr": (bars["Close"]
                              - dates.map(lookup["prev_low"])) / atr_unit,
        "prev_day_range_atr": dates.map(lookup["prev_range"]) / atr_unit,
    })
    return features


def feature_set_columns(name: str) -> list[str]:
    if name == "base":
        return BASE_FEATURES
    if name == "base_anatomy":
        return BASE_FEATURES + ANATOMY_FEATURES
    raise ValueError(f"unknown feature set {name!r}")

def generate(family, bars, atr_unit, daily_trend, params):
    if family == "donchian":
        return GENERATORS[family](bars, atr_unit, params,
                                  daily_trend=daily_trend)
    return GENERATORS[family](bars, atr_unit, params)
