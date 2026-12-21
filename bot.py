"""Intraday setup bot (paper mode).

Evaluates the two Round 2 shortlist rules at the daily 14:00
broker-server decision candle, exactly as backtested:
  - gap-fade short: gap_pct > q66 and close_location < q33
  - weak-candle short: body_ratio < q33 and close_location < q33
Thresholds are discovery-slice quantiles, frozen. SL 1.0 and TP 1.5
ATR units (half the previous day's daily ATR), as in the backtest.
Every evaluation is appended to setups.jsonl. The strategy is NOT
proven; this bot collects forward evidence.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from sizing import current_balance, lot_line

ROOT = Path(__file__).resolve().parent
SERVER_TZ = ZoneInfo("Europe/Bucharest")
THRESHOLDS = {
    "gap_pct_q66": 0.0005781096600254337,
    "close_location_q33": 0.3427010148321557,
    "body_ratio_q33": 0.31521254511035907,
}
SL_ATR, TP_ATR = 1.0, 1.5
# Backtest record on confirmation 2014-2023, shown with every setup
# so confidence is stated with its sample size, never as a bare number.
RULE_RECORD = {
    "gap_fade_short": {"win_rate_pct": 57.1, "expectancy_r": 0.145,
                       "n_trades": 168},
    "weak_candle_short": {"win_rate_pct": 54.4, "expectancy_r": 0.106,
                          "n_trades": 274},
    # Trades every day against yesterday's direction. Backtest is
    # negative; included at the owner's request as a daily control.
    "daily_always_reversion": {"win_rate_pct": 46.5,
                               "expectancy_r": -0.038, "n_trades": 2323},
}


def fetch(timeframe: str, range_: int) -> list[dict]:
    result = subprocess.run(
        ["node", str(ROOT / "fetch_candles.js"), timeframe, str(range_)],
        capture_output=True, text=True, timeout=90, cwd=ROOT)
    if result.returncode != 0:
        raise RuntimeError(f"fetch failed: {result.stderr.strip()}")
    candles = json.loads(result.stdout)
    candles.sort(key=lambda c: c["time"])
    return candles


def daily_atr_unit(daily: list[dict]) -> float:
    """Half the previous completed day's Wilder ATR(14)."""
    completed = daily[:-1]  # last bar is today, still forming
    true_ranges = []
    for prev, cur in zip(completed, completed[1:]):
        true_ranges.append(max(
            cur["high"] - cur["low"],
            abs(cur["high"] - prev["close"]),
            abs(cur["low"] - prev["close"])))
    atr = sum(true_ranges[:14]) / 14
    for tr in true_ranges[14:]:
        atr = (atr * 13 + tr) / 14
    return atr / 2


