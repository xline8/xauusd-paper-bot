"""Early TP/SL hit notices for today's paper setups.

Runs beside the 15-minute lower-timeframe check. Settlement at
market close stays the official result; this only tells the owner
sooner that a level was touched. Each setup is announced once,
tracked in hits_notified.json. A candle touching both levels
counts as a stop loss, matching settle.py.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from bot import fetch
from settle import COST_PRICE, PIP_SIZE, normalize_trades
from sizing import RISK_FRACTION, current_balance, format_money, version_of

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


def detect_hit(trade: dict, candles: list[dict]) -> tuple[str, bool] | None:
    start = trade["entry_time"] // 900 * 900
    direction = trade["direction"]
    for candle in sorted(candles, key=lambda c: c["time"]):
        if candle["time"] < start:
            continue
        hit_stop = (candle["low"] <= trade["stop_loss"]
                    if direction == 1
                    else candle["high"] >= trade["stop_loss"])
        hit_target = (candle["high"] >= trade["take_profit"]
                      if direction == 1
                      else candle["low"] <= trade["take_profit"])
        if hit_stop:
            return "SL", hit_target
        if hit_target:
            return "TP", False
    return None


def _num(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def format_hit(trade: dict, kind: str, both: bool, balance: float) -> str:
    level = trade["take_profit"] if kind == "TP" else trade["stop_loss"]
    risk = abs(trade["entry"] - trade["stop_loss"])
    result_r = (trade["direction"] * (level - trade["entry"]) / risk
                - COST_PRICE / risk)
    pips = trade["direction"] * (level - trade["entry"]) / PIP_SIZE
    dollars = result_r * RISK_FRACTION * balance
    name = "take profit" if kind == "TP" else "stop loss"
    direction = "LONG" if trade["direction"] == 1 else "SHORT"
    lines = [
        f"Setup versi {version_of(trade['candidate'])} kena {name} "
        f"(paper)",
        f"Kandidat: {trade['candidate']} {direction}, "
        f"entry {_num(trade['entry'])}, {name} {_num(level)}",
        f"Hasil kira-kira: {pips:+.0f} pips, {_num(result_r)}R, "
        f"{format_money(dollars)}",
    ]
    if both:
        lines.append("Satu candle menyentuh TP dan SL sekaligus, "
                     "dihitung kena SL seperti penilaian resmi.")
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
        hit = detect_hit(trade, candles)
        if hit is None:
            continue
        kind, both = hit
        balance = current_balance(version_of(trade["candidate"]))
        blocks.append(format_hit(trade, kind, both, balance))
        notified.add(trade["key"])
    if not blocks:
        return None
    save_state(state_path, notified)
    return ("\n\n".join(blocks)
            + "\nHasil resmi tetap di laporan market close 04:05 WIB.")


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
