"""Early TP/SL/stop-out hit notices for today's paper setups.

Runs beside the 15-minute lower-timeframe check. Settlement at
market close stays the official result; this only tells the owner
sooner that a level was touched. Each setup is announced once,
tracked in hits_notified.json. A candle touching both an adverse
and a favorable level counts as the adverse one, matching
settle.py. The stop-out level comes from the version balance and
the realistic broker lot.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from bot import fetch
from settle import PIP_SIZE, normalize_trades
from messages import money as format_money
from sizing import (COST_PRICE, actual_lot, current_balance,
                    stop_out_price, version_of)

ROOT = Path(__file__).resolve().parent
SERVER_TZ = ZoneInfo("Europe/Bucharest")


def load_state(path: Path) -> set[str]:
    try:
        data = json.loads(path.read_text())
        return set(data["notified"])
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def save_state(path: Path, notified: set[str]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"notified": sorted(notified)}))
    os.replace(tmp, path)


def adverse_level(trade: dict, balance: float) -> tuple[str, float]:
    """Nearer of stop loss and stop-out, as in settle.py."""
    risk = abs(trade["entry"] - trade["stop_loss"])
    lot = actual_lot(balance, risk)
    if lot <= 0:
        return "SL", trade["stop_loss"]
    so = stop_out_price(balance, lot, trade["entry"],
                        trade["direction"])
    if abs(so - trade["entry"]) < risk:
        return "SO", so
    return "SL", trade["stop_loss"]


def detect_hit(trade: dict, candles: list[dict],
               balance: float = 10.0) -> tuple[str, bool] | None:
    start = trade["entry_time"] // 900 * 900
    direction = trade["direction"]
    kind, level = adverse_level(trade, balance)
    for candle in sorted(candles, key=lambda c: c["time"]):
        if candle["time"] < start:
            continue
        hit_adverse = (candle["low"] <= level if direction == 1
                       else candle["high"] >= level)
        hit_target = (candle["high"] >= trade["take_profit"]
                      if direction == 1
                      else candle["low"] <= trade["take_profit"])
        if hit_adverse:
            return kind, hit_target
        if hit_target:
            return "TP", False
    return None


def _num(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}"


def format_hit(trade: dict, kind: str, both: bool, balance: float) -> str:
    if kind == "TP":
        level = trade["take_profit"]
    else:
        _, level = adverse_level(trade, balance)
    risk = abs(trade["entry"] - trade["stop_loss"])
    lot = actual_lot(balance, risk)
    result_r = (trade["direction"] * (level - trade["entry"]) / risk
                - COST_PRICE / risk)
    pips = trade["direction"] * (level - trade["entry"]) / PIP_SIZE
    dollars = trade["direction"] * (level - trade["entry"]) \
        * lot * 100 - COST_PRICE * lot * 100
    name = {"TP": "take profit", "SL": "stop loss",
            "SO": "stop-out (balance wiped out, position "
                  "force-closed)"}[kind]
    direction = "LONG" if trade["direction"] == 1 else "SHORT"
    sign = "+" if dollars >= 0 else "-"
    lines = [
        f"{version_of(trade['candidate'])} version setup hit "
        f"{name} (paper)",
        f"Candidate: {trade['candidate']} {direction}, "
        f"entry {_num(trade['entry'])}, {name} {_num(level)}",
        f"Approximate result: {pips:+.0f} pips, "
        f"{_num(result_r)}R, "
        f"{sign}{format_money(abs(dollars))}",
    ]
    if both:
        lines.append("One candle touched both take profit and "
                     "the adverse level; counted as the adverse "
                     "level, matching official settlement.")
    return "\n".join(lines)


def check(setups_path: Path, state_path: Path, candles: list[dict],
          now: datetime) -> str | None:
    try:
        records = [json.loads(line)
                   for line in setups_path.read_text().splitlines()
                   if line.strip()]
    except (OSError, ValueError):
        return None
    today = str(now.astimezone(SERVER_TZ).date())
    notified = load_state(state_path)
    blocks = []
    for trade in normalize_trades(records):
        if trade["server_day"] != today or trade["key"] in notified:
            continue
        balance = current_balance(version_of(trade["candidate"]))
        hit = detect_hit(trade, candles, balance)
        if hit is None:
            continue
        kind, both = hit
        blocks.append(format_hit(trade, kind, both, balance))
        notified.add(trade["key"])
    if not blocks:
        return None
    save_state(state_path, notified)
    return ("\n\n".join(blocks)
            + "\nThe official result is in the market close "
              "report.")


def main() -> None:
    setups = ROOT / "setups.jsonl"
    state = ROOT / "hits_notified.json"
    now = datetime.now(SERVER_TZ)
    try:
        records = [json.loads(line)
                   for line in setups.read_text().splitlines()
                   if line.strip()]
    except (OSError, ValueError):
        records = []
    today = str(now.date())
    notified = load_state(state)
    pending = [t for t in normalize_trades(records)
               if t["server_day"] == today and t["key"] not in notified]
    if not pending:
        print("NO_HIT")
        return
    message = check(setups, state, fetch("15", 200), now)
    print(message if message else "NO_HIT")


if __name__ == "__main__":
    main()
