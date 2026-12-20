"""Settle paper trades at market close and print win/loss statistics.

Reads every setup the bots recorded in setups.jsonl, works out how
each paper trade would have ended (take profit, stop loss, or the
23:00 broker-server close, whichever came first), and appends the
result to outcomes.jsonl. A candle that touches both stop loss and
take profit counts as a stop loss, matching the backtest engine.
Results are in R (1R = entry-to-stop distance) after the same cost
assumption as the backtest: 0.40 price units per round trip.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from bot import fetch

ROOT = Path(__file__).resolve().parent
SERVER_TZ = ZoneInfo("Europe/Bucharest")
COST_PRICE = 0.40


def _direction(text: str) -> int:
    return 1 if text == "LONG" else -1


def normalize_trades(records: list[dict]) -> list[dict]:
    """Turn the bots' setup records into one trade per candidate."""
    trades, seen = [], set()

    def add(trade):
        if trade["key"] not in seen:
            seen.add(trade["key"])
            trades.append(trade)

    for record in records:
        if "candidate" in record:  # hourly bot record
            evaluated = datetime.fromisoformat(record["evaluated_at"])
            entry_time = int(evaluated.timestamp())
            add({
                "key": f"{record['candidate']}:{entry_time // 3600}",
                "candidate": record["candidate"],
                "direction": _direction(record["direction"]),
                "entry": float(record["entry_reference"]),
                "stop_loss": float(record["stop_loss"]),
                "take_profit": float(record["take_profit"]),
                "entry_time": entry_time,
                "server_day": str(evaluated.astimezone(SERVER_TZ).date()),
            })
            continue
        day = record.get("decision_day_server")
        if not day:
            continue
        evaluated = record.get("evaluated_at")
        if evaluated and str(datetime.fromisoformat(evaluated)
                             .astimezone(SERVER_TZ).date()) > day:
            continue  # evaluated after that day ended, not a real setup
        entry_time = int(record["decision_candle"]["time"]) + 3600
        if record.get("status") == "setup":
            low, high = record["entry_zone"]
            for rule in record["rules_fired"]:
                add({
                    "key": f"{rule}:{day}",
                    "candidate": rule,
                    "direction": _direction(record["direction"]),
                    "entry": (low + high) / 2,
                    "stop_loss": float(record["stop_loss"]),
                    "take_profit": float(record["take_profit"]),
                    "entry_time": entry_time,
                    "server_day": day,
                })
        daily = record.get("daily_always")
        if daily:
            add({
                "key": f"{daily['candidate']}:{day}",
                "candidate": daily["candidate"],
                "direction": _direction(daily["direction"]),
                "entry": float(daily["entry"]),
                "stop_loss": float(daily["stop_loss"]),
                "take_profit": float(daily["take_profit"]),
                "entry_time": entry_time,
                "server_day": day,
            })
    return trades


def settle_trade(trade: dict, candles: list[dict],
                 now_ts: int) -> dict | None:
    """Outcome of one trade, or None while it cannot be judged yet."""
    day_end = int(datetime.fromisoformat(trade["server_day"] + "T23:00")
                  .replace(tzinfo=SERVER_TZ).timestamp())
    if now_ts < day_end:
        return None
    start = trade["entry_time"] // 3600 * 3600
    relevant = sorted(
        (c for c in candles if start <= c["time"] < day_end),
        key=lambda c: c["time"])
    if not relevant:
        return None

    direction = trade["direction"]
    exit_price = exit_reason = None
    for candle in relevant:
        hit_stop = (candle["low"] <= trade["stop_loss"] if direction == 1
                    else candle["high"] >= trade["stop_loss"])
        hit_target = (candle["high"] >= trade["take_profit"]
                      if direction == 1
                      else candle["low"] <= trade["take_profit"])
        if hit_stop:
            exit_price, exit_reason = trade["stop_loss"], "stop_loss"
            break
        if hit_target:
            exit_price, exit_reason = trade["take_profit"], "take_profit"
            break
    if exit_price is None:
        covers_close = relevant[-1]["time"] >= day_end - 3600
        stale = now_ts > day_end + 3 * 86400
        if not covers_close and not stale:
            return None
        exit_price, exit_reason = relevant[-1]["close"], "market_close"

    risk = abs(trade["entry"] - trade["stop_loss"])
    result_r = direction * (exit_price - trade["entry"]) / risk \
        - COST_PRICE / risk
    return {
        "key": trade["key"],
        "candidate": trade["candidate"],
        "server_day": trade["server_day"],
        "direction": "LONG" if direction == 1 else "SHORT",
        "entry": trade["entry"],
        "exit": exit_price,
        "exit_reason": exit_reason,
        "r": round(result_r, 4),
        "settled_at": datetime.fromtimestamp(
            now_ts, timezone.utc).isoformat(),
    }


def _counts(outcomes: list[dict]) -> str:
    wins = sum(1 for o in outcomes if o["r"] > 0)
    losses = sum(1 for o in outcomes if o["r"] < 0)
    draws = len(outcomes) - wins - losses
    total_r = sum(o["r"] for o in outcomes)
    rate = f" ({wins / len(outcomes):.0%})" if outcomes else ""
    draw_text = f", seri {draws}" if draws else ""
    return (f"{len(outcomes)} trade, menang {wins}{rate}, "
            f"kalah {losses}{draw_text}, total {total_r:+.2f}R")


def _by_candidate(outcomes: list[dict]) -> list[str]:
    grouped = defaultdict(list)
    for outcome in outcomes:
        grouped[outcome["candidate"]].append(outcome)
    return [f"- {name}: {_counts(grouped[name])}"
            for name in sorted(grouped)]


def summarize(outcomes: list[dict], day: str, pending: int = 0) -> str:
    today = [o for o in outcomes if o["server_day"] == day]
    lines = [
        f"Statistik paper XAU/USD, market close {day}",
        f"Hari ini: {_counts(today)}",
    ]
    lines += _by_candidate(today)
    lines.append(f"Total sejak mulai: {_counts(outcomes)}")
    lines += _by_candidate(outcomes)
    if pending:
        lines.append(f"{pending} trade belum bisa dinilai karena data "
                     "harga sesudahnya belum lengkap.")
    lines.append(
        "1R artinya untung atau rugi sebesar jarak entry ke stop loss. "
        "Angka sudah dikurangi biaya perkiraan. Ini paper trade, "
        "bukan uang sungguhan.")
    return "\n".join(lines)


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()
            if line.strip()]


def main() -> int:
    now = datetime.now(timezone.utc)
    server_now = now.astimezone(SERVER_TZ)
    close_day = server_now.date()
    if server_now.hour < 23:
        close_day -= timedelta(days=1)

    trades = normalize_trades(_read_jsonl(ROOT / "setups.jsonl"))
    outcomes = _read_jsonl(ROOT / "outcomes.jsonl")
    settled_keys = {o["key"] for o in outcomes}
    open_trades = [t for t in trades if t["key"] not in settled_keys]

    if open_trades:
        candles = fetch("60", 500)
        new = [settle_trade(t, candles, int(now.timestamp()))
               for t in open_trades]
        new = [o for o in new if o]
        if new:
            with open(ROOT / "outcomes.jsonl", "a") as handle:
                for outcome in new:
                    handle.write(json.dumps(outcome) + "\n")
            outcomes += new
            settled_keys |= {o["key"] for o in new}

    pending = sum(1 for t in trades
                  if t["key"] not in settled_keys
                  and t["server_day"] <= str(close_day))
    print(summarize(outcomes, str(close_day), pending))
    return 0


if __name__ == "__main__":
    sys.exit(main())