def evaluate(hourly: list[dict], daily: list[dict],
             now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    # Decision candle: latest closed 1h candle stamped 14:00 server.
    decision = None
    for candle in reversed(hourly):
        start = datetime.fromtimestamp(candle["time"], timezone.utc)
        server_start = start.astimezone(SERVER_TZ)
        if server_start.hour == 14 and candle["time"] + 3600 <= now.timestamp():
            decision = candle
            break
    if decision is None:
        return {"status": "no_decision_candle"}

    decision_day = datetime.fromtimestamp(
        decision["time"], timezone.utc).astimezone(SERVER_TZ).date()
    if decision_day != now.astimezone(SERVER_TZ).date():
        # Market closed today (holiday): the newest 14:00 candle is
        # from an earlier day and must not be traded as today's.
        return {"status": "stale_decision_candle",
                "evaluated_at": now.isoformat(),
                "decision_day_server": str(decision_day)}
    today = daily[-1]
    prev_day = daily[-2]
    gap_pct = math.log(today["open"] / prev_day["close"])
    bar_range = decision["high"] - decision["low"]
    close_location = (decision["close"] - decision["low"]) / bar_range
    body_ratio = abs(decision["close"] - decision["open"]) / bar_range

    rules = []
    if gap_pct > THRESHOLDS["gap_pct_q66"] and \
            close_location < THRESHOLDS["close_location_q33"]:
        rules.append("gap_fade_short")
    if body_ratio < THRESHOLDS["body_ratio_q33"] and \
            close_location < THRESHOLDS["close_location_q33"]:
        rules.append("weak_candle_short")

    record = {
        "evaluated_at": now.isoformat(),
        "decision_day_server": str(decision_day),
        "decision_candle": decision,
        "features": {"gap_pct": gap_pct,
                     "close_location": close_location,
                     "body_ratio": body_ratio},
        "rules_fired": rules,
    }
    unit = daily_atr_unit(daily)
    entry = decision["close"]
    # Daily control candidate: always trades, against yesterday.
    prev_up = prev_day["close"] > prev_day["open"]
    daily_direction = -1 if prev_up else 1
    record["daily_always"] = {
        "candidate": "daily_always_reversion",
        "direction": "SHORT" if daily_direction == -1 else "LONG",
        "entry": round(entry, 2),
        "stop_loss": round(entry - daily_direction * SL_ATR * unit, 2),
        "take_profit": round(entry + daily_direction * TP_ATR * unit, 2),
    }
    if not rules:
        record["status"] = "no_setup"
        return record

    record.update({
        "status": "setup",
        "direction": "SHORT",
        "entry_zone": [round(entry - 0.1 * unit, 2),
                       round(entry + 0.1 * unit, 2)],
        "stop_loss": round(entry + SL_ATR * unit, 2),
        "take_profit": round(entry - TP_ATR * unit, 2),
        "atr_unit": round(unit, 2),
        "risk_reward": TP_ATR / SL_ATR,
        "valid_until": "end of server day (23:00 server)",
        "invalidation": "close above stop loss",
    })
    return record


def format_message(record: dict,
                   balance: float | None = None) -> str:
    if record["status"] == "stale_decision_candle":
        return ("XAU/USD: market tampaknya tutup hari ini (candle "
                "keputusan terakhir dari "
                f"{record['decision_day_server']}), jadi tidak ada "
                "setup hari ini. (Mode paper, strategi belum "
                "terbukti.)")
    if balance is None:
        balance = current_balance("H1")
    daily = record.get("daily_always")
    daily_text = ""
    if daily:
        stats = RULE_RECORD["daily_always_reversion"]
        daily_text = (
            f"\n\nSETUP HARIAN XAU/USD {daily['direction']} (paper, "
            "kandidat kontrol)\n"
            f"Aturan: selalu trade melawan arah kemarin\n"
            f"Keyakinan historis: menang {stats['win_rate_pct']}% "
            f"dari {stats['n_trades']} trade backtest, rata-rata "
            f"{stats['expectancy_r']}R per trade (negatif, diuji "
            "sebagai pembanding)\n"
            f"Entry sekitar: {daily['entry']}\n"
            f"Stop loss: {daily['stop_loss']}\n"
            f"Take profit: {daily['take_profit']}\n"
            + lot_line(balance, daily["entry"],
                       daily["stop_loss"]))
    if record["status"] != "setup":
        return (f"XAU/USD {record.get('decision_day_server', '')}: "
                "tidak ada setup dari aturan selektif hari ini. "
                "(Mode paper, strategi belum terbukti.)" + daily_text)
    rules = ", ".join(record["rules_fired"])
    confidence_lines = []
    for rule in record["rules_fired"]:
        stats = RULE_RECORD[rule]
        confidence_lines.append(
            f"Keyakinan historis {rule}: menang "
            f"{stats['win_rate_pct']}% dari {stats['n_trades']} trade "
            f"backtest, rata-rata +{stats['expectancy_r']}R per trade")
    if len(record["rules_fired"]) > 1:
        confidence_lines.append(
            "Dua aturan terpicu bersamaan: sinyal lebih kuat dari "
            "biasanya, tapi belum terukur terpisah di backtest")
    confidence = "\n".join(confidence_lines)
    return (
        f"SETUP XAU/USD {record['direction']} (paper)\n"
        f"Aturan terpicu: {rules}\n"
        f"{confidence}\n"
        f"Zona entry: {record['entry_zone'][0]}–{record['entry_zone'][1]}\n"
        f"Stop loss: {record['stop_loss']}\n"
        f"Take profit: {record['take_profit']}\n"
        + lot_line(balance,
                   sum(record["entry_zone"]) / 2,
                   record["stop_loss"]) + "\n"
        f"Risk:reward 1:{record['risk_reward']}\n"
        f"Berlaku sampai: {record['valid_until']}\n"
        f"Invalidasi: {record['invalidation']}\n"
        "Catatan: strategi belum terbukti menang; ini pengumpulan "
        "bukti forward, bukan saran keuangan." + daily_text)


def main() -> int:
    hourly = fetch("60", 300)
    daily = fetch("D", 60)
    record = evaluate(hourly, daily)
    with open(ROOT / "setups.jsonl", "a") as handle:
        handle.write(json.dumps(record) + "\n")
    print(format_message(record))
    return 0


if __name__ == "__main__":
    sys.exit(main())
